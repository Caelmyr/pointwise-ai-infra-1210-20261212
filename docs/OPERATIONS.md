# Lyotrace 运行手册

## 启动检查

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p "test_*.py"
PYTHONPATH=src python3 -m lyotrace demo
```

`demo` 应显示早段整批等待，完成证据后释放 `z1,z3`、拒绝 `z2`，仓库领取成功。

## 观测

- `/v1/evidence` 返回逐温区配对数量、探针偏差、场偏移和等待原因。
- `/v1/diagnoses/current` 返回当前整箱诊断。
- `/v1/audit` 返回当前诊断和线性聚合基线。
- `fuzz` 对随机切分与乱序读数执行摘要对拍。
- `bench` 输出吞吐、P95 时延和峰值内存。

## 故障恢复

文件账本使用 SQLite WAL。重新启动时打开同一数据库路径即可恢复探针读数、诊断版本、放行凭证和仓库领取记录。不要手工修改历史凭证或领取状态。
