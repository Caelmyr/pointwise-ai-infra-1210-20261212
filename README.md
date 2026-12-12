# Lyotrace 冻干箱温度诊断与批放行

## 本地运行

纯 Python 3.11，无需安装依赖：

```bash
cd projects/1707
PYTHONPATH=src python3 -m unittest discover -s tests -p "test_*.py" -v
PYTHONPATH=src python3 -m lyotrace demo
PYTHONPATH=src python3 -m lyotrace fuzz --trials 20
PYTHONPATH=src python3 -m lyotrace bench --readings 2000
```

启动标准库 HTTP 服务：

```bash
PYTHONPATH=src python3 -m lyotrace --db lyotrace.db serve --port 24482
```

接口包括健康检查、路线、探针读数接入、诊断签发、当前诊断、证据摘要、放行凭证、仓库领取和审计。

## 业务说明

冻干箱按 `z1`、`z2`、`z3` 三个搁板温区接收产品主探针、同点位伴随探针和独立箱体参考读数。同一批次、点位、采集步和探针配置代的主/伴随读数用于判断探针偏差；扣除探针偏差后的读数再与独立参考比较，用于判断温区场偏移。

每条读数有逻辑身份、修订、探针配置代和有效标记。完全相同的重送只计一次；同一点位最新修订优先；相同修订内容冲突被隔离；无效标记和旧配置代不进入当前诊断。

当前产品采用整箱策略。任意温区缺少足够稳定配对或存在探针不稳定时，整批不产生放行凭证。三个温区都有结论后，产品一次签发整箱诊断：合格温区进入放行范围，明确场偏移温区进入拒绝范围。

诊断版本保存批次、探针配置代、放行范围、拒绝范围和证据摘要。放行凭证固定诊断版本；仓库领取只能使用凭证实际释放的温区。重复使用同一领取号返回原回执，同一凭证换领取号不能重复消费。

## 常用接口

接入探针读数：

```bash
curl -X POST http://127.0.0.1:24482/v1/readings \
  -H 'Content-Type: application/json' \
  --data '{"batch_id":"lyo-a","readings":[]}'
```

签发整箱诊断：

```bash
curl -X POST http://127.0.0.1:24482/v1/diagnoses \
  -H 'Content-Type: application/json' \
  --data '{}'
```

签发并领取放行凭证：

```bash
curl -X POST http://127.0.0.1:24482/v1/certificates \
  -H 'Content-Type: application/json' \
  --data '{"certificate_id":"cert-B100"}'

curl -X POST http://127.0.0.1:24482/v1/claims \
  -H 'Content-Type: application/json' \
  --data '{"claim_id":"claim-B100","certificate_id":"cert-B100","zones":["z1","z3"]}'
```

## 示例数据

`examples/lyo-early.json` 包含 `z1` 的探针偏差、`z2` 的校正后场偏移和 `z3` 的不足证据。`examples/lyo-late.json` 补齐 `z3`：

```bash
PYTHONPATH=src python3 -m lyotrace --db lyotrace.db ingest --batch-id early --file examples/lyo-early.json
PYTHONPATH=src python3 -m lyotrace --db lyotrace.db settle
PYTHONPATH=src python3 -m lyotrace --db lyotrace.db ingest --batch-id late --file examples/lyo-late.json
PYTHONPATH=src python3 -m lyotrace --db lyotrace.db settle
```

## 可选 Docker 部署

镜像仅复制源码，不执行联网装包：

```bash
docker compose up --build -d
docker compose exec -T app env PYTHONPATH=/app/src python3 -m unittest discover -s tests -p "test_*.py" -v
docker compose down --remove-orphans
```
