import csv
from datetime import date
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from benchmark_ml import BuyAndHold, benchmark_stock, walk_forward_directions
from compare_ml import DEFAULT_CSV, BrokerSettings, backtest


class WalkForwardTest(unittest.TestCase):
    @patch("benchmark_ml.predict_directions")
    @patch("benchmark_ml.fit_baseline")
    def test_each_fit_and_prediction_stop_at_their_own_window_boundary(self, fit, predict):
        days = pd.bdate_range("2020-01-01", periods=13, tz="UTC")
        bars = pd.DataFrame({"close": range(len(days))}, index=days)
        models = [object(), object(), object()]
        fit.side_effect = models
        predict.side_effect = lambda model, prefix, symbol, first, probability: {
            day: 1 for day in prefix.index.date if day >= first
        }
        directions, fits = walk_forward_directions(bars, "TEST", 5, 3, 0.45)

        self.assertEqual(fits, 3)
        self.assertEqual(list(directions), list(days[5:].date))
        for index, (left, right) in enumerate(((5, 8), (8, 11), (11, 13))):
            train, symbol = fit.call_args_list[index].args
            pd.testing.assert_frame_equal(train, bars.iloc[:left])
            self.assertEqual(symbol, "TEST")
            model, prefix, symbol, first, probability = predict.call_args_list[index].args
            pd.testing.assert_frame_equal(prefix, bars.iloc[:right])
            self.assertIs(model, models[index])
            self.assertEqual((symbol, first, probability), ("TEST", days[left].date(), 0.45))

    @staticmethod
    def trading_bars():
        days = pd.bdate_range("2020-01-02", periods=7, tz="UTC")
        return pd.DataFrame({
            "open": [8, 9, 9, 11, 12, 15, 18],
            "close": [8, 9, 10, 12, 14, 16, 19],
            "high": [9, 10, 11, 13, 15, 17, 20],
            "low": [7, 8, 8, 10, 11, 14, 17],
            "volume": [1_000] * 7,
        }, index=days)

    @patch("benchmark_ml.predict_directions")
    @patch("benchmark_ml.fit_baseline")
    def test_trades_cross_folds_with_next_open_costs_and_exclusive_end(self, fit, predict):
        bars = self.trading_bars()
        start, end = date(2020, 1, 6), date(2020, 1, 10)
        predict.side_effect = [{date(2020, 1, 7): 1}, {date(2020, 1, 8): -1}]
        benchmark = benchmark_stock(
            bars, "TEST", start, end, 2, 0.45,
            BrokerSettings(cash=1_000, stake=10, commission=0.01, slippage=0.01),
        )
        self.assertEqual(fit.call_count, 2)
        self.assertEqual(benchmark.model_fits, 2)
        self.assertEqual(benchmark.evaluation_sessions, 4)
        self.assertEqual(benchmark.last_session, date(2020, 1, 9))
        ml = benchmark.results["Py-ML-Model"]
        self.assertEqual(ml.equity.loc[date(2020, 1, 7)], 1_000)
        self.assertAlmostEqual(ml.equity.loc[date(2020, 1, 8)], 1_017.588)
        self.assertAlmostEqual(ml.end_value, 1_024.603)
        self.assertAlmostEqual(ml.return_pct, 2.4603)
        self.assertEqual((ml.filled_orders, ml.closed_trades, ml.rejected_orders), (2, 1, 0))

        hold = benchmark.results["Buy and hold"]
        self.assertEqual(hold.equity.loc[start], 1_000)
        self.assertAlmostEqual(hold.end_value, 1_047.789)
        self.assertEqual((hold.filled_orders, hold.closed_trades), (1, 0))

    def test_budget_rejection_is_distinguished_from_an_absence_of_signals(self):
        start = date(2020, 1, 6)
        result = backtest(
            self.trading_bars(), start, BuyAndHold, test_from=start,
            broker_settings=BrokerSettings(cash=10, stake=10),
        )
        self.assertEqual(result.end_value, 10)
        self.assertEqual((result.filled_orders, result.rejected_orders), (0, 1))


class BenchmarkCLITest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.cwd = Path(directory)
        self.report = self.cwd / "reports" / "benchmark.csv"
        self.inputs = self.cwd / "inputs"
        self.inputs.mkdir()

    def run_benchmark(self, *args, status=0):
        env = os.environ.copy()
        env["LOKY_MAX_CPU_COUNT"] = "2"
        for key in ("DISPLAY", "WAYLAND_DISPLAY", "MPLBACKEND"):
            env.pop(key, None)
        command = DEFAULT_CSV.with_name("benchmark_ml.py").resolve()
        completed = subprocess.run(
            [sys.executable, str(command), *args, "--report", str(self.report)],
            cwd=self.cwd, env=env, capture_output=True, text=True, encoding="utf-8", timeout=45,
        )
        self.assertEqual(completed.returncode, status, completed.stdout + completed.stderr)
        return completed

    def read_report(self):
        with self.report.open(newline="", encoding="utf-8") as stream:
            return list(csv.DictReader(stream))

    def test_default_benchmark_evaluates_five_symbols_in_the_same_period(self):
        completed = self.run_benchmark()
        self.assertIn("Evaluated 5/5 inputs", completed.stdout)
        rows = self.read_report()
        self.assertEqual(len(rows), 15)
        self.assertEqual({row["status"] for row in rows}, {"ok"})
        self.assertEqual(len({row["symbol"] for row in rows}), 5)
        self.assertEqual({row["strategy"] for row in rows}, {"MACD", "Py-ML-Model", "Buy and hold"})
        self.assertEqual({row["first_session"] for row in rows}, {"2020-01-02"})
        self.assertEqual({row["last_session"] for row in rows}, {"2020-04-10"})
        self.assertTrue(all(int(row["model_fits"]) > 1 for row in rows))

    def test_custom_directory_reports_skips_but_benchmarks_valid_input(self):
        shutil.copyfile(DEFAULT_CSV, self.inputs / "valid.csv")
        (self.inputs / "broken.csv").write_text("no_bars\n", encoding="utf-8")

        completed = self.run_benchmark(
            "--data-dir", str(self.inputs), "--test-from", "2020-01-02",
            "--test-until", "2020-02-01", "--cash", "5000",
            "--commission-bps", "8", "--slippage-bps", "5",
        )
        self.assertIn("Evaluated 1/2 inputs", completed.stdout)
        self.assertIn("Skipped broken.csv", completed.stderr)
        failure, *results = self.read_report()
        self.assertEqual(failure["status"], "skipped")
        self.assertIn("Missing CSV fields", failure["reason"])
        self.assertEqual(len(results), 3)
        for row in results:
            self.assertEqual(float(row["cash"]), 5_000)
            self.assertEqual(float(row["commission_bps"]), 8)
            self.assertEqual(float(row["slippage_bps"]), 5)
            self.assertLess(row["last_session"], "2020-02-01")

    def test_all_invalid_inputs_keep_previous_report(self):
        source = self.inputs / "broken.csv"
        source.write_text("ts_code,trade_date,open,high,low,close,vol\n", encoding="utf-8")
        self.report.parent.mkdir()
        self.report.write_text("existing report", encoding="utf-8")
        completed = self.run_benchmark("--csv", str(source), "--test-from", "2020-01-02", status=1)

        self.assertIn("The CSV has no trading bars", completed.stderr)
        self.assertIn("No tickers could be evaluated", completed.stderr)
        self.assertEqual(self.report.read_text(encoding="utf-8"), "existing report")


if __name__ == "__main__":
    unittest.main()
