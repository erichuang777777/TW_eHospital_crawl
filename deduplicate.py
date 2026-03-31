"""
去除 CSV 中重複的問題：若 Question 欄位前 50 字相同則視為重複，保留第一筆。
輸出乾淨的 clean_output.csv，並重新編號 No。
"""

import csv
import re
import sys

INPUT_FILE = "output.csv"
OUTPUT_FILE = "clean_output.csv"
PREFIX_LEN = 50


def normalize(text: str) -> str:
    """壓縮所有空白（含全形空格）後取前 50 字，用於去重比對"""
    return re.sub(r"\s+", "", text)[:PREFIX_LEN]


def deduplicate(input_path: str = INPUT_FILE, output_path: str = OUTPUT_FILE) -> None:
    seen: set[str] = set()
    kept = []
    removed = 0

    with open(input_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        for row in reader:
            prefix = normalize(row.get("Question", ""))
            if prefix in seen:
                removed += 1
            else:
                seen.add(prefix)
                kept.append(row)

    # 重新編號
    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for i, row in enumerate(kept, start=1):
            row["No"] = i
            writer.writerow(row)

    print(f"完成：移除重複 {removed} 筆，保留 {len(kept)} 筆，輸出至 {output_path}")


if __name__ == "__main__":
    inp = sys.argv[1] if len(sys.argv) > 1 else INPUT_FILE
    out = sys.argv[2] if len(sys.argv) > 2 else OUTPUT_FILE
    deduplicate(inp, out)
