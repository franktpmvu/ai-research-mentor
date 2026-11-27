# -*- coding: utf-8 -*-
"""kbingest.py — 「核實通過即入庫」：把推播過、已核實的文獻全文放進 paper-kb（2026-11-20 新增）

規則：
  - 入庫前一定已經過 refcheck（push_log 正式驗收 exit 0 才會呼叫 stage；kb_add 自己先核實）。
  - 抓得到全文（arXiv → export.arxiv.org/pdf；或 PDF 直連）才入庫；抓不到的只留在 ref_ledger（書目／人工登記）。
  - 來源標記（main/xdomain/finance/wild/review/manual）存在本專案 kb_tags.json，只用來「顯示」，搜尋一律不依標記過濾。
  - 不讀論文內容、不寫摘要（不耗模型 token）；全文解析由 paper-kb 的 update.py 做，向量留給 Windows maintain.bat。

指令（經 mentor.py 呼叫）：
  kb_ingest [--minutes 1.5]                 解析＋索引已下載的全文（可重跑，做到沒有剩餘為止）
  kb_add --pdf <檔案> --title "正式標題" [--url <網址>]   人工入口：核實後把 PDF 放進 paper-kb
  kb_status                                 看入庫狀態（已入庫／待解析／只有書目／下載失敗）
"""
import os, re, sys, json, shutil, subprocess, time, sqlite3, urllib.request
from datetime import date, datetime

BASE = os.path.dirname(os.path.abspath(__file__))
TAGS_FILE = os.path.join(BASE, "kb_tags.json")
ROLE_LABEL = {"main": "main", "xdomain": "xdomain", "finance": "finance", "wild": "wild",
              "review": "review", "manual": "manual"}


# ---------------- 位置 ----------------
def kb_root():
    for c in [os.environ.get("PAPER_KB_ROOT", ""),
              os.path.join(os.path.dirname(BASE), "paper-kb"),
              os.path.join(os.path.dirname(BASE), "paper-rag-mcp")]:
        if c and os.path.isdir(os.path.join(c, "src", "paper_kb")):
            return c
    return None

def _db_path(root):
    return os.path.join(root, "data", "derived", "index", "papers.db")

def _inbox(root):
    p = os.path.join(root, "input_raw", "inbox"); os.makedirs(p, exist_ok=True); return p


# ---------------- 標記檔 ----------------
def load_tags():
    try:
        return json.load(open(TAGS_FILE, encoding="utf-8"))
    except Exception:
        return {}

def save_tags(t):
    tmp = TAGS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(t, f, ensure_ascii=False, indent=1)
    os.replace(tmp, TAGS_FILE)


# ---------------- 小工具 ----------------
def _ids(url):
    try:
        import refcheck
        a, d, u = refcheck.ids_from(url or "")
        return a or "", d or "", u or url or ""
    except Exception:
        m = re.search(r"(\d{4}\.\d{4,5})", url or "")
        return (m.group(1) if m and "arxiv" in (url or "") else ""), "", url or ""

def _key(arxiv, url):
    return f"arxiv:{arxiv}" if arxiv else f"url:{url}"

def _pdf_source(arxiv, url):
    if arxiv:
        return f"https://export.arxiv.org/pdf/{arxiv}"
    if url and url.lower().split("?")[0].split("#")[0].endswith(".pdf"):
        return url
    return None

def _slug(s):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)[:60].strip("_") or "doc"

def _in_kb(root, arxiv="", doi=""):
    dbp = _db_path(root)
    if not os.path.exists(dbp):
        return None
    c = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True)
    try:
        r = None
        if arxiv:
            r = c.execute("SELECT doc_id FROM docs WHERE arxiv = ?", (arxiv,)).fetchone()
        if not r and doi:
            r = c.execute("SELECT doc_id FROM docs WHERE lower(doi) = lower(?)", (doi,)).fetchone()
        return r[0] if r else None
    finally:
        c.close()

