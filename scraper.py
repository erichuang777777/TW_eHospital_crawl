"""
MOHW QA Scraper
抓取台灣衛生福利部醫療諮詢網站乳房甲狀腺科問答資料
"""

import csv
import json
import logging
import os
import re
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from urllib.parse import urljoin, urlparse, parse_qs

import urllib3
import requests
from bs4 import BeautifulSoup

# 關閉 SSL 憑證驗證警告（目標網站使用非標準 CA）
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ---------------------------------------------------------------------------
# Logging 設定
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 資料模型
# ---------------------------------------------------------------------------
@dataclass
class QARecord:
    """一筆完整的問答記錄"""
    q_no: str               # 問答編號（來自 URL 參數，用於去重）
    question_date: str      # 提問日期（用於時間點過濾）
    question_content: str   # 提問內容
    reply_content: str      # 回覆內容
    doctor_name: str        # 醫師姓名（從 sender 格式解析）


# ---------------------------------------------------------------------------
# Rate_Limiter
# ---------------------------------------------------------------------------
def wait(delay: float = 1.0) -> None:
    """等待指定秒數（預設 1.0 秒）。"""
    time.sleep(delay)


# ---------------------------------------------------------------------------
# ListPage_Fetcher
# ---------------------------------------------------------------------------
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

_BASE_DOMAIN = "https://sp1.hso.mohw.gov.tw"


def fetch_all_urls(base_url: str, delay: float = 1.0) -> list[str]:
    """
    遍歷所有列表頁，回傳所有詳細頁面 URL。
    - 使用 Big5 解碼 HTTP 回應
    - 遇到非 200 狀態碼時記錄並跳過
    - 無下一頁連結時停止
    """
    headers = {"User-Agent": _USER_AGENT}
    urls: list[str] = []
    current_url: str | None = base_url

    while current_url is not None:
        logger.info("抓取列表頁：%s", current_url)
        try:
            response = requests.get(current_url, headers=headers, timeout=30, verify=False)
        except requests.RequestException as exc:
            logger.error("列表頁請求失敗：%s，原因：%s", current_url, exc)
            break

        if response.status_code != 200:
            logger.error(
                "列表頁回傳非 200 狀態碼：%s（狀態碼：%d），跳過該頁",
                current_url,
                response.status_code,
            )
            wait(delay)
            break

        html = response.content.decode("big5", errors="replace")
        soup = BeautifulSoup(html, "html.parser")

        # 收集所有指向 ShowDetail.php 的連結
        for a_tag in soup.find_all("a", href=True):
            href: str = a_tag["href"]
            if "ShowDetail.php" in href:
                full_url = urljoin(_BASE_DOMAIN + "/doctor/All/", href)
                urls.append(full_url)

        # 檢查是否有下一頁連結
        next_url: str | None = None
        for a_tag in soup.find_all("a", href=True):
            text = a_tag.get_text(strip=True)
            href = a_tag["href"]
            if "下一頁" in text and "history.php" in href:
                # href 可能含中文，需要用 requests 直接組 URL
                if href.startswith("http"):
                    next_url = href
                else:
                    next_url = _BASE_DOMAIN + "/doctor/All/" + href
                break

        wait(delay)
        current_url = next_url

    logger.info("共收集到 %d 筆詳細頁面 URL", len(urls))
    return urls


# ---------------------------------------------------------------------------
# Detail_Fetcher
# ---------------------------------------------------------------------------

