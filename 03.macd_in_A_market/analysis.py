import argparse
from pathlib import Path
import pickle


def main():
    parser = argparse.ArgumentParser(description="分析批量 MACD 回测结果")
    parser.add_argument(
        "result_file", nargs="?", type=Path, default=Path("batch_macd_result.txt"),
        help="本地 batch_macd.py 生成的可信结果文件",
    )
    args = parser.parse_args()

    with args.result_file.open("rb") as stream:
        data = pickle.load(stream)
    if not data:
        parser.exit(1, "没有可分析的回测结果。\n")

    positive = sum(value > 0 for value in data.values())
    ten_pos = [stock for stock, value in data.items() if value > 0.1]
    ten_neg = sum(value < -0.1 for value in data.values())
    max_stock = max(data, key=data.get)
    print(f'最高收益的股票： {max_stock}, 达到 {data[max_stock]}')
    print(f'正收益数量: {positive}, 非正收益数量: {len(data) - positive}')
    print(f'+10%数量: {len(ten_pos)}, -10%数量: {ten_neg}')
    print(f'收益10%以上的股票: {ten_pos}')


if __name__ == "__main__":
    main()
