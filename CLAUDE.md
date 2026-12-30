# CLAUDE.md — ClipTwin

給進入這個專案的 AI agent 看，內容自足。

## 專案目標

找出重複或改過的圖片與影片，依下列階段進行（使用者 2026-12-26 決定，順序固定；第 1.5 階段於 2026-12-27 加入，見 R-006）：

1. 解析度不同的圖片（已實作）
   - 第 1.5 階段：裁切、缺損、旋轉、翻轉的圖片（標準見 R-007；第一階段驗收後才開始寫程式）
2. 重複的影片：不同解析度或重新轉檔
3. 角落加了廣告的影片
4. 插入廣告片段的影片

使用方式是圖形介面加命令列（使用者 2026-12-26 決定），再加 MCP（2026-12-27）。

## 技術棧

Python 3.12+、NumPy、Pillow、SQLite（標準庫）、Typer、FastAPI；前端是不需要建置的 HTML／CSS／JS。Windows、Linux 必須支援。第二階段起用外部的 ffmpeg 與 fpcalc，以子行程呼叫，不連結進程式。

動手前先讀 `docs/architecture.md`；改了架構要同一個 commit 更新它。

## 資料夾

```
src/cliptwin/        套件本體
  decode.py          解碼圖片
  hashing.py         畫面特徵（圖片與影片共用的 FRAME 格式）
  verify.py          像素複核
  scan.py            掃描、增量、錯誤處理
  match.py           第一階段比對與分組
  jobs.py            工作執行、進度、停止（CLI 與 UI 共用）
  report.py          查詢、判斷、匯出（CLI 與 UI 共用）
  cli.py             命令列
  mcp_server.py      給 AI 程式用的 MCP 伺服器
  ui/                圖形介面：server.py、window.py（桌面視窗）與 static/
  testset.py         產生測試資料與驗收
src/tests/           測試
src/scripts/         打包、圖示與公開資料集評分
deploy/windows/      PyInstaller 與 NSIS 設定
docs/                架構與測試結果
REQUIREMENTS.md      需求與決策的唯一正本
TODO.md              待辦與進度的唯一正本
ClipTwin_計畫.html   由 TODO.md 產生的唯讀網頁，不要手改
DEVLOG.md            工作紀錄
```

## 資訊寫在哪裡

每種資訊只有一個正本，其他地方只引用，不複製。

| 資訊 | 唯一正本 | 何時寫 |
|------|----------|--------|
| 需求、使用者的偏好與決策 | `REQUIREMENTS.md` | 使用者說出或同意的當次對話 |
| 待辦、已知問題、進度 | `TODO.md` | 發現或完成的當下 |
| 做過什麼、怎麼解決 | `DEVLOG.md` | 對話結束前 |
| 架構、測試結果、打包方式 | `docs/` | 需要長篇說明時；使用者的決策仍寫回 `REQUIREMENTS.md` |

- 開始工作前先讀 `REQUIREMENTS.md` 與 `TODO.md`。兩者與程式碼不一致時先問，不要自行選一邊
- 沒得到答案的需求寫進 `REQUIREMENTS.md` 的「待確認」
- 完成狀態只由 agent 更新：對照完成條件查證 → 在 `TODO.md` 打勾並寫 `確認：YYYY-MM-DD，依據` → 用 `project-plan` skill 重新產生計畫網頁。自己檢查不到的，請使用者提供證據
- 不要另開 `NOTES.md`、`plan.md` 之類的檔案

## 規則

- **對使用者的檔案只讀**：不得加入移動、改名、刪除或寫入來源資料夾的功能。要移除檔案時交給 FileAtlas 的 Plan 流程
- CLI 與 UI 的功能都寫在 `jobs.py`／`report.py`，兩邊只負責顯示；新功能要兩邊都能用，例外寫進 `docs/architecture.md`
- 改了雜湊、輸入尺寸或 `FRAME` 要把 `FEATURE_VERSION` 加一（會重讀全部檔案）；只改複核規則就加 `VERIFY_VERSION`
- 改門檻前後都要跑 `cliptwin testset eval`，結果寫進 `docs/evaluation.md`
- 用公開資料集測試的結果都記在 `docs/benchmark.md`（R-012）；下載前先問使用者
- 資料庫結構只能在 `db.MIGRATIONS` 後面追加，不改已發行的項目
- UI 只綁 127.0.0.1；檔案只能用資料庫編號取得，不接受路徑（`/api/browse` 只回子資料夾名稱）；寫入端點要有 `X-ClipTwin` 標頭；前端不用 `innerHTML`、`eval`，不載入外部資源
- 依階段推進，每完成一個階段停下來讓使用者驗收
- MCP 不得加入新增資料夾、回傳圖片、移動或刪除檔案的工具；標記判斷維持預設關閉
- 發行檔不得包含 GPL 套件（例如 pillow-heif 的 wheel 內含 x265）；打包方式見 `docs/packaging.md`
- 不搬 AGPL 專案（例如 Video Duplicate Finder）的程式碼進來
- 使用者的圖片、影片、測試資料與資料庫不進版控

## 版控

公開 repo（Apache-2.0，R-008），不要提交個資、本機路徑或機密；直接 commit 到 `main`。push 前在本機跑 `pytest`；不使用 GitHub Actions（免費額度已用完）。不要 force push。

有檔案修改、除錯或決策時，把紀錄寫進 `DEVLOG.md`：日期當標題，下面分「修改內容」「問題與解法」「待辦事項」條列。新紀錄加在檔尾。「待辦事項」只列這次新增的項目，一項一行，行尾標「→ TODO.md」。
