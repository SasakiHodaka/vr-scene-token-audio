"""5時間枠のシーン作業におけるクォータ消費予測CLI。"""
from __future__ import annotations
import argparse
import csv
from datetime import datetime
from pathlib import Path
import sys

STAGES = (("GPT-6.3 Astra Medium / 設計", 45, 15.0),
          ("GPT-6 Luna Medium / 研究開発", 150, 50.0),
          ("GPT-6.3 Astra Medium / 難題・最終評価", 75, 25.0),
          ("予備枠（緊急対応）", 30, 10.0))
TOTAL_MINUTES = sum(stage[1] for stage in STAGES)
RESERVE = 10.0


def build_parser():
    parser = argparse.ArgumentParser(description="5時間枠のクォータ残量と残工程を予測します。")
    parser.add_argument("completed_rates", nargs="*", type=float, metavar="消費率", help="完了工程の実測消費率(0〜100)、先頭工程から順に最大4件")
    parser.add_argument("--remaining", type=float, metavar="PCT", help="現在の実残量%% (省略時は満枠から経過分を差し引く)")
    parser.add_argument("--elapsed", type=float, metavar="MIN", help="経過分(0〜300)。省略時は完了工程数から算出")
    parser.add_argument("--csv", dest="csv_path", metavar="PATH", help="予測工程をCSVへ追記")
    return parser


def calculate(rates, remaining, elapsed):
    if len(rates) > len(STAGES):
        raise ValueError("完了工程の実測値は最大4件です")
    if remaining is not None and not 0 <= remaining <= 100:
        raise ValueError("現在残量は0〜100の範囲で指定してください")
    if any(not 0 <= value <= 100 for value in rates):
        raise ValueError("実測消費率は0〜100の範囲で指定してください")
    completed_minutes = sum(stage[1] for stage in STAGES[:len(rates)])
    if elapsed is None:
        elapsed = float(completed_minutes)
    if not 0 <= elapsed <= TOTAL_MINUTES:
        raise ValueError("経過分は0〜300の範囲で指定してください")
    if elapsed < completed_minutes:
        raise ValueError("経過分が完了工程の終了時点より前です")

    elapsed_cursor = 0.0
    rows = []
    forecast = 0.0
    for index, (model, duration, estimate) in enumerate(STAGES):
        start, end = elapsed_cursor, elapsed_cursor + duration
        elapsed_cursor = end
        actual = rates[index] if index < len(rates) else None
        rate = actual if actual is not None else estimate
        kind = "実測" if actual is not None else "推計"
        fraction = max(0.0, end - max(start, elapsed)) / duration
        future = rate * fraction
        forecast += future
        rows.append({"工程": index + 1, "モデル": model, "所要分": duration, "区分": kind,
                     "消費率_pct": rate, "残り工程比": fraction, "今後消費_pct": future})
    if remaining is None:
        remaining = 100 - sum(row["消費率_pct"] for row in rows) + forecast
    predicted = remaining - forecast
    return elapsed, rows, forecast, predicted


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        elapsed, rows, forecast, predicted = calculate(args.completed_rates, args.remaining, args.elapsed)
    except ValueError as exc:
        print(f"エラー: {exc}", file=sys.stderr)
        return 2
    current = predicted + forecast
    source = "入力" if args.remaining is not None else "計算"
    print(f"経過: {elapsed:g}/{TOTAL_MINUTES} 分　現在残量({source}): {current:.1f}%")
    print(f"合計消費率（実測と推計の合算）: {sum(row['消費率_pct'] for row in rows):.2f}%")
    for row in rows:
        print(f"  {row['工程']}. {row['モデル']} ({row['区分']} {row['消費率_pct']:g}%) 今後 {row['今後消費_pct']:.2f}%")
    print(f"今後の予測消費: {forecast:.2f}%　終了時予測残量: {predicted:.2f}%")
    if current <= RESERVE + 1e-9:
        print("残量10%以下。通常運転を終了します。")
    elif predicted <= RESERVE + 1e-9:
        action = "低消費モデルへの切替・作業短縮を推奨します。" if forecast else "次回の配分を調整してください。"
        print(f"予測残量10%未満。{action}")
    else:
        print("残量10%超。予備枠ではなく通常運転枠です。")
    if args.csv_path:
        path = Path(args.csv_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().astimezone().isoformat()
        new_file = not path.exists() or path.stat().st_size == 0
        with path.open("a", newline="", encoding="utf-8-sig") as stream:
            fields = ["経過分", "現在残量_pct", "工程", "モデル", "所要分", "区分", "消費率_pct", "残り工程比", "今後消費_pct", "終了時予測残量_pct"]
            writer = csv.DictWriter(stream, fieldnames=["記録日時", "残量区分", *fields])
            if new_file:
                writer.writeheader()
            for row in rows:
                writer.writerow({"記録日時": timestamp, "残量区分": source, "経過分": elapsed, "現在残量_pct": current, **row,
                                 "終了時予測残量_pct": predicted})
        print(f"CSV追記: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
