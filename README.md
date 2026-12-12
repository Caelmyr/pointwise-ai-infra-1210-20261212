# Lyotrace 冻干箱温度诊断与批放行

## 本地运行

纯 Python 3.11，无需安装依赖：

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p "test_*.py" -v
PYTHONPATH=src python3 -m lyotrace demo
PYTHONPATH=src python3 -m lyotrace fuzz --trials 20
PYTHONPATH=src python3 -m lyotrace bench --readings 2000
```

启动标准库 HTTP 服务：

```bash
PYTHONPATH=src python3 -m lyotrace --db lyotrace.db serve --port 24482
```

接口包括健康检查、路线、探针读数接入、诊断签发、当前诊断、诊断历史、证据摘要、放行凭证、仓库领取和审计。

## 业务说明

冻干箱按 `z1`、`z2`、`z3` 三个搁板温区接收产品主探针、同点位伴随探针和独立箱体参考读数。同一批次、点位、采集步和探针配置代的主/伴随读数用于判断探针偏差；扣除探针偏差后的读数再与独立参考比较，用于判断温区场偏移。

每条读数有逻辑身份、修订、探针配置代和有效标记。完全相同的重送只计一次；同一点位最新修订优先；相同修订内容冲突被隔离；无效标记和旧配置代不进入当前诊断。

## 实际采用策略：充分证据温区先判定（zone-early）

当前产品采用 `zone-early` 策略。已形成确定结论的温区不再等待其他温区复验：

1. 早段 `z1`（探针偏差 2、校正后场偏移 0）与 `z2`（探针偏差 2、校正后场偏移 2）结论确定，`z3` 证据不足。产品先签发 `partial` 诊断版本：`z1` 进入放行范围，`z2` 进入拒绝范围，`z3` 继续留置。
2. 仓库从正式入口领取只释放 `z1` 的凭证；用该凭证领取 `z2` 或 `z3` 被拒绝。
3. `z3` 补齐复验后签发 `full` 诊断版本（`z1,z3` 放行、`z2` 拒绝），再签发只覆盖新增放行温区的增量凭证（只释放 `z3`）。
4. 已签发凭证钉死原诊断版本与原范围；后续诊断、进程重开或回退都不改写已领取凭证。

诊断模式：`waiting`（无可判定温区，不落版本）、`partial`（部分温区已判定）、`full`（整箱判定）。

### 对照策略：整箱原子判定（whole-chamber）

`--strategy whole-chamber` 恢复整箱原子行为：`z3` 未复验前不产生任何版本与可领取凭证，`z1,z2,z3` 全部等待；`z3` 补齐后一次签发整箱 `full` 诊断，仓库领取覆盖 `z1,z3` 的整箱凭证，不产生只覆盖 `z1` 的中间版本。两种策略共用同一套接入、配对、诊断、账本与网关逻辑，`demo` 会并排演示两种策略各自的下游结果。

## 证据约束

- 配对只使用同批次、温区、点位、采集步和配置代的读数；主/伴随探针不跨点位配对。
- 单条接入、不同接入批次切分、乱序、重复重放以及主/伴随/参考整体温标平移，得到相同的探针偏差、场偏移和规范证据摘要。
- 无效标记、旧配置代和未达到最小配对数的温区不进入当前诊断；缺失温区保持等待，不被当作零偏移合格。

## 下游放行约束

- 诊断版本保存批次、探针配置代、放行温区、拒绝温区、留置温区和证据摘要。
- 放行凭证不能扩大诊断范围；同一批次再次出证只覆盖尚未被凭证释放的温区。
- 仓库领取时必须再次检查请求温区完全属于凭证放行范围；`z2` 即使在其他诊断中被释放，也不能凭旧范围凭证领取。
- 相同领取号重放只返回原回执；同一凭证换领取号再次领取被拒绝。

## 常用接口

接入探针读数（完全相同的重送返回 `duplicate_batch: true`，只计一次）：

```bash
curl -X POST http://127.0.0.1:24482/v1/readings \
  -H 'Content-Type: application/json' \
  --data '{"batch_id":"early","readings":[]}'
```

签发诊断（证据齐备的温区先形成 `partial` 版本）：

```bash
curl -X POST http://127.0.0.1:24482/v1/diagnoses \
  -H 'Content-Type: application/json' --data '{}'
```

签发并领取放行凭证：

```bash
curl -X POST http://127.0.0.1:24482/v1/certificates \
  -H 'Content-Type: application/json' --data '{"certificate_id":"cert-z1"}'

curl -X POST http://127.0.0.1:24482/v1/claims \
  -H 'Content-Type: application/json' \
  --data '{"claim_id":"claim-z1","certificate_id":"cert-z1","zones":["z1"]}'
```

## 示例数据与正常链验证

`examples/lyo-early.json` 包含 `z1` 两对稳定 `-40/-42`、`z2` 两对稳定 `-38/-40`、`z3` 一对 `-42/-42`（参考均为 `-42`），以及无效占位、旧配置代读数和一次完全重送。`examples/lyo-late.json` 补齐 `z3` 第二对。

CLI 全链（zone-early 默认策略）：

```bash
PYTHONPATH=src python3 -m lyotrace --db lyotrace.db ingest --batch-id early --file examples/lyo-early.json
PYTHONPATH=src python3 -m lyotrace --db lyotrace.db settle    # published partial: 放行 z1 / 拒绝 z2 / 留置 z3
PYTHONPATH=src python3 -m lyotrace --db lyotrace.db issue --certificate-id cert-z1
PYTHONPATH=src python3 -m lyotrace --db lyotrace.db claim --claim-id claim-z1 --certificate-id cert-z1 --zones z1
PYTHONPATH=src python3 -m lyotrace --db lyotrace.db ingest --batch-id early --file examples/lyo-early.json  # 重送只计一次
PYTHONPATH=src python3 -m lyotrace --db lyotrace.db ingest --batch-id late --file examples/lyo-late.json
PYTHONPATH=src python3 -m lyotrace --db lyotrace.db settle    # published full: 放行 z1,z3 / 拒绝 z2
PYTHONPATH=src python3 -m lyotrace --db lyotrace.db issue --certificate-id cert-z3   # 增量凭证只释放 z3
PYTHONPATH=src python3 -m lyotrace --db lyotrace.db claim --claim-id claim-z3 --certificate-id cert-z3 --zones z3
PYTHONPATH=src python3 -m lyotrace --db lyotrace.db history   # v1 partial + v2 full
```

对照策略链：把上述命令加上 `--strategy whole-chamber`，早段 `settle` 返回 `waiting` 且 `issue` 报错，补齐后一次签发整箱凭证。

## 可选 Docker 部署

镜像仅复制源码，不执行联网装包：

```bash
docker compose up --build -d
docker compose exec -T app env PYTHONPATH=/app/src python3 -m unittest discover -s tests -p "test_*.py" -v
docker compose down --remove-orphans
```