def _download(src, dst):
    req = urllib.request.Request(src, headers={"User-Agent": "atomic-habit-mentor/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    if not data.startswith(b"%PDF"):
        raise ValueError("下載到的不是 PDF")
    with open(dst, "wb") as f:
        f.write(data)
    return len(data)

def _staged_already(root, fname):
    if os.path.exists(os.path.join(_inbox(root), fname)):
        return True
    stem = fname[:-4]
    bd = os.path.join(root, "input_raw", "batches")
    return os.path.isdir(bd) and any(x.endswith("_" + stem) for x in os.listdir(bd))

def _queue_for_windows(root, url):
    qf = os.path.join(root, "input_raw", "url_queue.txt")
    have = open(qf, encoding="utf-8").read().split() if os.path.exists(qf) else []
    if url not in have:
        with open(qf, "a", encoding="utf-8") as f:
            f.write(url + "\n")


# ---------------- 1. 推播後：下載全文到 inbox（push_log 正式驗收通過後呼叫） ----------------
def stage(papers, day=None, role_key="role"):
    """papers: [{pid, role, title, url}]（都已通過 refcheck）。只下載、不解析；回傳統計。"""
    root = kb_root()
    if not root:
        print("  📚 入庫：找不到 paper-kb，略過（不影響推播）。"); return {}
    day = day or str(date.today())
    tags = load_tags()
    st = {"indexed": 0, "staged": 0, "nofulltext": 0, "failed": 0}
    for p in papers:
        url = (p.get("url") or "").strip()
        if not url:
            continue
        arxiv, doi, url2 = _ids(url)
        k = _key(arxiv, url)
        t = tags.setdefault(k, {"arxiv": arxiv, "doi": doi, "url": url, "title": p.get("title", ""),
                                "tracks": [], "pids": [], "first": day})
        role = ROLE_LABEL.get(p.get(role_key, ""), p.get(role_key, ""))
        if role and role not in t["tracks"]:
            t["tracks"].append(role)
        if p.get("pid") and p["pid"] not in t["pids"]:
            t["pids"].append(p["pid"])
        if not t.get("title") and p.get("title"):
            t["title"] = p["title"]
        doc = _in_kb(root, arxiv, doi)
        if doc:
            t.update(status="indexed", doc_id=doc); st["indexed"] += 1; continue
        src = _pdf_source(arxiv, url)
        if not src:
            t["status"] = "nofulltext"; st["nofulltext"] += 1; continue
        fname = (arxiv if arxiv else _slug(url.rstrip("/").split("/")[-1].rsplit(".", 1)[0])) + ".pdf"
        if _staged_already(root, fname):
            t["status"] = t.get("status") if t.get("status") == "indexed" else "staged"; st["staged"] += 1; continue
        try:
            _download(src, os.path.join(_inbox(root), fname))
            t.update(status="staged", file=fname); st["staged"] += 1
        except Exception as e:
            _queue_for_windows(root, url)
            t.update(status="failed", error=str(e)[:120]); st["failed"] += 1
    save_tags(tags)
    print(f"  📚 入庫準備：已在庫 {st['indexed']}、已下載待解析 {st['staged']}、"
          f"只有書目（不入庫）{st['nofulltext']}、下載失敗 {st['failed']}"
          + ("（已排給 Windows maintain.bat 重試）" if st["failed"] else ""))
    if st["staged"]:
        print("  → 接著跑：python3 mentor.py kb_ingest（重跑到「待解析 0」）")
    return st


# ---------------- 2. 解析＋索引（呼叫 paper-kb 的 update.py） ----------------
def _python_for(root):
    if os.environ.get("KB_PYTHON"):
        return os.environ["KB_PYTHON"]
    if os.name == "nt":
        p = os.path.join(root, ".venv", "Scripts", "python.exe")
        return p if os.path.exists(p) else sys.executable
    venv = os.path.join(os.path.expanduser("~"), "kbvenv")
    py = os.path.join(venv, "bin", "python")
    if os.path.exists(py):
        return py
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("找不到 uv，無法建 Python 3.11 環境（設定 KB_PYTHON 指向可解析的 python）")
    print("  （第一次在這台 VM 解析：用 uv 建 Python 3.11 環境，約 15 秒）")
    subprocess.run([uv, "venv", "-q", "-p", "3.11", venv], check=True)
    subprocess.run([uv, "pip", "install", "-q", "-p", py, "-r", os.path.join(root, "requirements.txt")], check=True)
    return py

def _lock(root):
    lk = os.path.join(root, "data", "derived", ".maintain.lock")
    if os.path.exists(lk) and os.path.getsize(lk) > 0 and time.time() - os.path.getmtime(lk) < 6 * 3600:
        return None
    with open(lk, "w") as f:
        f.write(f"mentor-kb_ingest {os.getpid()} {datetime.now().isoformat(timespec='seconds')}")
    return lk

def _unlock(lk):
    try:
        os.remove(lk)
    except OSError:
        try:
            open(lk, "w").close(); os.utime(lk, (0, 0))
        except OSError:
            pass

def _drain_queue(root):
    """url_queue.txt 裡的 arXiv 網址改從 export.arxiv.org 下載（VM 連不到 arxiv.org 本站）。"""
    qf = os.path.join(root, "input_raw", "url_queue.txt")
    if not os.path.exists(qf):
        return 0
    lines = [l.strip() for l in open(qf, encoding="utf-8") if l.strip()]
    keep, n = [], 0
    for line in lines:
        if line.startswith("#"):
            keep.append(line); continue
        arxiv, doi, _ = _ids(line.split()[0])
        if not arxiv or _in_kb(root, arxiv):
            if arxiv:
                n += 0  # 已在庫：直接從佇列拿掉
            else:
                keep.append(line)
            continue
        fname = arxiv + ".pdf"
        if _staged_already(root, fname):
            continue
        try:
            _download(_pdf_source(arxiv, ""), os.path.join(_inbox(root), fname)); n += 1
        except Exception:
            keep.append(line)
    with open(qf, "w", encoding="utf-8") as f:
        f.write("".join(l + "\n" for l in keep))
    return n

def refresh_status(root):
    tags = load_tags()
    changed = False
    for k, t in tags.items():
        if t.get("status") in ("staged", "failed", None):
            doc = _in_kb(root, t.get("arxiv", ""), t.get("doi", ""))
            if doc:
                t.update(status="indexed", doc_id=doc); t.pop("error", None); changed = True
    if changed:
        save_tags(tags)
    return tags

def ingest(minutes=1.5):
    root = kb_root()
    if not root:
        print("  （找不到 paper-kb，略過。）"); return
    pulled = _drain_queue(root)
    if pulled:
        print(f"  ⓪ 佇列裡的 arXiv 論文改從 export.arxiv.org 下載：{pulled} 篇")
    lk = _lock(root)
    if not lk:
        print("  ⏸ paper-kb 正在由別的維護（例如 Windows maintain.bat）執行，這次先跳過；稍後再跑 kb_ingest。"); return
    try:
        py = _python_for(root)
        budget = max(20, int(minutes * 60) + 25)
        r = subprocess.run([py, "update.py", "--no-vector", "--workers", "2", "--minutes", str(minutes)],
                           cwd=root, capture_output=True, text=True, timeout=budget + 30)
        out = (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        out = "（update.py 超時，下一次 kb_ingest 會接著做）"
    except Exception as e:
        out = f"（執行 update.py 失敗：{e}）"
    finally:
        _unlock(lk)
    keep = [l for l in out.splitlines() if re.match(r"\s*(①|⑤|⑥ |⑦|.*解析完成|.*失敗|.*Error|.*錯誤|（)", l)]
    for l in keep[-12:]:
        print("  " + l.strip())
    tags = refresh_status(root)
    pend = [t for t in tags.values() if t.get("status") == "staged"]
    m = re.search(r"待解析 (\d+) 份", out)
    left = int(m.group(1)) if m else len(pend)
    print(f"  📚 入庫結果：標記清單裡已入庫 {sum(1 for t in tags.values() if t.get('status') == 'indexed')} 篇、"
          f"待解析 {len(pend)} 篇")
    if pend:
        print("  → 還有待解析：再跑一次 python3 mentor.py kb_ingest（解析有時間上限，分段做）")
    print("  （向量由 Windows 的 maintain.bat 補算；沒算前 semantic_search 找不到新論文，全文搜尋 kb_search 已可用）")


# ---------------- 3. 人工入口 ----------------
def kb_add(flags):
    pdf, title, url = flags.get("pdf"), flags.get("title"), flags.get("url") or ""
    if not pdf or pdf is True or not title or title is True:
        print('用法: kb_add --pdf <檔案> --title "正式標題" [--url <論文網址或 DOI 頁>]'); return
    if not os.path.isfile(pdf) or not open(pdf, "rb").read(4) == b"%PDF":
        print(f"  ✗ 不是可讀的 PDF：{pdf}"); sys.exit(2)
    root = kb_root()
    if not root:
        print("  （找不到 paper-kb，略過。）"); return
    import refcheck
    r = refcheck.verify(title=title, url=url if url is not True else "")
    if r.get("status") != "verified":
        print(f"  ✗ 未核實，不入庫：{r.get('problem') or r.get('status')}")
        print("    非 arXiv 文獻請先上網打開頁面，用 python3 refcheck.py manual ... 登記證據後再 kb_add。")
        sys.exit(5)
    arxiv = r.get("arxiv") or ""
    doi = r.get("doi") or ""
    doc = _in_kb(root, arxiv, doi)
    fname = (arxiv or _slug(r.get("true_title") or title)) + ".pdf"
    tags = load_tags()
    k = _key(arxiv, url or ("title:" + (r.get("true_title") or title)))
    t = tags.setdefault(k, {"arxiv": arxiv, "doi": doi, "url": url, "title": r.get("true_title") or title,
                            "tracks": [], "pids": [], "first": str(date.today())})
    if "manual" not in t["tracks"]:
        t["tracks"].append("manual")
    if doc:
        t.update(status="indexed", doc_id=doc); save_tags(tags)
        print(f"  已在 paper-kb（doc_id={doc}），只補上 manual 標記。"); return
    shutil.copyfile(pdf, os.path.join(_inbox(root), fname))
    t.update(status="staged", file=fname); save_tags(tags)
    print(f"  ✅ 已核實（{r.get('source')}）並放進 paper-kb inbox：{fname}")
    print("  → 接著跑：python3 mentor.py kb_ingest")


# ---------------- 4. 顯示用 ----------------
def labels():
    """doc_id → (來源標記字串, 核實過的標題)。只供顯示，不做過濾。"""
    out = {}
    for t in load_tags().values():
        if t.get("doc_id"):
            out[t["doc_id"]] = ("/".join(t.get("tracks", [])) or "manual", t.get("title", ""))
    return out

def status(flags=None):
    root = kb_root()
    tags = refresh_status(root) if root else load_tags()
    by = {}
    for t in tags.values():
        by.setdefault(t.get("status", "?"), []).append(t)
    name = {"indexed": "已入庫", "staged": "已下載待解析", "nofulltext": "只有書目（不入庫）",
            "failed": "下載失敗（已排給 Windows）"}
    print(f"📚 kb 入庫狀態（kb_tags.json，共 {len(tags)} 筆）")
    for s in ("indexed", "staged", "failed", "nofulltext"):
        items = by.get(s, [])
        print(f"  {name[s]}：{len(items)}")
        if s != "indexed":
            for t in items[:15]:
                print(f"     - [{'/'.join(t.get('tracks', []))}] {t.get('title', '')[:56]}  {t.get('arxiv') or t.get('url', '')[:60]}"
                      + (f"  （{t['error']}）" if t.get("error") else ""))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "ingest":
        ingest(float(a[a.index("--minutes") + 1]) if "--minutes" in a else 1.5)
    elif a and a[0] == "status":
        status()
    else:
        print(__doc__)
# EOF kbingest.py
