from contextlib import redirect_stdout
from datetime import date
from io import StringIO
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd
from trading_ml.models.technical.baseline import TechnicalBaseline

from compare_ml import (
    DEFAULT_CSV,
    ModelStrategy,
    backtest,
    fit_baseline,
    load_bars,
    main,
    predict_directions,
)


class ModelComparisonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(patch.dict(os.environ, {"LOKY_MAX_CPU_COUNT": "2"}))
        cls.symbol, cls.bars = load_bars(DEFAULT_CSV)
        cls.train, cls.test = cls.bars.iloc[:216], cls.bars.iloc[216:]
        cls.start = cls.test.index[0].date()
        cls.model = fit_baseline(cls.train, cls.symbol)

    def test_no_holdout_bars_are_passed_to_training(self):
        with (
            patch.object(
                TechnicalBaseline, "fit", autospec=True, return_value=self.model
            ) as fit,
            patch.object(sys, "argv", ["compare_ml.py", "--test-from", self.start.isoformat()]),
            redirect_stdout(StringIO()),
        ):
            main()
        fit.assert_called_once()
        pd.testing.assert_frame_equal(fit.call_args.args[1][self.symbol], self.train)

    def test_signals_use_only_prices_available_at_that_close(self):
        prefix = self.bars.iloc[:-17]
        expected = predict_directions(self.model, prefix, self.symbol, self.start, 0)
        actual = predict_directions(self.model, self.bars, self.symbol, self.start, 0)
        prefix_days = prefix.index[prefix.index >= self.test.index[0]].date
        self.assertEqual(expected, {day: actual[day] for day in prefix_days})
        self.assertEqual(list(actual), list(self.test.index.date))

    def test_signal_on_close_fills_at_next_open(self):
        days = pd.to_datetime(["2020-01-02", "2020-01-03", "2020-01-06", "2020-01-07"], utc=True)
        bars = pd.DataFrame(
            {"open": [9, 10, 15, 16], "close": [9, 12, 20, 18], "high": [9, 12, 20, 18],
             "low": [9, 10, 15, 16], "volume": [100] * 4},
            index=days,
        )
        entry, exit_ = date(2020, 1, 3), date(2020, 1, 6)
        result = backtest(bars, entry, ModelStrategy, directions={entry: 1, exit_: -1})
        self.assertEqual(list(result.equity.index), list(days[1:].date))
        self.assertEqual(result.equity.loc[entry], 10_000)
        self.assertAlmostEqual(result.equity.loc[exit_], 10_492.50)
        self.assertAlmostEqual(result.end_value, 10_084.50)
        self.assertEqual(result.closed_trades, 1)

    def test_default_command_writes_headless_comparison(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "plots" / "comparison.png"
            env = os.environ.copy()
            for name in ("DISPLAY", "WAYLAND_DISPLAY", "MPLBACKEND"):
                env.pop(name, None)
            env["MPLCONFIGDIR"] = str(Path(directory) / "matplotlib")
            completed = subprocess.run(
                [sys.executable, str(DEFAULT_CSV.with_name("compare_ml.py")), "--plot-file", str(output)],
                cwd=directory,
                env=env,
                capture_output=True,
                encoding="utf-8",
                timeout=40,
                check=True,
            )
            self.assertIn("Training: 216 sessions", completed.stdout)
            self.assertIn("Evaluation: 93 sessions", completed.stdout)
            self.assertRegex(completed.stdout, r"(?m)^MACD\s+\d+\.\d{2}")
            self.assertRegex(completed.stdout, r"(?m)^Py-ML-Model\s+\d+\.\d{2}")
            with output.open("rb") as image:
                self.assertEqual(image.read(8), b"\x89PNG\r\n\x1a\n")
            self.assertGreater(output.stat().st_size, 1024)

    def test_rejects_duplicate_trading_sessions(self):
        with tempfile.TemporaryDirectory() as directory:
            frame = pd.read_csv(DEFAULT_CSV, nrows=2)
            frame.loc[1, "trade_date"] = frame.loc[0, "trade_date"]
            source = Path(directory) / "duplicate.csv"
            frame.to_csv(source, index=False)
            with self.assertRaisesRegex(ValueError, "one bar per trading date"):
                load_bars(source)


if __name__ == "__main__":
    unittest.main()
