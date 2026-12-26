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
