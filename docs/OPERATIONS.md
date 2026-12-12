# Lyotrace 运行手册

## 启动检查

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p "test_*.py"
PYTHONPATH=src python3 -m lyotrace demo
```

`demo` 并排展示两种策略：

- `zone_early`（默认采用）：早段签发 `partial` 版本（放行 `z1`、拒绝 `z2`、留置 `z3`），仓库领取只释放 `z1` 的凭证；`z3` 补齐后签发 `full` 版本（放行 `z1,z3`、拒绝 `z2`），增量凭证只释放 `z3`；重开进程后 `z1` 凭证仍读回原版本与原范围。
- `whole_chamber`（对照）：早段整批等待、不出凭证；`z3` 补齐后一次签发整箱 `full` 诊断，仓库领取 `z1,z3`。

## 观测

- `/v1/evidence` 返回逐温区配对数量、探针偏差、场偏移和等待原因。
- `/v1/diagnoses/current` 返回当前诊断版本。
- `/v1/diagnoses/history` 返回批次诊断版本序列（`partial` 在前、`full` 在后）。
- `/v1/audit` 返回当前策略、当前诊断和线性聚合基线。
- `fuzz` 对随机切分与乱序读数执行摘要对拍。
- `bench` 输出吞吐、P95 时延和峰值内存。

## 故障恢复

文件账本使用 SQLite WAL。重新启动时打开同一数据库路径即可恢复探针读数、诊断版本、放行凭证和仓库领取记录。不要手工修改历史凭证或领取状态。策略（`--strategy`）是部署级参数，同一数据库应始终用同一策略打开。
