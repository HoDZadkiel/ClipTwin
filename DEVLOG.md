## 2026-12-27

### 修改內容（Changes）
- 依使用者要求加上 MCP（`cliptwin mcp`）；安裝程式把 `cliptwin` 加入 PATH；版本 0.2.0
- 背景掃描移到 `jobs.Background`，UI 與 MCP 共用；`judgments` 加 `source` 欄位

### 問題與解法（Problems & Solutions）
- Claude Code 在 Windows 關閉 MCP 時只等 300 毫秒 → 結束時直接把工作記成已停止，不等掃描執行緒
- NSIS 會截斷超過 1024 字的 PATH → 改由 `cliptwin.exe` 修改登錄檔

### 待辦事項（TODO）
- 在真的 Windows 接 Claude Code 試一次

## 2026-12-26

### 修改內容（Changes）
- 建立專案，完成第一階段：掃描、特徵、比對、分組、命令列、圖形介面、測試資料工具
- 依使用者決定，使用方式為 UI 加命令列，兩邊共用資料庫與判斷
- 依使用者決定包成 Windows App：桌面視窗（`ui/window.py`）、PyInstaller、NSIS 安裝程式，以及在 Linux 用 Wine 打包的腳本

### 問題與解法（Problems & Solutions）
- 只看像素差分不出「重新壓縮」與「連拍」→ 改量各區位移與局部差異
- 短邊 512 的版本有一部分被列為待確認 → 原因是 Pillow 的 BOX 縮圖遇到非整數倍率會偏移零點幾個像素，改用 BILINEAR 後消失
- 資料夾互相包含時，同一個檔案會被列成重複 → 加入時拒絕
- 免費的 GitHub Actions 分鐘已用完 → 在 Linux 用 Wine 執行官方 Windows 版 Python 與 PyInstaller，不需要 CI
- Wine 9 缺少 numpy 用到的複數函式 → 打包期間換上墊片，完成後換回原檔，並核對所有 DLL／PYD 和來源相同
- 無主控台的執行檔沒有 stdout，uvicorn 預設的紀錄設定會出錯 → `log_config=None`，訊息寫到 `app.log`
- 圖示全用 PNG 壓縮時部分程式讀不到 → 改存 BMP 格式

### 待辦事項（TODO）
- 用真實照片驗收、在 Windows 實際操作（見 todo.md）

## 2026-12-27

### 修改內容（Changes）
- 從 GitHub 取回專案，依 project-init 補上 `REQUIREMENTS.md`，並在 `CLAUDE.md` 加上「資訊寫在哪裡」
- `todo.md` 改名為 `TODO.md`，查證後改寫成 project-plan 格式，產生 `ClipTwin_計畫.html`
- 在 Windows 11 執行全部 48 個測試，通過；更新 `docs/packaging.md` 的測試範圍
- `.gitignore` 補上金鑰、紀錄檔與依賴資料夾的規則

### 問題與解法（Problems & Solutions）
- project-init 的腳本不寫入非空資料夾 → 專案結構已符合 software 類型，只手動補缺少的文件
- 原本的 DEVLOG 由新到舊 → 舊條目不動，從這一筆起加在檔尾

### 待辦事項（TODO）
- 在這台 Windows 打包出安裝檔，要先安裝 NSIS → TODO.md「第 1 階段」
- 掃描第一階段的安全問題 → TODO.md「第 1 階段」
- 訂出影片測試資料與驗收標準 → TODO.md「第 2 階段」
- 確認 ffmpeg 與 fpcalc 的取得方式 → TODO.md「第 2 階段」
- 命令列加入影片群組 → TODO.md「第 2 階段」
