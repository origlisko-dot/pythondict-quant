"""Run a multi-stock, walk-forward comparison of LightGBM, MACD and buy-and-hold."""

import argparse
import csv
from dataclasses import dataclass
from datetime import date
import os
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory

import backtrader as bt
from lightgbm.basic import LightGBMError
import pandas as pd

from compare_ml import (
    DEFAULT_CSV,
    BrokerSettings,
    HoldoutMACD,
    ModelStrategy,
    Result,
    backtest,
    fit_baseline,
    load_bars,
    predict_directions,
)


ROOT = DEFAULT_CSV.resolve().parents[1]
DEMO_CSVS = (
    DEFAULT_CSV,
    ROOT / "04.kdj_with_macd/002859.csv",
    ROOT / "03.macd_in_A_market/stocks/600000.SH.csv",
    ROOT / "05.kdj_macd_in_A_market/thoudsand_stocks/600016.SH.csv",
    ROOT / "05.kdj_macd_in_A_market/thoudsand_stocks/000001.SZ.csv",
)
DEMO_START, DEMO_END = date(2020, 1, 2), date(2020, 4, 11)
STRATEGIES = ("MACD", "Py-ML-Model", "Buy and hold")
REPORT_FIELDS = (
    "source", "symbol", "status", "reason", "first_session", "last_session",
    "initial_training_sessions", "evaluation_sessions", "model_fits", "strategy",
    "cash", "shares", "commission_bps", "slippage_bps", "min_probability", "retrain_every",
    "end_value", "return_pct", "max_drawdown_pct", "closed_trades", "filled_orders",
    "rejected_orders",
)


class BuyAndHold(bt.Strategy):
    params = (("test_from", None),)

    def __init__(self):
        self.buy_submitted = False

    def next(self):
        if not self.buy_submitted and self.data.datetime.date(0) >= self.p.test_from:
            self.buy()
            self.buy_submitted = True


@dataclass
class StockBenchmark:
    first_session: date
    last_session: date
    initial_training_sessions: int
    evaluation_sessions: int
    model_fits: int
    results: dict[str, Result]


def walk_forward_directions(bars, symbol, start, retrain_every, min_probability):
    directions = {}
    fits = 0
    for first in range(start, len(bars), retrain_every):
        stop = min(first + retrain_every, len(bars))
        # The fit builds forward labels inside this prefix, never across the fold boundary.
        model = fit_baseline(bars.iloc[:first], symbol)
        fold = predict_directions(
            model, bars.iloc[:stop], symbol, bars.index[first].date(), min_probability
        )
        directions.update(fold)
        fits += 1
    return directions, fits


def benchmark_stock(bars, symbol, test_from, test_until, retrain_every, min_probability, settings):
    if test_until is not None:
        bars = bars.loc[bars.index < pd.Timestamp(test_until, tz="UTC")]
    start = bars.index.searchsorted(pd.Timestamp(test_from, tz="UTC"))
    if len(bars) - start < 2:
        raise ValueError("Need at least two evaluation sessions in the chosen date range.")

    directions, fits = walk_forward_directions(bars, symbol, start, retrain_every, min_probability)
    first_session = bars.index[start].date()
    strategies = (
        (HoldoutMACD, {"test_from": first_session}),
        (ModelStrategy, {"directions": directions}),
        (BuyAndHold, {"test_from": first_session}),
    )
    results = {
        name: backtest(bars, first_session, strategy, broker_settings=settings, **params)
        for name, (strategy, params) in zip(STRATEGIES, strategies, strict=True)
    }
    return StockBenchmark(
        first_session, bars.index[-1].date(), start, len(bars) - start, fits, results
    )


def report_rows(source, symbol, benchmark, config):
    for name, result in benchmark.results.items():
        yield {
            **config,
            "source": source.name,
            "symbol": symbol,
            "status": "ok",
            "first_session": benchmark.first_session,
            "last_session": benchmark.last_session,
            "initial_training_sessions": benchmark.initial_training_sessions,
            "evaluation_sessions": benchmark.evaluation_sessions,
            "model_fits": benchmark.model_fits,
            "strategy": name,
            "end_value": result.end_value,
            "return_pct": result.return_pct,
            "max_drawdown_pct": result.max_drawdown_pct,
            "closed_trades": result.closed_trades,
            "filled_orders": result.filled_orders,
            "rejected_orders": result.rejected_orders,
        }


