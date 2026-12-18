# Python实用宝典
# 转载请注明出处
import argparse
from datetime import date, datetime, time
from pathlib import Path

import backtrader as bt
import backtrader.plot  # Agg must be selected after Backtrader's backend setup.
from backtrader.indicators import EMA
import matplotlib.pyplot as plt
from pymysql import MySQLError

from stock_datafeed import MySQLData


SLOW_PERIOD = 26
SIGNAL_PERIOD = 9
# Wait for a signal on both the current and previous bars.
MIN_BARS = SLOW_PERIOD + SIGNAL_PERIOD


class TestStrategy(bt.Strategy):
    def log(self, txt, dt=None):
        ''' Logging function fot this strategy'''
        dt = dt or self.datas[0].datetime.date(0)
        print('%s, %s' % (dt.isoformat(), txt))

    @staticmethod
    def percent(today, yesterday):
        return float(today - yesterday) / today

    def __init__(self):
        self.dataclose = self.datas[0].close
        self.volume = self.datas[0].volume
        # 新的变更：引入换手率指标
        self.turnover_rate = self.datas[0].turnover_rate

        self.order = None
        self.buyprice = None
        self.buycomm = None

        me1 = EMA(self.data, period=12)
        me2 = EMA(self.data, period=SLOW_PERIOD)
        self.macd = me1 - me2
        self.signal = EMA(self.macd, period=SIGNAL_PERIOD)

        bt.indicators.MACDHisto(self.data)

    def notify_order(self, order):
        if order.status in [order.Submitted, order.Accepted]:
            return
        if order.status in [order.Completed]:
            if order.isbuy():
                self.log(
                    'BUY EXECUTED, Price: %.2f, Cost: %.2f, Comm %.2f' %
                    (order.executed.price,
                     order.executed.value,
                     order.executed.comm))

                self.buyprice = order.executed.price
                self.buycomm = order.executed.comm
                self.bar_executed_close = self.dataclose[0]
            else:
                self.log('SELL EXECUTED, Price: %.2f, Cost: %.2f, Comm %.2f' %
                         (order.executed.price,
                          order.executed.value,
                          order.executed.comm))
            self.bar_executed = len(self)

        elif order.status in [order.Canceled, order.Margin, order.Rejected]:
            self.log('Order Canceled/Margin/Rejected')

        self.order = None

    def notify_trade(self, trade):
        if not trade.isclosed:
            return

        self.log('OPERATION PROFIT, GROSS %.2f, NET %.2f' %
                 (trade.pnl, trade.pnlcomm))

    # Python 实用宝典
    def next(self):
        self.log('Close, %.2f' % self.dataclose[0])
        if self.order:
            return

        if not self.position:
            condition1 = self.macd[-1] - self.signal[-1]
            condition2 = self.macd[0] - self.signal[0]
            # 增加判断换手率小于3%的条件
            if condition1 < 0 and condition2 > 0 and self.turnover_rate[0] < 3:
                self.log('BUY CREATE, %.2f' % self.dataclose[0])
                self.order = self.buy()

        else:
            condition = (self.dataclose[0] - self.bar_executed_close) / self.dataclose[0]
            if condition > 0.1 or condition < -0.1:
                self.log('SELL CREATE, %.2f' % self.dataclose[0])
                self.order = self.sell()


def main():
    parser = argparse.ArgumentParser(description="使用 MySQL 行情数据回测 MACD 策略")
    parser.add_argument("--stock", default="sh603520", help="数据库中的股票代码")
    parser.add_argument("--from-date", type=date.fromisoformat, default=date(2017, 1, 1))
    parser.add_argument("--to-date", type=date.fromisoformat, default=date(2020, 4, 12))
    plot_options = parser.add_mutually_exclusive_group()
    plot_options.add_argument("--no-plot", action="store_true", help="只输出回测结果")
    plot_options.add_argument("--plot-file", type=Path, help="保存图表，不打开窗口")
    args = parser.parse_args()

    if args.from_date >= args.to_date:
        parser.error("--from-date 必须早于 --to-date。")

    cerebro = bt.Cerebro()
    cerebro.addstrategy(TestStrategy)

    # 加载数据到模型中
    data = MySQLData(
        ts_code=args.stock,
        name=args.stock,
        fromdate=datetime.combine(args.from_date, time.min),
        todate=datetime.combine(args.to_date, time.min),
    )
    cerebro.adddata(data)

    cerebro.broker.setcash(10000)

    cerebro.addsizer(bt.sizers.FixedSize, stake=100)

    cerebro.broker.setcommission(commission=0.005)

    print('Starting Portfolio Value: %.2f' % cerebro.broker.getvalue())

    try:
        # Point-by-point evaluation also handles feeds shorter than the EMA period.
        cerebro.run(runonce=False)
    except (MySQLError, ValueError) as exc:
        parser.exit(1, f"无法回测：{exc}\n")

    if len(data) < MIN_BARS:
        parser.exit(
            1, f"{args.stock} 在所选日期范围内只有 {len(data)} 根 K 线，"
            f"MACD 回测至少需要 {MIN_BARS} 根。\n"
        )

    print(f"Loaded {len(data)} trading bars for {args.stock}")
    print('Final Portfolio Value: %.2f' % cerebro.broker.getvalue())

    if args.plot_file is not None:
        plt.switch_backend("Agg")
        figure = cerebro.plot(iplot=False)[0][0]
        args.plot_file.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(args.plot_file, dpi=150)
        plt.close(figure)
        print(f"Saved {args.plot_file}")
    elif not args.no_plot:
        cerebro.plot()


if __name__ == '__main__':
    main()