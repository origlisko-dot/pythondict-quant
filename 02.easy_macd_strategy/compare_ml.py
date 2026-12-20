"""Compare Py-ML-Model's LightGBM baseline with chapter 2's MACD strategy."""

import argparse
from dataclasses import dataclass
from datetime import date
from math import isfinite
import os
from pathlib import Path

import backtrader as bt
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
import numpy as np
import pandas as pd
from trading_ml.data.schemas import OHLCV_COLUMNS
from trading_ml.models.technical.baseline import TechnicalBaseline
from trading_ml.models.technical.dataset import build_samples

from macd import TestStrategy as MACDStrategy


DEFAULT_CSV = Path(__file__).with_name("603186.csv")
# Same brokerage settings as macd.py.
CASH = 10_000
COMMISSION = 0.005
STAKE = 100

TIMEFRAME = "1d"
WINDOW = 20
HORIZON = 5
ATR_WINDOW = 14


def load_bars(path):
    raw = pd.read_csv(path, dtype={"ts_code": str, "trade_date": str})
    price_fields = ["open", "high", "low", "close"]
    required = {"ts_code", "trade_date", *price_fields, "vol"}
    missing = required.difference(raw.columns)
    if missing:
        raise ValueError(f"Missing CSV fields: {', '.join(sorted(missing))}")
    if raw.empty:
        raise ValueError("The CSV has no trading bars.")

    symbols = raw["ts_code"].str.strip()
    if symbols.isna().any() or symbols.eq("").any() or symbols.nunique() != 1:
        raise ValueError("The CSV must contain exactly one ticker in ts_code.")

    days = pd.DatetimeIndex(pd.to_datetime(raw["trade_date"], format="%Y%m%d", utc=True))
    if days.hasnans or days.has_duplicates:
        raise ValueError("The CSV must have one bar per trading date and no missing dates.")

    bars = raw[[*price_fields, "vol"]].rename(columns={"vol": "volume"})
    bars = bars[OHLCV_COLUMNS].astype(float)
    if not np.isfinite(bars.to_numpy()).all():
        raise ValueError("The CSV contains missing or non-finite prices or volume.")
    if (bars[price_fields] <= 0).any().any() or (bars["volume"] < 0).any():
        raise ValueError("The CSV must have positive prices and non-negative volume.")
    bars.index = days.rename("timestamp")
    return symbols.iloc[0], bars.sort_index()


def fit_baseline(training, symbol):
    # Pass only the training prefix: forward labels cannot use holdout prices.
    required = max(WINDOW, ATR_WINDOW) + HORIZON + 2
    if len(training) < required:
        raise ValueError(f"Need at least {required} training sessions; choose a later --test-from.")

    model = TechnicalBaseline({
        "data": {
            "base_timeframe": TIMEFRAME, "context_timeframes": [TIMEFRAME],
            "window": WINDOW, "horizon": HORIZON,
        },
        "labeling": {"take_profit_atr": 2.0, "stop_loss_atr": 1.0, "atr_window": ATR_WINDOW},
        "train": {"val_fraction": 0.0},
        "baseline": {"n_estimators": 80, "learning_rate": 0.05, "num_leaves": 15, "max_depth": -1},
    }).fit({symbol: training})
    if tuple(model.model.classes_) != (0, 1, 2):
        raise ValueError("Training needs examples of bearish, flat and bullish labels.")
    return model


def predict_directions(model, bars, symbol, test_from, min_probability):
    # TechnicalBaseline.predict builds forward labels, dropping the last horizon.
    # A zero-horizon bundle uses the same features with placeholder labels instead.
    bundle = build_samples(
        bars, symbol, base_timeframe=TIMEFRAME, context_timeframes=[TIMEFRAME],
        window=WINDOW, horizon=0, atr_window=ATR_WINDOW, feature_names=model.feature_names,
    )
    # The source model labels a start-stamped daily bar at the following UTC midnight.
    sessions = (pd.DatetimeIndex(bundle.times) - pd.Timedelta(days=1)).date
    probabilities = model.probs_for_bundle(bundle)
    return {
        session: int(probs.argmax()) - 1
        for session, probs in zip(sessions, probabilities, strict=True)
        if session >= test_from and probs.max() >= min_probability
    }


class HoldoutMACD(MACDStrategy):
    params = (("test_from", None),)

    def log(self, txt, dt=None):
        pass  # This command prints one summary for each strategy.

    def next(self):
        if self.data.datetime.date(0) >= self.p.test_from:
            super().next()


class ModelStrategy(bt.Strategy):
    params = (("directions", None),)

    def next(self):
        direction = self.p.directions.get(self.data.datetime.date(0), 0)
        if direction == 1 and not self.position:
            self.buy()
        elif direction == -1 and self.position:
            self.close()


class Equity(bt.Analyzer):
    params = (("test_from", None),)

    def next(self):
        day = self.strategy.data.datetime.date(0)
        if day >= self.p.test_from:
            self.rets[day] = self.strategy.broker.getvalue()


