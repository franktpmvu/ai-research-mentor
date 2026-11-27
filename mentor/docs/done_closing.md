# done 收尾總順序

> 目錄：../CLAUDE.md

## 什麼時候用
- 使用者說 done、「今天就到這裡」「先這樣」等結束語。
- **先排除**：若你剛問了一題蘇格拉底題、對方只回「.」「嗯」「ok」這類空訊號 → 不是 done，先問「要繼續這題還是今天先收？」（`socratic.md` 第 9 條）。

## 先判斷今天屬於哪種
- **A. 真的有討論論文機制／嘗試回答 deep** → 走完整順序。
- **B. 只看了看、隨口一句** → 只做 `light_checkin`（＋需要時對話總結）。

## 完整順序（A）
| # | 步驟 | 條件 | 細則 |
|---|---|---|---|
| 1 | `recall` | 有順帶驗收到舊概念 | `recall.md` |
| 2 | `review` | 有作答／辯證 | `deep_eval.md` |
| 3 | `journal_add` | 有實質互動 | `journal.md` |
| 4 | 獨立評判（反討好） | 本次有實質評斷/辯證/評估 | `independent_judge.md` |
| 5 | `paper_xlsx` | 當次真的討論了某篇論文（每篇一次） | `paper_xlsx.md` |
| 6 | `sheet_sync` | `profile.md` 有 Google Sheet ID | `sheet_sync.md` |
| 7 | `light_checkin` | **一律** | `light_mode.md` |
| 8 | 對話總結 | 一律（未答蘇題不劇透；若有獨立評判裁決，總結據實反映、不得軟化） | `summary.md` |

- **為何獨立評判排在 `paper_xlsx` 之前**：裁決會修正 learner 的 depth／判定，而 `paper_xlsx` 的「判定」欄與 `sheet_sync` 鏡像都讀 learner 的**當下值**。若把評判放在寫入之後，xlsx／sheet 會先凍在未修正的值，之後得回寫一次、而且中間一段時間兩邊不一致。放在寫入前，判定只寫一次、就是修正後的值；`review`／`recall`（第 1–2 步）仍先於評判，確保評判看到的是當日已更新的 learner。
- 第 4 步（獨立評判）若指出的是**可一般化的流程／導師行為問題**（非單一個案），當日收尾就把它寫進對應細則＋changelog，本機與雲端 Project 同步——落實「每次對話都拿去修正流程」，而不是只在這次道歉。
  - 判準：能「只看結構化欄位就判對錯」的規則 → 做成程式硬 gate（如 `refcheck`／`kg_check`／`push_log` 組成檢查）；要「讀懂論證才能判」的規則 → 留給判斷，其硬化形式只能是「事後、結構上獨立的第二模型」（即本步驟），不可焊進導師自身生成，否則會刪掉評判所需的證物、逼出反射性苛評、並塌掉受審者≠審判者的獨立性。

## 驗收標準
- 當天 `push_log.json` 有 `user_engaged=True`。
- A 類日子：`learner.json` 有新 review、`journal/` 有新檔、`論文閱讀.xlsx` 有對應列（M 欄已寫），且該列「判定」欄＝獨立評判修正後的值（與 learner 一致）。
- Sheet 同步失敗時，對話裡有提醒「Sheet 未同步第 N 列」。
- 含實質評斷日：收尾有一段未被軟化的獨立評判裁決；純推播/light-only 日不觸發（不空燒 token）。

## 存放位置
- 見各步驟細則；總覽見 `file_map.md`。
- **M 欄對話脈絡只存在當下對話裡，必須在 done 當下寫，事後無法還原。**
