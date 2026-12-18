import csv
from datetime import date, timedelta
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "07.harami" / "603186.SH.csv"


class OfflineBacktestsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cwd = Path(folder.name)
        self.env = os.environ.copy()
        for name in ("DISPLAY", "WAYLAND_DISPLAY", "MPLBACKEND"):
            self.env.pop(name, None)
        self.env.update(MPLCONFIGDIR=str(self.cwd / "matplotlib"), PYTHONIOENCODING="utf-8")

    def run_script(self, script, *args, expected_status=0):
        completed = subprocess.run(
            [sys.executable, str(ROOT / script), *args],
            cwd=self.cwd,
            env=self.env,
            capture_output=True,
            encoding="utf-8",
            timeout=40,
        )
        self.assertEqual(
            completed.returncode, expected_status, completed.stdout[-2000:] + completed.stderr
        )
        return completed

    def assert_png(self, path):
        with path.open("rb") as image:
            self.assertEqual(image.read(8), b"\x89PNG\r\n\x1a\n")
        self.assertGreater(path.stat().st_size, 1024)

    def sample_data(self):
        data = self.cwd / "stock data"
        data.mkdir()
        shutil.copyfile(SAMPLE, data / SAMPLE.name)
        return data

    def test_single_stock_examples_run_headless_and_save_plots(self):
        output_dir = self.cwd / "backtests" / "single"
        completed = self.run_script("run_backtests.py", "--plot-dir", str(output_dir))

        self.assertIn("Ending Value 952650.88", completed.stdout)
        self.assertEqual(
            re.findall(r"Final Portfolio Value: (\d+\.\d+)", completed.stdout),
            ["12691.86", "9048.37", "10057.06", "12691.86", "9478.31"],
        )
        self.assertEqual(
            {path.stem for path in output_dir.glob("*.png")},
            {"macd", "kdj", "kdj-macd", "average-profit", "harami"},
        )
        for path in output_dir.glob("*.png"):
            self.assert_png(path)

    def test_macd_batch_result_is_readable_by_analysis(self):
        data = self.sample_data()
        with SAMPLE.open(encoding="utf-8") as stream:
            (data / "empty.csv").write_text(stream.readline(), encoding="utf-8")

        output = self.cwd / "reports" / "batch_macd_result.txt"
        completed = self.run_script(
            "03.macd_in_A_market/batch_macd.py", "--data-dir", str(data), "--output", str(output)
        )
        self.assertIn("1/2", completed.stdout)
        self.assertIn("empty.csv:", completed.stderr)
        analysis = self.run_script("03.macd_in_A_market/analysis.py", str(output))
        self.assertIn("最高收益的股票： 603186.SH,", analysis.stdout)

    def test_kdj_macd_batch_runs_on_csv_data(self):
        completed = self.run_script(
            "05.kdj_macd_in_A_market/batch_kdj_macd.py", "--data-dir", str(self.sample_data())
        )
        self.assertIn("1/1", completed.stdout)

    def test_harami_batch_can_plot_with_a_stock_that_has_no_closed_trades(self):
        data = self.sample_data()
        start = date(2019, 1, 1)
        with (data / "flat.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(
                ["", "ts_code", "trade_date", "open", "high", "low", "close",
                 "pre_close", "change", "pct_chg", "vol", "amount"]
            )
            for day in range(60):
                day_text = (start + timedelta(days=day)).strftime("%Y%m%d")
                writer.writerow([day, "flat", day_text, 10, 10, 10, 10, 10, 0, 0, 10, 100])

        output = self.cwd / "reports" / "harami.png"
        completed = self.run_script(
            "08.harami_in_A_market/batch_harami.py", "--data-dir", str(data),
            "--plot-file", str(output),
        )
        self.assertIn("2/2", completed.stdout)
        self.assertIn("无已平仓交易: 1", completed.stdout)
        self.assertNotIn("RuntimeWarning", completed.stderr)
        self.assert_png(output)

    def test_missing_csv_directory_does_not_replace_an_existing_macd_result(self):
        output = self.cwd / "batch_macd_result.txt"
        output.write_bytes(b"existing result")
        completed = self.run_script(
            "03.macd_in_A_market/batch_macd.py", "--data-dir", "missing",
            "--output", str(output), expected_status=2,
        )
        self.assertIn("找不到 CSV 文件", completed.stderr)
        self.assertEqual(output.read_bytes(), b"existing result")


if __name__ == "__main__":
    unittest.main()
