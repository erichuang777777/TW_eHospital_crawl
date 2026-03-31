"""
將 output.jsonl 轉換為標準 CSV 格式
欄位：No, Category, Question, Answer_by_doctor, Difficulty_by_doctor
"""

import csv
import json
import sys

INPUT_FILE = "output.jsonl"
OUTPUT_FILE = "output.csv"
CATEGORY = "TaiwanEhospital"

# 甲狀腺「主題」關鍵字：問題的核心是甲狀腺疾病才排除
# 策略：問題內容中出現以下詞彙，且同時出現「甲狀腺」，才視為甲狀腺主題
THYROID_TOPIC_KEYWORDS = [
    "甲狀腺癌", "甲狀腺結節", "甲狀腺腫", "甲狀腺炎",
    "甲狀腺功能", "甲亢", "甲低", "甲狀腺亢進", "甲狀腺低下",
    "甲狀腺手術", "甲狀腺切除", "甲狀腺超音波", "甲狀腺穿刺",
    "碘131", "放射碘", "TSH", "甲促素",
]


def is_thyroid_related(record: dict) -> bool:
    question = record.get("question_content", "")
    # 只看問題內容，且必須是甲狀腺主題關鍵字才排除
    return any(kw in question for kw in THYROID_TOPIC_KEYWORDS)


def convert(input_path: str = INPUT_FILE, output_path: str = OUTPUT_FILE) -> None:
    records = []
    excluded = 0
    with open(input_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    r = json.loads(line)
                    if is_thyroid_related(r):
                        excluded += 1
                    else:
                        records.append(r)
                except json.JSONDecodeError:
                    pass

    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["No", "Category", "Question", "Answer_by_doctor", "Difficulty_by_doctor"])
        for i, r in enumerate(records, start=1):
            writer.writerow([
                i,
                CATEGORY,
                r.get("question_content", ""),
                r.get("reply_content", ""),
                "",  # Difficulty_by_doctor 之後補
            ])

    print(f"完成：排除甲狀腺相關 {excluded} 筆，保留 {len(records)} 筆，輸出至 {output_path}")


if __name__ == "__main__":
    inp = sys.argv[1] if len(sys.argv) > 1 else INPUT_FILE
    out = sys.argv[2] if len(sys.argv) > 2 else OUTPUT_FILE
    convert(inp, out)
