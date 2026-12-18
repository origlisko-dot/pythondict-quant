# 第 9 篇：MySQL 自定义数据流

本示例从 MySQL 的 `stock_normalk` 读取日线和换手率，运行 MACD 回测。以下命令在仓库根目录执行，使用已激活的 Python 3.12 虚拟环境。

```sh
python -m pip install -r 09.custom_data_source/requirements.txt
```

## 用仓库数据试跑

准备一个空的 MySQL 数据库 `backtrader_demo`，并为演示用户授予该库的建表和读写权限。如需临时启动 MySQL，可使用 Docker：

```bash
export MYSQL_HOST=127.0.0.1 MYSQL_PORT=3307
export MYSQL_DATABASE=backtrader_demo MYSQL_USER=backtrader
read -rsp 'Local MySQL demo password: ' MYSQL_PASSWORD; printf '\n'
export MYSQL_PASSWORD

docker run -d --rm --name backtrader-mysql \
  -p 127.0.0.1:3307:3306 \
  -e MYSQL_DATABASE -e MYSQL_USER -e MYSQL_PASSWORD \
  -e MYSQL_RANDOM_ROOT_PASSWORD=1 mysql:8.4
```

等 MySQL 完成初始化并在 `docker logs backtrader-mysql` 中显示端口 `3306` 已就绪后：

```sh
python 09.custom_data_source/seed_demo.py
python 09.custom_data_source/macd.py --stock 603186.SH --plot-file backtest-output/mysql-macd.png
```

导入脚本只写入 `backtrader_demo`，可重复运行。它使用第 2 篇随附的 CSV，其中没有换手率，因此仅在演示数据中固定为 2%。`--plot-file` 可在无图形界面时保存图表；只看数值可用 `--no-plot`。不用这两个选项则显示交互图表。结束后可以用 `docker stop backtrader-mysql` 关闭上述临时容器。

## 连接原有数据

通过环境变量设置 `MYSQL_USER` 和 `MYSQL_PASSWORD`。默认主机、端口和库名分别为 `127.0.0.1`、`3306` 和 `golden_stone`，可用 `MYSQL_HOST`、`MYSQL_PORT` 和 `MYSQL_DATABASE` 覆盖。回测只需读取权限。

原表需有 `ts_code` 和 `trade_time` 两列。数据流沿用原教程的列位置：第 4 列为交易时间，第 5–8 列为开、高、低、收，第 9–10 列为成交量、成交额，第 13 列为换手率（百分数，如 2 表示 2%）。[演示建表语句](seed_demo.py)提供了兼容的样例。

```sh
python 09.custom_data_source/macd.py --stock sh603520 \
  --from-date 2017-01-01 --to-date 2020-04-12 --no-plot
```

日期格式为 `YYYY-MM-DD`，开始日期包含在内，结束日期不包含在内。MACD 使用当前和上一根 K 线的信号，至少需要 35 根。

## 自动检查

```sh
# 不需要正在运行的数据库：
python -m unittest discover -s 09.custom_data_source -v

# 使用已准备好的本地 backtrader_demo 数据库，包含导入和回测测试：
RUN_MYSQL_DEMO_TESTS=1 python -m unittest discover -s 09.custom_data_source -v
```
