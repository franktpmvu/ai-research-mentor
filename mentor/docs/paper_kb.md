# 論文知識庫 paper-kb

> 目錄：../CLAUDE.md

paper-kb 是論文全文庫（PDF 解析成帶頁碼、章節、段落編號的索引）。內容只有兩種來源：**核實通過的推播文獻**與**使用者自己加入的論文**（Zotero、`kb_add`）。**沒裝 paper-kb 不影響導師系統**：下面指令會印一行提示然後略過。

原則：**先核實、再入庫；抓得到全文才入庫**。入庫只做下載與解析，不讀內容、不寫摘要（不耗模型 token）。

## 什麼時候用
1. 每日推播：正式 `push_log` 通過後自動下載全文 → 接著跑 `kb_ingest`（`daily_push.md` 第 10 步）。
2. 深讀、辯證、順帶驗收時，要講一篇論文「怎麼算、為什麼成立」之前 → 先核對原文。
3. 使用者手上有 PDF（付費期刊、自己下載的）要收進來 → `kb_add`。

## 怎麼做
**入庫（每日推播後）**
1. 正式 `push_log` exit 0 → 程式自動對每篇：已在庫就只補標記；arXiv 從 `export.arxiv.org` 下載、PDF 直連直接下載 → 放進 paper-kb 的 `input_raw/inbox/`；沒有全文（期刊頁、書、新聞）→ 只留在 `ref_ledger.json`，標記「只有書目」。
2. `python3 mentor.py kb_ingest`：解析＋全文索引。每次有時間上限，輸出「待解析 N 篇」不為 0 就再跑，直到 0。
   - paper-kb 正在被 Windows `maintain.bat` 使用時會跳過，稍後再跑。
   - 第一次在新 VM 執行會用 `uv` 建 Python 3.11 環境（約 15 秒）。
   - 向量（`semantic_search`）由 Windows 的 `maintain.bat` 補算；補算前 `kb_search` 已可查到新論文。
3. 下載失敗的網址自動排進 `url_queue.txt`，留給 Windows `maintain.bat` 重試。
4. `python3 mentor.py kb_status`：看已入庫／待解析／只有書目／下載失敗。

**人工入口**
- 有 PDF：`python3 mentor.py kb_add --pdf <檔案> --title "正式標題" [--url <論文網址>]` → 先用 refcheck 核實，未過不收；過了才放進 inbox，再跑 `kb_ingest`。
- 只有網頁（書、新聞、部落格）：用 `refcheck.py manual` 登記（`refcheck.md`），只進登記簿，不進 kb。
- 使用者也可以直接把 PDF 丟進 paper-kb 的 `input_raw/inbox/` 或加進 Zotero，由 `maintain.bat` 收。

**核對原文**
1. `python3 mentor.py kb_search "<論文裡會出現的英文關鍵字>" [--k 5]` → 找段落與頁碼。關鍵字要用英文、用論文原字。
2. `python3 mentor.py kb_read <doc_id 或 arXiv 編號> --pages 3,4`（或 `--section Method`；不帶範圍只印章節大綱）。
3. 回覆引用時附頁碼（例：「原文 p.4 寫…」）。
4. 找不到就照常講，不要卡住。

## 來源標記（只顯示、不過濾）
- `kb_search` 每筆結果前面標來源：`main`／`xdomain`／`finance`／`wild`／`review`／`manual`（從哪裡入庫），其餘依 paper-kb 本身標 `zotero`／`refs`。
- 標記是「從哪條軌進來」，**不是領域**；搜尋一律不依標記排除結果。要核對某篇時直接用 `kb_read <id>`，不受庫大小影響。

## 怎麼找到 paper-kb
依序：環境變數 `PAPER_KB_ROOT` → 本專案旁的 `paper-kb/` → 旁邊的 `paper-rag-mcp/`。在 Cowork／排程 VM 裡，paper-kb 資料夾必須連進同一個 session（掛在 `$HOME/mnt/paper-rag-mcp`），否則入庫步驟只印提示並略過。

## 驗收標準
- 正式 `push_log` 後印出「📚 入庫準備」一行；`kb_ingest` 最後「待解析 0 篇」。
- 講機制時若論文在庫裡，回覆中有附頁碼的原文依據。

## 存放位置
- 索引：paper-kb 的 `data/derived/index/papers.db`（`kb_ingest` 透過 paper-kb 的 `update.py` 寫入；其餘指令唯讀）。
- 下載暫存：paper-kb 的 `input_raw/inbox/` → 收件後移到 `input_raw/batches/YYMMDD_<編號>/`。
- 來源標記與入庫狀態：本專案 `kb_tags.json`（個人狀態，不上傳公開 repo）。
- 程式：`kbingest.py`（經 `mentor.py kb_ingest／kb_add／kb_status` 呼叫；push_log 正式驗收後呼叫 `stage`）。