def fetch_detail(url: str) -> str | None:
    """
    抓取單一詳細頁面 HTML（Big5 解碼）。
    - 失敗時回傳 None 並記錄錯誤（含 URL）
    """
    headers = {"User-Agent": _USER_AGENT}
    try:
        response = requests.get(url, headers=headers, timeout=30, verify=False)
        response.raise_for_status()
        return response.content.decode("big5", errors="replace")
    except requests.RequestException as exc:
        logger.error("詳細頁請求失敗：%s，原因：%s", url, exc)
        return None


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def parse_detail(html: str, url: str) -> "QARecord | None":
    """
    從詳細頁面 HTML 解析出 QARecord。
    """
    # 從 URL 取出 q_no
    from urllib.parse import urlparse, parse_qs
    q_no = parse_qs(urlparse(url).query).get("q_no", [""])[0]

    soup = BeautifulSoup(html, "html.parser")
    panels = soup.find_all("div", class_="qapanel")

    question_content: str | None = None
    reply_content: str | None = None
    doctor_name: str = ""
    question_date: str = ""

    for panel in panels:
        sender_div = panel.find("div", class_="sender")
        msg_div = panel.find("div", class_="msg")
        if not sender_div or not msg_div:
            continue

        sender_text = sender_div.get_text(strip=True)

        if "提問：" in sender_text:
            question_content = msg_div.get_text(strip=True)
            # 解析提問日期，格式：{暱稱}／{性別}／({年齡層}), {日期} 提問：
            comma_idx = sender_text.rfind(",")
            ask_idx = sender_text.find("提問：", comma_idx)
            if comma_idx != -1 and ask_idx != -1:
                question_date = sender_text[comma_idx + 1:ask_idx].strip()
        elif "回覆：" in sender_text:
            reply_content = msg_div.get_text(strip=True)
            # 從 sender 格式 {醫院}／{科別}／{姓名}, {日期} 回覆：中取出姓名
            # 取最後一個「／」到「,」之間的文字
            last_slash_idx = sender_text.rfind("／")
            comma_idx = sender_text.find(",", last_slash_idx)
            if last_slash_idx != -1 and comma_idx != -1:
                doctor_name = sender_text[last_slash_idx + 1:comma_idx].strip()

    if question_content is None:
        logger.warning("詳細頁缺少提問區塊，跳過：%s", url)
        return None
    if reply_content is None:
        logger.warning("詳細頁缺少回覆區塊，跳過：%s", url)
        return None

    return QARecord(
        q_no=q_no,
        question_date=question_date,
        question_content=question_content,
        reply_content=reply_content,
        doctor_name=doctor_name,
    )


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------

