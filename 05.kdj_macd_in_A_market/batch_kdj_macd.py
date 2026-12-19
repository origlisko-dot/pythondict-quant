# Python实用宝典
# 2020/05/16
# 转载请注明出处
import argparse
import datetime
from pathlib import Path
import sys

import backtrader as bt
from backtrader.indicators import EMA


class TestStrategy(bt.Strategy):
    def __init__(self):
        self.dataclose = self.datas[0].close
        self.volume = self.datas[0].volume

        self.order = None
        self.buyprice = None
        self.buycomm = None

        # 9个交易日内最高价
        self.high_nine = bt.indicators.Highest(self.data.high, period=9)
        # 9个交易日内最低价
        self.low_nine = bt.indicators.Lowest(self.data.low, period=9)
        # 计算rsv值
        self.rsv = 100 * bt.DivByZero(
            self.data_close - self.low_nine, self.high_nine - self.low_nine, zero=None
        )
        # 计算rsv的3周期加权平均值，即K值
        self.K = bt.indicators.EMA(self.rsv, period=3, plot=False)
        # D值=K值的3周期加权平均值
        self.D = bt.indicators.EMA(self.K, period=3, plot=False)
        # J=3*K-2*D
        self.J = 3 * self.K - 2 * self.D

        # MACD策略参数
        me1 = EMA(self.data, period=12)
        me2 = EMA(self.data, period=26)
        self.macd = me1 - me2
        self.signal = EMA(self.macd, period=9)
        bt.indicators.MACDHisto(self.data)

    @staticmethod
    def percent(today, yesterday):
        """
        差值占比

        Arguments:
            today {float} -- 今天的数据
            yesterday {float} -- 昨天的数据

        Returns:
            float -- 差值占比
        """
        return float(today - yesterday) / today

    # Python 实用宝典
    def next(self):
        if not self.position:
            # 买入基于MACD策略
            condition1 = self.macd[-1] - self.signal[-1]
            condition2 = self.macd[0] - self.signal[0]
            if condition1 < 0 and condition2 > 0:
                self.order = self.buy()

        else:
            # 卖出基于KDJ策略
            condition1 = self.J[-1] - self.D[-1]
            condition2 = self.J[0] - self.D[0]
            if condition1 > 0 or condition2 < 0:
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

    # 本金10000，每次交易100股
    cerebro.broker.setcash(10000)
    cerebro.addsizer(bt.sizers.FixedSize, stake=100)

    # 万五佣金
    cerebro.broker.setcommission(commission=0.0005)

    # 运行策略
    cerebro.run()

    # 剩余本金
    cerebro.broker.get_value()
    money_left = cerebro.broker.getvalue()

    # 获取股票名字
    stock_name = Path(stock_file).stem

    # 将最终回报率以百分比的形式返回
    result[stock_name] = float(money_left - 10000) / 10000


def main():
    parser = argparse.ArgumentParser(description="批量回测 KDJ + MACD 策略")
    parser.add_argument(
        "--data-dir", type=Path, default=Path(__file__).with_name("thoudsand_stocks")
    )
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

    positive = sum(value > 0 for value in result.values())
    print(f"完成 {len(result)}/{len(stocks)} 只股票的回测")
    print(f"正收益数量: {positive}, 非正收益数量: {len(result) - positive}")


if __name__ == "__main__":
    main()
