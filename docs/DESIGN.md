# Lyotrace 设计文档

## 1. 项目定位与核心目标

- 应用领域：AI Infra 与底层算法 - 无提示统计不变量排障。
- 工程定位：面向制药冻干箱的多温区探针配对诊断、场偏移识别、温区判定、放行凭证和仓库领取。
- 目标场景：冻干操作员汇入探针读数，质量值班员签发批次诊断，仓库按凭证范围执行释放或留置。

## 2. 系统模块划分与调用入口

| 子系统模块 | 核心职责 | 对外入口 | 核心实现 | 测试套件 |
|---|---|---|---|---|
| `sensor_intake` | 探针读数校验、修订、配置代和掩码隔离 | `POST /v1/readings` | `src/lyotrace/sensor_intake/` | `tests/test_sensor_intake.py` |
| `paired_profile` | 同点位主/伴随探针配对和参考场偏移 | `GET /v1/evidence` | `src/lyotrace/paired_profile/` | `tests/test_paired_profile.py` |
| `invariant_diagnosis` | 稳定配对、探针不稳定和温区场偏移判定 | `POST /v1/diagnoses` | `src/lyotrace/invariant_diagnosis/` | `tests/test_invariant_diagnosis.py` |
| `zone_evidence` | 汇总放行、拒绝、等待和不稳定温区 | `GET /v1/evidence` | `src/lyotrace/zone_evidence/` | `tests/test_zone_evidence.py` |
| `disposition_policy` | 按策略形成放行、拒绝与留置范围 | `POST /v1/diagnoses` | `src/lyotrace/disposition_policy/` | `tests/test_disposition_policy.py`、`tests/test_zone_early_strategy.py` |
| `disposition_ledger` | 持久化读数、诊断版本、凭证和领取 | SQLite | `src/lyotrace/disposition_ledger/` | `tests/test_disposition_ledger.py` |
| `release_gateway` | 签发凭证、检查范围并完成幂等领取 | `/v1/certificates`、`/v1/claims` | `src/lyotrace/release_gateway/` | `tests/test_release_gateway.py` |
| `diagnostic_replay` | 随机切分、乱序对拍和线性基线 | `fuzz` / `bench` | `src/lyotrace/diagnostic_replay/` | `tests/test_diagnostic_replay.py` |

CLI 与 HTTP 都调用 `LyophilizationApplication` 的同一业务逻辑；CLI 子命令覆盖 `ingest`、`settle`、`evidence`、`current`、`history`、`issue`、`claim`、`audit`、`demo`、`fuzz`、`bench`、`serve`。

## 3. 实际采用策略

### zone-early（默认，充分证据温区先判定）

- 任一温区形成确定结论（`qualified` 或 `thermal-excursion`）即可签发 `partial` 诊断版本：合格温区进入放行范围，明确场偏移温区进入拒绝范围，等待或不稳定温区继续留置。
- 全部温区判定后签发 `full` 版本；没有任何温区判定时保持 `waiting`，不落版本。
- 凭证按增量范围签发：凭证放行范围 = 当前诊断放行范围 − 同批次已被凭证释放的温区。`z3` 补齐复验后的新凭证只释放 `z3`；先前 `z1` 凭证仍读回原诊断版本和原范围。

### whole-chamber（对照，整箱原子判定）

- 任一温区等待或不稳定时整批等待，不产生版本与可领取凭证。
- 三个温区都有结论后一次签发 `full` 诊断，凭证覆盖全部放行温区，不产生中间放行版本。

策略通过 `LyophilizationApplication(strategy=...)` 或 CLI `--strategy` 选择，两种策略共用接入、配对、诊断、账本与网关逻辑。`python3 -m lyotrace demo` 并排演示两种策略的下游结果。

## 4. 关键边界条件与防错设计

| 边界场景 | 潜在风险 | 本项目设计策略 | 代码实现 | 验证测试 |
|---|---|---|---|---|
| 同一点位多修订 | 到达顺序决定采用哪次读数 | 选择最大修订并拒绝同修订内容冲突 | `src/lyotrace/sensor_intake/service.py` | `tests/test_sensor_intake.py`、`tests/test_zone_early_strategy.py` |
| 主/伴随探针错配 | 把不同点位或步数的读数相减 | 配对身份同时包含批次、温区、点位、步数和配置代 | `src/lyotrace/paired_profile/service.py` | `tests/test_paired_profile.py` |
| 仅一对证据 | 将单次偶然读数当成零偏移合格 | 未达到最小配对数的温区保持等待 | `src/lyotrace/invariant_diagnosis/service.py` | `tests/test_invariant_diagnosis.py` |
| 场偏移与探针偏差混合 | 异常探针偏差掩盖或放大温区偏移 | 先固定同温区探针偏差，再比较独立参考范围 | `src/lyotrace/paired_profile/service.py` | `tests/test_paired_profile.py` |
| 仓库超范围领取 | 拒绝温区被凭证释放 | 领取时检查请求范围完全属于凭证释放范围 | `src/lyotrace/disposition_ledger/service.py` | `tests/test_release_gateway.py` |
| 部分温区先判定 | 已合格温区被整批等待阻塞 | `partial` 版本只作用于已判定温区，凭证按增量范围签发 | `src/lyotrace/disposition_policy/service.py`、`src/lyotrace/disposition_ledger/service.py` | `tests/test_zone_early_strategy.py` |
| 后续诊断改写旧凭证 | 已领取范围随最新诊断漂移 | 凭证钉死诊断版本与范围，账本只插入不更新 | `src/lyotrace/disposition_ledger/service.py` | `tests/test_zone_early_strategy.py`、`tests/test_workbench.py` |

## 5. 核心一致性与工程不变式

- 同批次、温区、点位、步数和配置代的规范读数形成唯一配对记录。
- 单条、乱序、重复、不同批次切分和整体平移得到相同探针偏差与场偏移。
- 温区证据不足或探针不稳定时保持留置，不进入放行或拒绝范围。
- 诊断版本、凭证和领取回执固定批次、配置代、范围与证据摘要。
- 凭证放行范围永不扩大其钉死诊断的放行范围；同批次温区只被一张凭证释放。
- 后续诊断和进程重开不改变已领取凭证的历史版本与范围。

## 6. 当前范围与运行边界

- 纯 Python 3.11 标准库离线运行，无外部中间件。
- 默认 `zone-early` 策略支持部分温区提前放行；`whole-chamber` 策略保留整箱原子判定。
- 策略为部署级运行参数，同一数据库应按同一策略持续使用。
