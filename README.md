# 台灣 e 院 - 乳房甲狀腺科問答爬蟲與資料處理專案

這是一個自動化抓取「台灣衛生福利部醫療諮詢網站 (台灣 e 院) - 乳房甲狀腺科」民眾提問與醫師回覆的爬蟲，並將資料進行初步清理（過濾掉甲狀腺相關疾病，僅保留乳房相關疾病）後，輸出成結構化 CSV 格式的專案。

## 專案結構與核心檔案

*   **`scraper.py`**: 資料爬取主程式。
    *   **作用**：負責連線至台灣 e 院網站，遍歷所有歷史問答的列表頁與詳細頁，解析 HTML 結構擷取提問、回覆、時間等資訊。
    *   **輸出**：會將爬下來的所有原始資料儲存為 JSON Lines 格式的 `output.jsonl`（包含 `q_no`, `question_date`, `question_content`, `reply_content`, `doctor_name`）。
    *   **特性**：
        1.  具備「斷點續傳」功能：會自動讀取已經存在的 `output.jsonl`，確保不會重複抓取相同的問答編號 (`q_no`)。
        2.  具備時間過濾功能：可透過 `--since` 參數指定只抓取某個日期之後的新資料。
*   **`convert_to_csv.py`**: 資料清理與格式轉換程式。
    *   **作用**：讀取爬蟲產出的 `output.jsonl`，透過關鍵字過濾掉與「甲狀腺」主體相關的問題，並轉換為 CSV 格式。
    *   **輸出**：產出 `output.csv`。
    *   **CSV 欄位定義**：
        *   `No`: 流水號
        *   `Category`: 預設填寫 "TaiwanEhospital"
        *   `Question`: 民眾提問內容
        *   `Answer_by_doctor`: 醫師回覆內容
        *   `Difficulty_by_doctor`: （預留欄位，目前空白）
*   **`.gitignore`**: Git 忽略清單，用來排除系統自動生成的檔案（如 `__pycache__`）、編輯器設定檔，以及資料檔（`*.csv`, `*.jsonl`）避免將超大資料庫檔上傳到 Git。

---

## 快速上手使用教學

### 步驟一：抓取最新問答資料
請在終端機 (Terminal /命令提示字元) 執行：
```bash
python scraper.py
```
> **進階用法**
> *   如果你只想跑一次更新（例如幾個月後回來，只想抓 2026/04/01 之後的新資料），可以這樣用：
>     ```bash
>     python scraper.py --since 2026/04/01
>     ```
> *   程式預設每一頁抓取間隔為 `1.0` 秒，也可以加上 `--delay 2.0` 將間隔延長，避免對伺服器造成負擔。

此步驟完成後，你的資料夾中會產生或更新 `output.jsonl`，所有歷史資料都會累積在裡面。

### 步驟二：執行過濾與 CSV 轉換
當有了 `output.jsonl` 後，需要經過腳本過濾甲狀腺資料，請執行：
```bash
python convert_to_csv.py
```
腳本運行結束後會顯示：
> `完成：排除甲狀腺相關 XXX 筆，保留 YYY 筆，輸出至 output.csv`

此步驟完成後，資料夾中會產出 `output.csv`。這個檔案可以使用 Excel 或 Google 試算表直接開啟，方便後續人工標註難度 (`Difficulty_by_doctor`) 或是其他分析用途。

---

## 💡 半年後回歸開發小提醒
1. **只要更新資料**：直接輸入 `python scraper.py`，它很聰明會自動略過舊有的 ID 繼續抓新資料，抓完後再跑一次 `python convert_to_csv.py` 就好。
2. **需要排錯**：如果爬蟲忽然都抓不到或是頻繁跳錯退出，很可能是「台灣 e 院網站」改版了 URL 或是 HTML (`div class` 等等) 標籤。請打開 `scraper.py` 中的 `fetch_all_urls()` 或 `parse_detail()` 重新對照目前的網站 HTML 結構。
3. **沒有環境？** 確保環境內至少擁有 `requests`、`beautifulsoup4` (`bs4`) 庫。若無，可用 `pip install requests beautifulsoup4` 安裝。