def write_record(record: QARecord, output_path: str) -> None:
    """
    以 append 模式將 QARecord 寫入 JSON Lines 檔案（UTF-8）。
    - 寫入前確認 question_content 與 reply_content 不為空
    - 空值時記錄 WARNING 並直接 return
    - 寫入失敗時記錄 ERROR 並拋出例外
    """
    if not record.question_content or not record.reply_content:
        logger.warning(
            "QARecord 的 question_content 或 reply_content 為空，拒絕寫入"
        )
        return

    try:
        with open(output_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")
    except OSError as exc:
        logger.error("寫入 JSON Lines 檔案失敗：%s，原因：%s", output_path, exc)
        raise


def read_records(output_path: str) -> list[QARecord]:
    """
    從 JSON Lines 檔案讀取所有 QARecord（UTF-8）。
    每行解析為 QARecord dataclass。
    """
    records: list[QARecord] = []
    with open(output_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                data = json.loads(line)
                records.append(QARecord(**data))
    return records


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

LIST_URL = (
    "https://sp1.hso.mohw.gov.tw/doctor/All/history.php"
    "?UrlClass=%A8%C5%A9%D0%A5%D2%AA%AC%B8%A2%AC%EC"
)

_MAX_CONSECUTIVE_FAILURES = 5

# ---------------------------------------------------------------------------
# CSV 匯出（含甲狀腺過濾與去重）
# ---------------------------------------------------------------------------

CATEGORY = "TaiwanEhospital"
PREFIX_LEN = 50

THYROID_TOPIC_KEYWORDS = [
    "甲狀腺癌", "甲狀腺結節", "甲狀腺腫", "甲狀腺炎",
    "甲狀腺功能", "甲亢", "甲低", "甲狀腺亢進", "甲狀腺低下",
    "甲狀腺手術", "甲狀腺切除", "甲狀腺超音波", "甲狀腺穿刺",
    "碘131", "放射碘", "TSH", "甲促素",
]


def _is_thyroid(question: str) -> bool:
    return any(kw in question for kw in THYROID_TOPIC_KEYWORDS)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", "", text)[:PREFIX_LEN]


def export_csv(jsonl_path: str, csv_path: str) -> None:
    """
    讀取 JSONL，過濾甲狀腺主題、去除重複（前50字相同），輸出乾淨 CSV。
    """
    records = []
    with open(jsonl_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    pass

    seen: set[str] = set()
    kept = []
    excluded_thyroid = 0
    excluded_dup = 0

    for r in records:
        q = r.get("question_content", "")
        if _is_thyroid(q):
            excluded_thyroid += 1
            continue
        key = _normalize(q)
        if key in seen:
            excluded_dup += 1
            continue
        seen.add(key)
        kept.append(r)

    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["No", "Category", "Question", "Answer_by_doctor", "Difficulty_by_doctor"])
        for i, r in enumerate(kept, start=1):
            writer.writerow([
                i,
                CATEGORY,
                r.get("question_content", ""),
                r.get("reply_content", ""),
                "",
            ])

    logger.info(
        "CSV 匯出完成：排除甲狀腺 %d 筆，排除重複 %d 筆，保留 %d 筆 → %s",
        excluded_thyroid, excluded_dup, len(kept), csv_path,
    )


def load_existing_q_nos(output_path: str) -> set[str]:
    """讀取已存在的 output 檔案，回傳所有已抓取的 q_no 集合。"""
    if not os.path.exists(output_path):
        return set()
    q_nos = set()
    with open(output_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    data = json.loads(line)
                    if data.get("q_no"):
                        q_nos.add(data["q_no"])
                except json.JSONDecodeError:
                    pass
    return q_nos


def main(output: str = "output.jsonl", delay: float = 1.0, since: str | None = None) -> None:
    """
    主程式：遍歷所有詳細頁面 URL，解析並儲存問答記錄。
    - since: 只抓此日期之後的問答（格式 YYYY/MM/DD），遇到更早的資料即停止
    - 連續 5 次失敗時停止執行
    """
    since_dt: datetime | None = None
    if since:
        since_dt = datetime.strptime(since, "%Y/%m/%d")
        logger.info("只抓取 %s 之後的問答", since)
    urls = fetch_all_urls(LIST_URL, delay=delay)

    # 載入已存在的 q_no，避免重複抓取
    existing_q_nos = load_existing_q_nos(output)
    if existing_q_nos:
        logger.info("已存在 %d 筆資料，將跳過重複的 q_no", len(existing_q_nos))

    success_count = 0
    fail_count = 0
    skip_count = 0
    consecutive_failures = 0

    for i, url in enumerate(urls):
        # 從 URL 取出 q_no 做去重檢查
        q_no = parse_qs(urlparse(url).query).get("q_no", [""])[0]
        if q_no and q_no in existing_q_nos:
            skip_count += 1
            continue
        html = fetch_detail(url)
        if html is None:
            fail_count += 1
            consecutive_failures += 1
            logger.warning("詳細頁抓取失敗（%d/%d）：%s", i + 1, len(urls), url)
        else:
            record = parse_detail(html, url)
            if record is None:
                fail_count += 1
                consecutive_failures += 1
                logger.warning("詳細頁解析失敗（%d/%d）：%s", i + 1, len(urls), url)
            else:
                # 時間點過濾：列表頁按日期降序，遇到比 since 更早的就停止
                if since_dt and record.question_date:
                    try:
                        record_dt = datetime.strptime(record.question_date, "%Y/%m/%d")
                        if record_dt < since_dt:
                            logger.info("遇到 %s 之前的資料（%s），停止抓取", since, record.question_date)
                            break
                    except ValueError:
                        pass  # 日期格式無法解析時繼續
                try:
                    write_record(record, output)
                    success_count += 1
                    consecutive_failures = 0
                    logger.info(
                        "成功儲存第 %d 筆（%d/%d）：%s",
                        success_count,
                        i + 1,
                        len(urls),
                        url,
                    )
                except OSError:
                    fail_count += 1
                    consecutive_failures += 1

        if consecutive_failures >= _MAX_CONSECUTIVE_FAILURES:
            logger.error(
                "連續 %d 次失敗，停止執行。目前成功：%d 筆，跳過：%d 筆，失敗：%d 筆",
                _MAX_CONSECUTIVE_FAILURES,
                success_count,
                skip_count,
                fail_count,
            )
            return

        # 在每次詳細頁請求之間等待（最後一筆不需等待）
        if i < len(urls) - 1:
            wait(delay)

    logger.info("執行完畢。成功：%d 筆，跳過（已存在）：%d 筆，失敗：%d 筆", success_count, skip_count, fail_count)

    # 自動匯出乾淨 CSV
    csv_path = os.path.splitext(output)[0] + "_clean.csv"
    export_csv(output, csv_path)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="MOHW QA Scraper")
    parser.add_argument(
        "--output",
        default="output.jsonl",
        help="輸出檔案路徑（預設：output.jsonl）",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
        help="每次請求之間的延遲秒數（預設：1.0）",
    )
    parser.add_argument(
        "--since",
        default=None,
        help="只抓取此日期之後的問答，格式 YYYY/MM/DD（例如 2026/03/30）",
    )
    args = parser.parse_args()
    main(output=args.output, delay=args.delay, since=args.since)