def save_report(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as directory:
        temporary = Path(directory) / "report.csv"
        with temporary.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=REPORT_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--csv", type=Path, action="append", help="Single-stock daily CSV; repeatable")
    inputs.add_argument("--data-dir", type=Path, help="Directory of single-stock daily CSVs")
    parser.add_argument("--test-from", type=date.fromisoformat, help="Evaluation start (inclusive)")
    parser.add_argument("--test-until", type=date.fromisoformat, help="Evaluation end (exclusive)")
    parser.add_argument("--retrain-every", type=int, default=21, help="Refit every N trading sessions")
    parser.add_argument("--cash", type=float, default=BrokerSettings.cash)
    parser.add_argument("--shares", type=int, default=BrokerSettings.stake)
    parser.add_argument("--commission-bps", type=float, default=BrokerSettings.commission * 10_000)
    parser.add_argument("--slippage-bps", type=float, default=0)
    parser.add_argument("--min-probability", type=float, default=0.45)
    parser.add_argument("--report", type=Path, help="Save per-stock results and skips to a CSV")
    args = parser.parse_args()

    if args.csv or args.data_dir is not None:
        if args.test_from is None:
            parser.error("--test-from is required with custom input.")
        if args.data_dir is not None:
            paths = sorted(path for path in args.data_dir.glob("*.csv") if path.is_file())
            if not paths:
                parser.error(f"No CSV files found in {args.data_dir}.")
        else:
            paths = args.csv
    else:
        paths = DEMO_CSVS
        args.test_from = args.test_from or DEMO_START
        args.test_until = args.test_until or DEMO_END

    if args.test_until is not None and args.test_until <= args.test_from:
        parser.error("--test-until must be later than --test-from.")
    if args.retrain_every < 1 or not 0 <= args.min_probability <= 1:
        parser.error("--retrain-every must be positive; --min-probability must be between 0 and 1.")
    if args.report is not None and args.report.resolve() in {path.resolve() for path in paths}:
        parser.error("--report must not replace an input CSV.")
    try:
        settings = BrokerSettings(
            cash=args.cash, stake=args.shares, commission=args.commission_bps / 10_000,
            slippage=args.slippage_bps / 10_000,
        )
    except ValueError as exc:
        parser.error(str(exc))

    os.environ.setdefault("LOKY_MAX_CPU_COUNT", "2")
    config = {
        "cash": args.cash, "shares": args.shares, "commission_bps": args.commission_bps,
        "slippage_bps": args.slippage_bps, "min_probability": args.min_probability,
        "retrain_every": args.retrain_every,
    }
    evaluated = {}
    rows = []
    print(
        f"{'Ticker':<12}{'From':<12}{'Through':<12}{'Fits':>5}"
        f"{'MACD %':>10}{'ML %':>10}{'Hold %':>10}", flush=True,
    )
    for path in paths:
        symbol = ""
        try:
            symbol, bars = load_bars(path)
            if symbol in evaluated:
                raise ValueError(f"Ticker {symbol} was already evaluated.")
            benchmark = benchmark_stock(
                bars, symbol, args.test_from, args.test_until, args.retrain_every,
                args.min_probability, settings,
            )
        except (OSError, ValueError, LightGBMError) as exc:
            print(f"Skipped {path.name}: {exc}", file=sys.stderr)
            rows.append({
                **config, "source": path.name, "symbol": symbol, "status": "skipped",
                "reason": str(exc),
            })
            continue
        evaluated[symbol] = benchmark
        rows.extend(report_rows(path, symbol, benchmark, config))
        returns = "".join(f"{result.return_pct:>10.2f}" for result in benchmark.results.values())
        print(
            f"{symbol:<12}{str(benchmark.first_session):<12}{str(benchmark.last_session):<12}"
            f"{benchmark.model_fits:>5}{returns}", flush=True,
        )
        for name, result in benchmark.results.items():
            if result.rejected_orders:
                print(
                    f"{symbol} | {name}: {result.rejected_orders} rejected order(s).",
                    file=sys.stderr,
                )

    if not evaluated:
        parser.exit(1, "No tickers could be evaluated.\n")
    print(f"\nEvaluated {len(evaluated)}/{len(paths)} inputs. Median per-ticker returns:")
    for name in STRATEGIES:
        value = median(benchmark.results[name].return_pct for benchmark in evaluated.values())
        print(f"  {name:<14}{value:>8.2f}%")
    if args.report is not None:
        try:
            save_report(args.report, rows)
        except OSError as exc:
            parser.exit(1, f"Could not save report: {exc}\n")
        print(f"Saved {args.report}")


if __name__ == "__main__":
    main()
