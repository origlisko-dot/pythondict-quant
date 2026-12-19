"""Run the single-stock examples without opening graphical windows."""

import argparse
from pathlib import Path
import runpy

import backtrader.plot  # Sets a GUI backend on import; select Agg afterward.
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parent
EXAMPLES = {
    "cash": "01.begin/cash.py",
    "macd": "02.easy_macd_strategy/macd.py",
    "kdj": "04.kdj_with_macd/kdj.py",
    "kdj-macd": "04.kdj_with_macd/kdj_macd.py",
    "average-profit": "06.average_profit/macd.py",
    "harami": "07.harami/harami.py",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("example", nargs="?", default="all", choices=["all", *EXAMPLES])
    parser.add_argument("--plot-dir", type=Path, help="Save available charts as PNGs here")
    args = parser.parse_args()

    plt.switch_backend("Agg")
    if args.plot_dir is not None:
        args.plot_dir.mkdir(parents=True, exist_ok=True)

    examples = EXAMPLES if args.example == "all" else (args.example,)
    for name in examples:
        print(f"\n=== {name} ===", flush=True)
        try:
            runpy.run_path(str(ROOT / EXAMPLES[name]), run_name="__main__")
            if args.plot_dir is not None:
                figures = plt.get_fignums()
                for index, number in enumerate(figures, start=1):
                    suffix = f"-{index}" if len(figures) > 1 else ""
                    destination = args.plot_dir / f"{name}{suffix}.png"
                    plt.figure(number).savefig(destination, dpi=150)
                    print(f"Saved {destination}")
        finally:
            plt.close("all")


if __name__ == "__main__":
    main()
