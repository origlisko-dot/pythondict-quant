import os

import pymysql

from backtrader import date2num
from backtrader.feed import DataBase


def connect_db(*, database=None):
    user = os.environ.get("MYSQL_USER")
    if not user:
        raise ValueError("请设置 MYSQL_USER 环境变量。")

    return pymysql.connect(
        host=os.environ.get("MYSQL_HOST", "127.0.0.1"),
        port=int(os.environ.get("MYSQL_PORT", "3306")),
        user=user,
        password=os.environ.get("MYSQL_PASSWORD", ""),
        database=database or os.environ.get("MYSQL_DATABASE", "golden_stone"),
        connect_timeout=5,
    )


class MySQLData(DataBase):
    """读取 stock_normalk，日期范围为 [fromdate, todate)。"""

    params = (("ts_code", ""),)
    lines = ("turnover", "turnover_rate")

    def start(self):
        super().start()
        if not self.p.ts_code:
            raise ValueError("请指定股票代码 ts_code。")

        query = "SELECT * FROM stock_normalk WHERE ts_code = %s"
        values = [self.p.ts_code]
        if self.p.fromdate is not None:
            query += " AND trade_time >= %s"
            values.append(self.p.fromdate)
        if self.p.todate is not None:
            query += " AND trade_time < %s"
            values.append(self.p.todate)
        query += " ORDER BY trade_time ASC"

        with connect_db() as db, db.cursor() as cursor:
            cursor.execute(query, tuple(values))
            self._rows = iter(cursor.fetchall())

    def _load(self):
        try:
            row = next(self._rows)
        except StopIteration:
            return False

        # 保持原教程的列顺序；旧表的价格、成交量等列不必重命名。
        self.lines.datetime[0] = date2num(row[3])
        self.lines.open[0] = float(row[4])
        self.lines.high[0] = float(row[5])
        self.lines.low[0] = float(row[6])
        self.lines.close[0] = float(row[7])
        self.lines.volume[0] = float(row[8])
        self.lines.turnover[0] = float(row[9])
        self.lines.turnover_rate[0] = float(row[12])
        return True