class ExecutionStats(bt.Analyzer):
    def notify_order(self, order):
        if order.status == order.Completed:
            self.rets["filled"] = self.rets.get("filled", 0) + 1
        elif order.status in (order.Margin, order.Rejected):
            self.rets["rejected"] = self.rets.get("rejected", 0) + 1


@dataclass(frozen=True)
class BrokerSettings:
    cash: float = CASH
    stake: int = STAKE
    commission: float = COMMISSION
    slippage: float = 0.0

    def __post_init__(self):
        if not isfinite(self.cash) or self.cash <= 0 or self.stake <= 0:
            raise ValueError("Cash and share count must be positive.")
        if not 0 <= self.commission < 1 or not 0 <= self.slippage < 1:
            raise ValueError("Commission and slippage must be at least 0 and below 10,000 bps.")


@dataclass
class Result:
    equity: pd.Series
    closed_trades: int
    initial_cash: float = CASH
    filled_orders: int = 0
    rejected_orders: int = 0

    @property
    def end_value(self):
        return self.equity.iloc[-1]

    @property
    def return_pct(self):
        return 100 * (self.end_value / self.initial_cash - 1)

    @property
    def max_drawdown_pct(self):
        peaks = self.equity.cummax().clip(lower=self.initial_cash)
        return 100 * (1 - self.equity / peaks).max()


def backtest(bars, evaluation_start, strategy, *, broker_settings=BrokerSettings(), **params):
    cerebro = bt.Cerebro(stdstats=False)
    # Backtrader uses the session date rather than the model's availability timestamp.
    feed = bars.tz_localize(None)
    cerebro.adddata(bt.feeds.PandasData(dataname=feed))
    cerebro.addstrategy(strategy, **params)
    cerebro.broker.setcash(broker_settings.cash)
    cerebro.broker.setcommission(commission=broker_settings.commission)
    cerebro.broker.set_slippage_perc(broker_settings.slippage, slip_open=True)
    cerebro.addsizer(bt.sizers.FixedSize, stake=broker_settings.stake)
    cerebro.addanalyzer(Equity, test_from=evaluation_start, _name="equity")
    cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name="trades")
    cerebro.addanalyzer(ExecutionStats, _name="execution")
    [result] = cerebro.run(runonce=False)
    equity = pd.Series(result.analyzers.equity.get_analysis(), dtype=float)
    closed = result.analyzers.trades.get_analysis().get("total", {}).get("closed", 0)
    orders = result.analyzers.execution.get_analysis()
    return Result(
        equity, closed, broker_settings.cash, orders.get("filled", 0), orders.get("rejected", 0)
    )


def save_plot(path, symbol, results):
    figure = Figure(figsize=(9, 4), layout="constrained")
    FigureCanvasAgg(figure)
    axis = figure.subplots()
    for name, result in results.items():
        axis.plot(result.equity.index, result.equity.values, label=name)
    axis.set(title=f"{symbol}: out-of-sample comparison", ylabel="Portfolio value")
    axis.legend()
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=150)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV, help="Single-ticker daily CSV")
    parser.add_argument("--test-from", type=date.fromisoformat, help="First evaluation date")
    parser.add_argument("--min-probability", type=float, default=0.45, help="ML signal cutoff")
    parser.add_argument("--plot-file", type=Path, help="Save the comparison chart to this file")
    args = parser.parse_args()
    if not 0 <= args.min_probability <= 1:
        parser.error("--min-probability must be between 0 and 1.")
    # The upstream LightGBM wrapper chooses its job count via joblib.
    os.environ.setdefault("LOKY_MAX_CPU_COUNT", "2")

    try:
        symbol, bars = load_bars(args.csv)
        test_from = args.test_from or bars.index[len(bars) * 7 // 10].date()
        cutoff = pd.Timestamp(test_from, tz="UTC")
        training = bars.loc[bars.index < cutoff]
        evaluation = bars.loc[bars.index >= cutoff]
        if len(evaluation) < 2:
            raise ValueError("Need at least two evaluation sessions; choose an earlier --test-from.")
        model = fit_baseline(training, symbol)
        directions = predict_directions(model, bars, symbol, test_from, args.min_probability)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    results = {
        "MACD": backtest(bars, test_from, HoldoutMACD, test_from=test_from),
        "Py-ML-Model": backtest(bars, test_from, ModelStrategy, directions=directions),
    }
    print(f"{symbol} | Training: {len(training)} sessions through {training.index[-1].date()}")
    print(f"Evaluation: {len(evaluation)} sessions from {evaluation.index[0].date()}")
    print(f"ML signals above threshold with a direction: {sum(d != 0 for d in directions.values())}")
    print(f"{'Strategy':<14}{'End value':>12}{'Return':>10}{'Max DD':>10}{'Closed':>8}")
    for name, result in results.items():
        print(
            f"{name:<14}{result.end_value:>12.2f}{result.return_pct:>9.2f}%"
            f"{result.max_drawdown_pct:>9.2f}%{result.closed_trades:>8}"
        )
    if args.plot_file is not None:
        save_plot(args.plot_file, symbol, results)
        print(f"Saved {args.plot_file}")


if __name__ == "__main__":
    main()
