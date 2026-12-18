# Python实用宝典
# 2020/05/16
# 转载请注明出处
import argparse
import datetime
from pathlib import Path
import sys

import numpy as np
import backtrader as bt
import matplotlib.pyplot as plt
from backtrader.indicators import EMA


class TestStrategy(bt.Strategy):
    def __init__(self):
        self.dataclose = self.datas[0].close
        self.datahigh = self.datas[0].high
        self.datalow = self.datas[0].low
        self.dataopen = self.datas[0].open
        self.volume = self.datas[0].volume

        self.order = None
        self.buyprice = None
        self.buycomm = None
        self.params.profits = []

        self.sma20 = bt.indicators.SimpleMovingAverage(self.datas[0], period=20)

        me1 = EMA(self.data, period=12)
        me2 = EMA(self.data, period=26)
        self.macd = me1 - me2
        self.signal = EMA(self.macd, period=9)

        bt.indicators.MACDHisto(self.data)

    def log(self, txt, dt=None):
        """ Logging function fot this strategy"""
        dt = dt or self.datas[0].datetime.date(0)
        # print('%s, %s' % (dt.isoformat(), txt))

    def notify_order(self, order):
        if order.status in [order.Submitted, order.Accepted]:
            return
        if order.status in [order.Completed]:
            if order.isbuy():
                self.log(
                    "BUY EXECUTED, Price: %.2f, Cost: %.2f, Comm %.2f"
                    % (order.executed.price, order.executed.value, order.executed.comm)
                )

                self.buyprice = order.executed.price
                self.buycomm = order.executed.comm
                self.bar_executed_close = self.dataclose[0]
            else:
                self.log(
                    "SELL EXECUTED, Price: %.2f, Cost: %.2f, Comm %.2f"
                    % (order.executed.price, order.executed.value, order.executed.comm)
                )
                temp = float(order.executed.price - self.buyprice)/float(self.buyprice)
                self.params.profits.append(temp)

            self.bar_executed = len(self)

        elif order.status in [order.Canceled, order.Margin, order.Rejected]:
            self.log("Order Canceled/Margin/Rejected")

        self.order = None

    def notify_trade(self, trade):
        if not trade.isclosed:
            return
        self.bar_executed = len(self)
        self.log("OPERATION PROFIT, GROSS %.2f, NET %.2f" % (trade.pnl, trade.pnlcomm))

    # Python 实用宝典
    def next(self):
        self.log("Close, %.2f" % self.dataclose[0])
        if self.order:
            return
        if not self.position:
            # condition1 = self.sma20[0] > self.dataclose[0]
            if self.dataclose[-1] < self.dataopen[-1]:
                harami = (
                    self.datahigh[0] < self.dataopen[-1]
                    and self.datalow[0] > self.dataclose[-1]
                )
            else:
                harami = (
                    self.datahigh[0] < self.dataclose[-1]
                    and self.datalow[0] > self.dataopen[-1]
                )

            if harami:
                self.log("BUY CREATE, %.2f" % self.dataclose[0])
                self.order = self.buy()

        else:
            condition = (self.dataclose[0] - self.bar_executed_close) / self.dataclose[
                0
            ]
            if condition > 0.1 or condition < -0.1:
                self.log("SELL CREATE, %.2f" % self.dataclose[0])
                self.order = self.sell()


def run_cerebro(stock_file, result):
    """
    运行策略
    :param stock_file: 股票数据文件位置
    :param result: 回测结果存储变量
    """

    cerebro = bt.Cerebro()

    cerebro.addstrategy(TestStrategy)

    # 加载数据到模型中
    data = bt.feeds.GenericCSVData(
        dataname=str(stock_file),
        fromdate=datetime.datetime(2010, 1, 1),
        todate=datetime.datetime(2020, 5, 10),
        dtformat="%Y%m%d",
        datetime=2,
        open=3,
        high=4,
        low=5,
        close=6,
        volume=10,
        reverse=True,
    )
    cerebro.adddata(data)

    # 本金100000,数量多少无所谓，因为算的是利润百分比
    cerebro.broker.setcash(100000)
    cerebro.addsizer(bt.sizers.FixedSize, stake=100)

    # 万五佣金
    cerebro.broker.setcommission(commission=0.0005)

    # 运行策略
    cerebro.run()

    # 获取股票名字
    stock_name = Path(stock_file).stem

    # 将最终回报率以百分比的形式返回
    result[stock_name] = cerebro.runstrats[0][0].params.profits


def main():
    parser = argparse.ArgumentParser(description="批量回测孕线策略")
    parser.add_argument(
        "--data-dir", type=Path, default=Path(__file__).with_name("thoudsand_stocks")
    )
    parser.add_argument("--plot-file", type=Path, help="将直方图保存到文件，不打开窗口")
    args = parser.parse_args()

    stocks = sorted(path for path in args.data_dir.glob("*.csv") if path.is_file())
    if not stocks:
        parser.error(f"找不到 CSV 文件：{args.data_dir}")

    result = {}
    for stock in stocks:
        print(stock)
        try:
            run_cerebro(stock, result)
        except Exception as exc:
            print(f"{stock.name}: {exc}", file=sys.stderr)

    if not result:
        parser.exit(1, "没有成功的回测。\n")

    pos = []
    non_positive = []
    for profits in result.values():
        if not profits:
            continue
        average = np.mean(profits)
        (pos if average > 0 else non_positive).append(average)
    no_closed_trades = len(result) - len(pos) - len(non_positive)
    print(f"完成 {len(result)}/{len(stocks)} 只股票的回测")
    print(
        f"正收益数量: {len(pos)}, 非正收益数量: {len(non_positive)}, "
        f"无已平仓交易: {no_closed_trades}"
    )

    if args.plot_file is not None:
        plt.switch_backend("Agg")
        args.plot_file.parent.mkdir(parents=True, exist_ok=True)
    plt.hist(pos, facecolor="red", edgecolor="black", alpha=0.7)
    plt.hist(non_positive, facecolor="green", edgecolor="black", alpha=0.7)
    if args.plot_file is None:
        plt.show()
    else:
        plt.savefig(args.plot_file, dpi=150)
        print(f"直方图已保存至 {args.plot_file}")
        plt.close()


if __name__ == "__main__":
    main()
