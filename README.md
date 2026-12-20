# 量化投资实战教程 —— Python实用宝典

许多技术投资方面的教材，经常会用几幅上涨的图来表明某些指标的用处，实际上那些上涨的图很可能只是假象。作者为了证明他所强调的指标的作用，选定了符合该指标策略的股票上升趋势图，但实际上这些策略并不一定适合全部股票，许多人被傻傻地骗了进去，血本无归。

因此，判断一个策略的好坏一定要有回测证据，要有数字证明，而非花言巧语，而本教程的最终目的，就是教你如何生成这些证据。

本Github仓库记录了量化投资系列教程文章的源代码，教程:

1.[Backtrader 教程 — 量化投资实战教程(1)](https://pythondict.com/quant/backtrader-easy-quant-one/) - 2020/04/12

2.[Python 量化投资实战教程(2) — MACD策略](https://pythondict.com/quant/backtrader-easy-quant-macd-26profit/) - 2020/04/20

3.[Python 量化投资实战教程(3) — A股回测MACD策略](https://pythondict.com/quant/back-trader-a-market-with-macd/) - 2020/04/26

4.[Python 量化投资实战教程(4) — KDJ 策略](https://pythondict.com/quant/backtrader-kdj/) - 2020/05/06

5.[Python 量化投资实战教程(5) — A股回测KDJ策略](https://pythondict.com/quant/backtrader-kdj-a-market/) - 2020/05/16

6.[Python 量化投资实战教程(6) — 交易平均收益](https://pythondict.com/quant/backtrader-average-profit/) - 2020/05/26

7.[Python 量化投资实战教程(7) — 孕线真的有用吗？](https://pythondict.com/quant/python-quant-harami/) - 2020/08/20

8.[Python 量化投资实战教程(8) - A股回测“孕线”策略](https://pythondict.com/quant/quant-a-stock-backtrader-harami/) - 2020/09/08

9.[Python 量化投资实战教程(9) - 自定义MySQL数据流](https://pythondict.com/quant/backtrader-custom-mysql-datafeed/) - 2020/11/12 · [本地运行说明](09.custom_data_source/README.md)

10.[Python 量化投资实战教程(10) - 可转债薅羊毛策略](https://pythondict.com/quant/convert_bond/) - 2021/03/07

11.[Prometheus 实战教程 + Grafana + Python — 实时监控东方财富人气榜股票](https://pythondict.com/scrapy/prometheus-grafana-python/) - 2021/06/13

12.[Lean — 优秀好用的开源量化交易平台](https://pythondict.com/quant/lean/?hilite=lean) - 2021年10月21日

13.[量化投资单因子回测神器 — Alphalens](https://pythondict.com/quant/%e9%87%8f%e5%8c%96%e6%8a%95%e8%b5%84%e5%8d%95%e5%9b%a0%e5%ad%90%e5%9b%9e%e6%b5%8b%e7%a5%9e%e5%99%a8-alphalens/) - 2021年11月23日

14.[微软开源！世界首个AI 量化投资平台 Qlib 使用教程](https://pythondict.com/quant/qlib/) - 2021年11月1日

15.[什么是强化学习？预测股票的效果如何？](https://pythondict.com/quant/reinforcement-learnning/)

基于[Backtrader](https://github.com/mementum/backtrader)，感谢开发者。

Python实用宝典：[pythondict.com](https://pythondict.com)，欢迎关注Python实用宝典公众号阅读最新的文章。

## 本地运行：第 1–8 篇
这些示例使用仓库自带的 CSV，无需数据库、行情接口或 API 密钥。在仓库根目录用 Python 3.12 创建环境：

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Windows PowerShell 可用 `py -3.12 -m venv .venv` 创建环境，再用 `.\.venv\Scripts\Activate.ps1` 激活。

如果 Linux 系统的 `venv` 缺少 `ensurepip`，请安装发行版提供的 Python 3.12 `venv` 软件包（例如 Ubuntu 的 `python3.12-venv`）。

运行所有单股示例（第 1、2、4、6、7 篇，第 4 篇有两个策略），无需图形界面：

```sh
python run_backtests.py --plot-dir backtest-output
python run_backtests.py macd --plot-dir backtest-output  # 只运行 MACD 示例
```

第 1 篇只打印回测结果；其余示例的图表保存为 PNG。不需要保存图表时可省略 `--plot-dir`。如需交互窗口，仍可在有图形界面和 Matplotlib 图形后端的环境中直接运行各篇脚本。

第 3、5、8 篇对各自目录下约 1,000 份 CSV 做批量回测：

```sh
python 03.macd_in_A_market/batch_macd.py --output backtest-output/batch_macd_result.txt
python 03.macd_in_A_market/analysis.py backtest-output/batch_macd_result.txt
python 05.kdj_macd_in_A_market/batch_kdj_macd.py
python 08.harami_in_A_market/batch_harami.py --plot-file backtest-output/harami-market.png
```

可以用 `--data-dir` 指定含相同字段的少量 CSV，快速试跑批量脚本。历史数据不足等文件级错误会列出对应文件，其他股票仍会继续回测。`analysis.py` 只应用于可信的回测结果文件。

运行自动检查：`python -m unittest discover -s tests -v`。

第 9 篇依赖 MySQL，第 11 篇使用实时行情和监控服务，第 13 篇需要 Tushare 凭据。第 15 篇的强化学习示例使用独立的[旧版 Python 环境](15.rl_learning/README.md)，不包含在上述安装步骤中。

### 可选实验：Py-ML-Model 与 MACD 对照
从仓库根目录运行。此实验安装 [Py-ML-Model](https://github.com/origlisko-dot/Py-ML-Model) 的固定版本，复用其 LightGBM 技术模型；基础教程不需要这些依赖。

```sh
python -m pip install -r 02.easy_macd_strategy/requirements-ml.txt
python 02.easy_macd_strategy/compare_ml.py --plot-file backtest-output/py-ml-vs-macd.png
```

默认用自带 CSV 的前 70% 交易日训练，只在余下交易日比较两个策略。两者都用 Backtrader 模拟：相同初始资金（10,000）、每次最多买入 100 股、单边佣金 0.5%，当天收盘作出决策，下个交易日开盘成交。ML 看多时买入、看空时平仓，方向中性或置信度不足时维持仓位。输出期末资产、收益率、最大回撤及已平仓次数，也可保存两条资金曲线。安装后不需要联网、行情密钥或券商账户。

用 `--csv` 提供自己的单只股票日线（`ts_code,trade_date,open,high,low,close,vol`，日期为 `YYYYMMDD`），用 `--test-from YYYY-MM-DD` 指定测试起点。训练用的数据必须早于该日期。该结果只是一个历史区间的对照，不代表未来收益。

### 多股票滚动回测
使用同一套依赖。默认对仓库内 5 只股票运行 2020-01-02 至 2020-04-10 的样本外回测，对比 MACD、Py-ML-Model，以及按相同股数买入并持有的基准。

```sh
python 02.easy_macd_strategy/benchmark_ml.py --report backtest-output/ml-benchmark.csv
```

每只股票单独训练；每经过 21 个交易日，用当时已经结束的交易日重新训练，再预测下一段窗口。持仓不会在窗口间重置。三个策略使用相同本金、股数、佣金和滑点；买入持有策略在评估第一天收盘提交订单，其余策略在有信号时提交订单，均在下一交易日开盘尝试成交。期末未平仓股票按最后收盘价计入资产。

可重复传入 `--csv`，也可用 `--data-dir` 扫描一个目录中的 CSV。自定义数据需要 `--test-from`（包含当天）；`--test-until` 可指定结束日期（不含当天）。例如：

```sh
python 02.easy_macd_strategy/benchmark_ml.py \
  --csv 02.easy_macd_strategy/603186.csv --csv 04.kdj_with_macd/002859.csv \
  --test-from 2020-01-02 --test-until 2020-04-11 --retrain-every 15 \
  --cash 10000 --shares 100 --commission-bps 50 --slippage-bps 5 \
  --report backtest-output/custom-benchmark.csv
```

终端汇总各股票的收益及中位数（不是一个组合的收益）。CSV 还包含最大回撤、成交和拒单次数、每只股票实际测试日期，以及输入被跳过的原因。遇到无效输入时其他股票照常运行；如果所有输入均失败，不覆盖已有报告。报告请保存在输入目录之外。

自动检查：`python -m unittest discover -s 02.easy_macd_strategy -p 'test_*.py' -v`。
