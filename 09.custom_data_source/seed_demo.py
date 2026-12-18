"""用仓库自带的行情 CSV 填充本地演示数据库。"""

import csv
from datetime import datetime
from pathlib import Path

from pymysql import MySQLError

from stock_datafeed import connect_db


DEMO_DATABASE = "backtrader_demo"
DEMO_CSV = Path(__file__).resolve().parents[1] / "02.easy_macd_strategy" / "603186.csv"

# 列顺序兼容原教程中的 stock_normalk 数据流。
CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS stock_normalk (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    ts_code VARCHAR(24) NOT NULL,
    market CHAR(2) NOT NULL,
    trade_time DATETIME NOT NULL,
    `open` DOUBLE NOT NULL,
    `high` DOUBLE NOT NULL,
    `low` DOUBLE NOT NULL,
    `close` DOUBLE NOT NULL,
    volume DOUBLE NOT NULL,
    turnover DOUBLE NOT NULL,
    previous_close DOUBLE NOT NULL,
    price_change DOUBLE NOT NULL,
    turnover_rate DOUBLE NOT NULL,
    UNIQUE KEY (ts_code, trade_time)
)
"""
INSERT_BARS = """
INSERT INTO stock_normalk (
    ts_code, market, trade_time, `open`, `high`, `low`, `close`,
    volume, turnover, previous_close, price_change, turnover_rate
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON DUPLICATE KEY UPDATE id = stock_normalk.id
"""


def main():
    with DEMO_CSV.open(newline="", encoding="utf-8") as stream:
        rows = [
            (
                row["ts_code"], "SH", datetime.strptime(row["trade_date"], "%Y%m%d"),
                float(row["open"]), float(row["high"]), float(row["low"]),
                float(row["close"]), float(row["vol"]), float(row["amount"]),
                float(row["pre_close"]), float(row["change"]),
                2.0,  # 原 CSV 未提供换手率；示例固定为 2%。
            )
            for row in csv.DictReader(stream)
        ]
    try:
        with connect_db(database=DEMO_DATABASE) as db, db.cursor() as cursor:
            cursor.execute(CREATE_TABLE)
            cursor.executemany(INSERT_BARS, rows)
            db.commit()
    except (MySQLError, ValueError) as exc:
        raise SystemExit(f"无法写入演示数据库 {DEMO_DATABASE}：{exc}") from None
    print(f"演示数据已就绪：{DEMO_DATABASE}.stock_normalk（CSV 共 {len(rows)} 根 K 线）")


if __name__ == "__main__":
    main()
