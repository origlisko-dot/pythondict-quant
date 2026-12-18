from datetime import datetime
from decimal import Decimal
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import backtrader as bt

from stock_datafeed import MySQLData, connect_db


CHAPTER = Path(__file__).resolve().parent


class RecordBars(bt.Strategy):
    def __init__(self):
        self.bars = []

    def next(self):
        self.bars.append(
            (
                self.data.datetime.datetime(0),
                self.data.open[0],
                self.data.high[0],
                self.data.low[0],
                self.data.close[0],
                self.data.volume[0],
                self.data.turnover[0],
                self.data.turnover_rate[0],
            )
        )


class MySQLDataTest(unittest.TestCase):
    @patch("stock_datafeed.connect_db")
    def test_passes_stock_and_date_bounds_and_loads_legacy_columns(self, connect):
        start = datetime(2019, 1, 2)
        end = datetime(2019, 1, 3)
        connection = connect.return_value
        cursor_manager = connection.__enter__.return_value.cursor.return_value
        cursor = cursor_manager.__enter__.return_value
        cursor.fetchall.return_value = [
            (1, "603186.SH", "SH", start, Decimal("15.3"), Decimal("15.33"),
             Decimal("15.05"), Decimal("15.16"), 11840.01, Decimal("17962.218"),
             15.15, 0.01, Decimal("2.25"))
        ]

        cerebro = bt.Cerebro()
        cerebro.adddata(MySQLData(ts_code="603186.SH", fromdate=start, todate=end))
        cerebro.addstrategy(RecordBars)
        [result] = cerebro.run()

        cursor.execute.assert_called_once_with(
            "SELECT * FROM stock_normalk WHERE ts_code = %s "
            "AND trade_time >= %s AND trade_time < %s ORDER BY trade_time ASC",
            ("603186.SH", start, end),
        )
        self.assertEqual(
            result.bars, [(start, 15.3, 15.33, 15.05, 15.16, 11840.01, 17962.218, 2.25)]
        )
        cursor_manager.__exit__.assert_called_once()
        connection.__exit__.assert_called_once()

    @patch("stock_datafeed.connect_db")
    def test_unbounded_feed_closes_connection_when_query_fails(self, connect):
        connection = connect.return_value
        cursor_manager = connection.__enter__.return_value.cursor.return_value
        cursor = cursor_manager.__enter__.return_value
        cursor.execute.side_effect = RuntimeError("query failed")

        with self.assertRaisesRegex(RuntimeError, "query failed"):
            MySQLData(ts_code="603186.SH").start()

        cursor.execute.assert_called_once_with(
            "SELECT * FROM stock_normalk WHERE ts_code = %s ORDER BY trade_time ASC",
            ("603186.SH",),
        )
        cursor_manager.__exit__.assert_called_once()
        connection.__exit__.assert_called_once()

    def test_requires_user_instead_of_opening_a_default_root_connection(self):
        with patch.dict(os.environ, {}, clear=True), patch(
            "stock_datafeed.pymysql.connect"
        ) as connect:
            with self.assertRaisesRegex(ValueError, "MYSQL_USER"):
                connect_db()
        connect.assert_not_called()


@unittest.skipUnless(os.environ.get("RUN_MYSQL_DEMO_TESTS") == "1", "需要本地 MySQL 演示数据库")
class MySQLDemoTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.cwd = Path(directory.name)
        self.env = os.environ.copy()
        for name in ("DISPLAY", "WAYLAND_DISPLAY", "MPLBACKEND"):
            self.env.pop(name, None)
        self.env.update(
            MYSQL_DATABASE="backtrader_demo", MPLCONFIGDIR=str(self.cwd / "matplotlib"),
            PYTHONIOENCODING="utf-8"
        )

    def run_script(self, script, *args, status=0):
        completed = subprocess.run(
            [sys.executable, str(CHAPTER / script), *args],
            cwd=self.cwd,
            env=self.env,
            capture_output=True,
            encoding="utf-8",
            timeout=25,
        )
        self.assertEqual(completed.returncode, status, completed.stderr)
        return completed

    def test_seed_is_repeatable_and_macd_exports_a_chart(self):
        self.run_script("seed_demo.py")
        self.run_script("seed_demo.py")
        output = self.cwd / "charts" / "mysql.png"

        completed = self.run_script(
            "macd.py", "--stock", "603186.SH", "--plot-file", str(output)
        )

        self.assertIn("Loaded 309 trading bars for 603186.SH", completed.stdout)
        self.assertIn("Final Portfolio Value: 12691.86", completed.stdout)
        with output.open("rb") as image:
            self.assertEqual(image.read(8), b"\x89PNG\r\n\x1a\n")
        self.assertGreater(output.stat().st_size, 1024)

    def test_macd_reports_empty_and_short_date_ranges(self):
        self.run_script("seed_demo.py")
        for stock, count in (("NO_SUCH_STOCK", 0), ("603186.SH", 2)):
            with self.subTest(stock=stock):
                completed = self.run_script(
                    "macd.py", "--stock", stock, "--from-date", "2019-01-02",
                    "--to-date", "2019-01-04", "--no-plot", status=1
                )
                self.assertIn(f"只有 {count} 根", completed.stderr)
                self.assertNotIn("Final Portfolio Value", completed.stdout)


if __name__ == "__main__":
    unittest.main()
