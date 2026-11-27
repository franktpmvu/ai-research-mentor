# R06 MCP 工具


## 何時用
- 要用、測試、修改或新增 MCP 工具；要接上 Claude Desktop 或其他 client。

## 目前的工具（`src/paper_kb/server.py`，官方 Python SDK `mcp>=2.3,<3`，`MCPServer`，stdio）
| 工具 | 用途 |
|---|---|
| `search(query, k=10, include_references=False, source=None, doc_ids=None)` | 全文 BM25 搜尋，依文件分組，附 para_id、頁碼、章節 |
| `semantic_search(query, k=10, mode='hybrid', model=None, source=None, doc_ids=None)` | 語意搜尋（需要 Ollama）；預設 hybrid（全文＋向量 4b 用 RRF 合併），`mode='vector'` 只用向量；中文問句也可以 |
| `get_document(doc_id, pages, section, outline_only, include_references, max_chars=60000)` | 讀原文（整篇／指定頁／章節／只看大綱）；doc_id 也接受 arXiv、DOI、筆記編號 |
| `get_paragraphs(para_ids, window=0)` | 依 para_id 讀段落，可帶前後文（核實引用用） |
| `get_citations(doc_id, query)` | 使用者的論文引用了誰、被誰引用、引用原句、note |
| `list_documents(title, source, mine, limit, offset)` | 列出文件 |

建議的使用流程（已寫進 server 的 instructions）：search 找候選 → get_document／get_paragraphs 讀原文 → 回答時附 para_id 與頁碼。

## 怎麼做
### 使用、測試
- 命令列：`python kb.py tools`、`python kb.py search query="mouse grimace scale" k=5`
- 網頁介面：`npx @modelcontextprotocol/inspector python -m paper_kb.server`
- 接上 Claude Desktop：見下面「接上 Claude Desktop（完整步驟）」。

### 接上 Claude Desktop（完整步驟）
1. **寫入設定**：先**完全結束** Claude Desktop（系統匣右鍵 → 結束，否則 Desktop 存設定時可能蓋掉），再在專案根目錄跑 `maintain.bat --install-claude`。它會找出下表三個位置中存在的設定資料夾，每份先備份（`.bak_日期時間`），再把 `paper-kb` 寫進 `mcpServers`。
2. **確認寫到 Desktop 真正在讀的那份**。Windows 上可能有三份設定檔，用這行全部列出來：
   ```
   dir /s /b "%APPDATA%\claude_desktop_config.json" "%LOCALAPPDATA%\claude_desktop_config.json" 2>nul
   ```
   | 位置 | 誰在用 | install-claude 會寫嗎 |
   |---|---|---|
   | `%APPDATA%\Claude\` | 一般安裝版 | 會 |
   | `%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\Claude\` | Store 版（舊位置） | 會 |
   | `%LOCALAPPDATA%\Claude-Data\claude_*\` | Store 版（目前這台實際在用） | 會 |
   - 判斷哪份在用：同一個資料夾裡有 `logs\mcp.log`，而且內容有 `preferences` 等 Desktop 自己寫的設定。
   - 用 `findstr paper-kb "<設定檔路徑>"` 檢查，或跑 `maintain.bat --check`（健康檢查會逐份列出是否已設定 paper-kb）。找不到就手動補（第 3 步）。
3. **手動補進實際在用的設定檔**（只在 Desktop 又換了新位置、install-claude 沒寫到時才需要）：Desktop 保持結束狀態，跑：
   ```
   python -c "import json,shutil,os,time; A=os.environ['APPDATA']; L=os.environ['LOCALAPPDATA']; src=json.load(open(A+r'\Claude\claude_desktop_config.json',encoding='utf-8')); p=L+r'\Claude-Data\claude_pzs8sxrjxfjjc\claude_desktop_config.json'; shutil.copy(p,p+'.bak_'+str(int(time.time()))); d=json.load(open(p,encoding='utf-8')); d.setdefault('mcpServers',{})['paper-kb']=src['mcpServers']['paper-kb']; json.dump(d,open(p,'w',encoding='utf-8'),ensure_ascii=False,indent=2); print('OK', d['mcpServers'])"
   ```
   （`claude_pzs8sxrjxfjjc` 換成第 2 步列出的實際資料夾名。）
4. **重開 Claude Desktop**，並開著 Ollama（`semantic_search` 需要；`search` 不需要）。
5. **在新對話確認**：工具清單出現 `paper-kb` 的 6 個工具（雲端對話裡名稱是 `mcp__remote-devices__paper-kb__*`），隨便搜一個詞成功即可。

**哪些對話用得到**：paper-kb 由電腦上的 Claude Desktop 啟動，再轉接給「連到這台電腦」的對話（Desktop 開的對話、連結這台電腦的雲端對話）。電腦上的 Desktop 要開著、在線；沒連到這台電腦的對話（例如手機另開的）用不到。

**沒出現時怎麼查**：
- 看實際在用的那份設定檔裡有沒有 `mcpServers` → `paper-kb`（第 2 步）。沒有，就是寫錯檔。
- 看同資料夾的 `logs\mcp.log`、`logs\mcp-server-paper-kb.log` 最後幾十行（`powershell -c "Get-Content '<路徑>' -Tail 30"`）。log 全空＝Desktop 沒讀到設定。
- Desktop 的 Settings 視窗不一定有 Developer 分頁，不要依賴它；以設定檔和 log 為準。

### 修改或新增工具
1. 工具只回傳原文與定位，不做摘要或判斷（R01 原則 1、2）。
2. 每筆結果都要有 `doc_id`、`para_id`、`page`。
3. docstring 寫清楚每個參數，以及「片段只是線索，要讀原文確認」。
4. 參數用簡單型別（str、int、bool、list）；新 encoder 用新的工具，不改既有工具的行為（R05）。
5. 改完用 `kb.py` 和 Inspector 都測過，再同步更新 README 的工具表。

## 驗收標準
- `python kb.py tools` 列得出所有工具，每個都呼叫成功。
- 跑完 update.py 不用重啟 server，下一次查詢就是新資料（版本號檢查）。
- Claude Desktop 的工具清單看得到 paper-kb。

## 已知問題
- README 的工具表和「接上 Claude Desktop」段落還沒更新：實際是 6 個工具（含 `semantic_search`）。

## 存放位置
- server：`src/paper_kb/server.py`；命令列 client：`kb.py`
- Claude Desktop 設定：三個可能位置見上方表格；這台實際在用的是 `%LOCALAPPDATA%\Claude-Data\claude_pzs8sxrjxfjjc\claude_desktop_config.json`
