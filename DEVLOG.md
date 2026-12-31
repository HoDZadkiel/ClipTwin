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

### 修改內容（Changes）
- 安裝 NSIS 3.13，第一次在 Windows 打包出 `dist/ClipTwin-0.2.0-windows-x64-setup.exe`，沒有執行安裝
- 修改 `deploy/windows/installer.nsi`，更新 `docs/packaging.md` 與 `TODO.md`

### 問題與解法（Problems & Solutions）
- Windows 版 NSIS 找不到 `${SOURCE}/*` → 改用 `\*`

### 待辦事項（TODO）
- 在 Linux 重新打包一次 → TODO.md「第 1 階段」

### 修改內容（Changes）
- 在 Windows 11 安裝 0.2.0 並實際操作，結果寫進 `docs/packaging.md` 與 `TODO.md`；沒有改程式碼

### 問題與解法（Problems & Solutions）
- 程式開著時重裝不會提醒 → 原因是 NSIS 的 `${Errors}` 讀取後會清除旗標；已用小程式重現，尚未修正
- Claude 桌面版直接在 `%LOCALAPPDATA%` 建立的檔案只有它自己看得到 → 改從終端機面板執行安裝

### 待辦事項（TODO）
- 修正重裝提醒失效 → TODO.md「第 1 階段」

### 修改內容（Changes）
- 修正 `deploy/windows/installer.nsi` 的 `WaitClosed`，重新打包並安裝 0.2.0
- 實測重裝提醒與「開啟所在資料夾」，更新 `docs/packaging.md` 與 `TODO.md`

### 問題與解法（Problems & Solutions）
- 程式開著時重裝不會提醒 → 每次開檔後立刻把結果記到變數，不再依賴會被清除的錯誤旗標
- 開啟所在資料夾時檔案沒有反白 → 直接執行 `explorer /select` 也一樣，不是 ClipTwin 的問題，不修改

### 待辦事項（TODO）
- 測試升級、移除，以及掃描中關閉視窗 → TODO.md「第 1 階段」

### 修改內容（Changes）
- 在 Windows 11 測試從 0.1.0 升級、移除、掃描中關閉視窗，全部通過；更新 `docs/packaging.md` 與 `TODO.md`

### 問題與解法（Problems & Solutions）
- 沒有 0.1.0 的安裝檔 → 從 commit `3c89663` 在暫存資料夾重新打包，只改 `File /r` 的路徑寫法

### 待辦事項（TODO）
- （可選）移除時勾選「一併刪除資料」 → TODO.md「第 1 階段」

### 修改內容（Changes）
- 用使用者提供的圖片跑驗收，並測裁切、模糊、噪訊、缺損等情境，結果寫進 `docs/evaluation.md`；程式沒有修改
- 更新 `REQUIREMENTS.md`「待確認」、`TODO.md` 與計畫網頁

### 問題與解法（Problems & Solutions）
- 驗收未通過 → 一組連拍其實是同一次快門的兩個檔案，屬於資料問題；原圖也全是漫畫頁，所以驗收項目不打勾
- 現有程式找不到裁切與缺損 → 試跑 SIFT 加幾何對齊可以找到，但分不出連拍，只能列為待確認

### 待辦事項（TODO）
- 放寬幾乎空白頁面的複核 → TODO.md「第 1 階段」
- 找出裁切、缺損、旋轉、翻轉的圖片（待使用者決定） → TODO.md「收件匣」

### 修改內容（Changes）
- 加入「第 1.5 階段：裁切或缺損的圖片」，並寫好驗收標準草案；更新 `REQUIREMENTS.md`（R-006）、`TODO.md`、`CLAUDE.md`、`docs/architecture.md`、`docs/evaluation.md` 與計畫網頁，沒有改程式

### 問題與解法（Problems & Solutions）
- 程式訊息與文件已使用「第二階段」等編號 → 新階段用 1.5，影片階段不重新編號

### 待辦事項（TODO）
- 確認第 1.5 階段的驗收標準 → TODO.md「第 1.5 階段」

### 修改內容（Changes）
- 第 1.5 階段的驗收標準定案，全文從 `docs/evaluation.md` 移到 `REQUIREMENTS.md` R-007；`TODO.md` 打勾並更新計畫網頁，沒有改程式

### 修改內容（Changes）
- `src/cliptwin/verify.py`：差異最大的一區不超過 3 個灰階時不看 `peak`；`VERIFY_VERSION` 改為 2
- `src/tests/test_features.py`：加 2 個幾乎空白頁面的測試；50 個測試全部通過
- 更新 `docs/evaluation.md`、`TODO.md` 與計畫網頁

### 問題與解法（Problems & Solutions）
- 2 頁漫畫的 8 個縮小版沒找回 → 一般區差異接近 0，`peak` 倍數被放大；改用實際灰階差判斷是不是壓縮雜訊
- 門檻先試 4 灰階，會多放過 15 個小修改 → 收緊到 3，只多放過 2 個

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 用 Claude Code 2.1.358 接安裝版的 MCP，測查詢、重新掃描與三種關閉方式，全部通過；更新 `docs/packaging.md`、`TODO.md` 與計畫網頁，沒有改程式

### 問題與解法（Problems & Solutions）
- 強制結束 Claude Code 或 MCP 伺服器後，60 秒內重新掃描會顯示已有工作在執行 → 屬於原本的設計（心跳逾時 60 秒），逾時後會自動接著掃

### 待辦事項（TODO）
- 無新增

## 2026-12-27

### 修改內容（Changes）
- 用 claude-security 以 low 強度掃描整個專案，報告在 `CLAUDE-SECURITY-20261227-081057/`；沒有改程式碼
- 更新 `TODO.md` 與計畫網頁：掃描項目打勾，3 個漏洞各寫成一項待辦

### 問題與解法（Problems & Solutions）
- 報告只有 2 個發現，第 3 個（F3）併在 F1 之下 → 觸發條件與驗收方式不同，分開寫成待辦
- 掃描只讀程式碼，沒有執行 → 另外在暫存資料夾用無害檔案實測 F1 與 F3（Pillow 12.3.0，專案鎖定 13.0.0），兩者都重現；F2 確認網址會放進程序參數，沒有在 Linux 上實測搶登入
- 第一次實測假 `gswin32c.exe` 沒有被執行 → 原因是測試環境設了 `NoDefaultCurrentDirectoryInExePath`，取消後就會執行

### 待辦事項（TODO）
- 修正偽裝成圖片的 EPS 會啟動 Ghostscript → TODO.md「第 1 階段」
- 修正 ICO 與 ICNS 可繞過像素上限 → TODO.md「第 1 階段」
- 修正登入代碼出現在瀏覽器的程序參數 → TODO.md「第 1 階段」

### 修改內容（Changes）
- `src/cliptwin/decode.py`、`testset.py`：`Image.open` 只接受 `FORMATS` 列出的格式，擋下 EPS、WMF、ICO、ICNS
- `src/cliptwin/ui/server.py`、`ui/window.py`：改用 `UiServer.open_browser()`，登入網址寫進 0600 的暫存檔，瀏覽器參數只有檔案路徑
- 補 15 個測試，65 個測試全部通過；更新 `docs/architecture.md`、`TODO.md` 與計畫網頁

### 問題與解法（Problems & Solutions）
- 從本機檔案跳到登入網址再 303 導向時，Chrome 與 Firefox 不送 `SameSite=Strict` 的 cookie，登入失敗 → 改回傳同站頁面再跳到首頁
- 掃描報告只列一處開瀏覽器的程式 → `window.py` 的 `run_without_window` 也有同樣問題，一起修

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 重新打包 `dist/ClipTwin-0.2.0-windows-x64-setup.exe`（SHA-256 開頭 `2853a1e8`），包含空白頁複核與三個安全修正；版本號沒有改
- 在這台電腦覆蓋安裝：安裝檔案與打包來源相同，PATH 不變，沒有建立 `%LOCALAPPDATA%\ClipTwin`
- 安裝版檢查：偽裝的 EPS 與 ICO 記為讀取失敗、2 頁近空白漫畫判為 2 組重複、瀏覽器自動登入且參數沒有代碼、桌面視窗與 MCP 正常
- `docs/packaging.md`：更新測試範圍

### 問題與解法（Problems & Solutions）
- 更新前後匯出的 JSON 不同 → 只多了複核用的 `gray` 欄，其他內容相同
- 用強制結束關掉 `app --browser` 會留下登入暫存檔 → 裡面的代碼用過或程式結束後就無效，不另外處理

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 在 WSL 的 Ubuntu 24.04 容器用 `build_on_linux.py` 重新打包成功（32.2 MB），69 個 DLL／PYD 和來源相同；`dist` 仍保留 Windows 打包的那一份
- Linux 上從原始碼跑 65 個測試全部通過，包括登入暫存檔的權限檢查
- 產出的安裝檔在 Wine 裡安裝、重裝、移除通過；程式直接在 Windows 執行，匯出結果和 Windows 打包版相同，桌面視窗可開啟與關閉
- 更新 `docs/packaging.md`、`TODO.md` 與計畫網頁

### 問題與解法（Problems & Solutions）
- WSL 的 `sudo` 需要密碼 → 改用一次性的 Docker 容器，專案唯讀掛載，做完刪除容器與映像檔

### 待辦事項（TODO）
- 無新增

## 2026-12-28

### 修改內容（Changes）
- 用 Krokiet 12.0.2 的命令列版跑同一份測試資料作對照，結果寫進 `docs/evaluation.md`；沒有改程式
- 更新 `TODO.md` 與計畫網頁

### 問題與解法（Problems & Solutions）
- 命令列版的預設（Gradient、Nearest、差異 5）和視窗版不同，找回率低到不合理 → 從 12.0.2 原始碼查出視窗版預設（Mean、Lanczos3、差異 10）後重測
- `testset eval` 要求和原圖同組，Krokiet 會把版本拆成幾組而被低估 → 另外計算「有配對」

### 待辦事項（TODO）
- 無新增

## 2026-12-29

### 修改內容（Changes）
- `README.md`：加上目前狀態、測試結果、找不到的情況與授權，說明目前沒有安裝檔可以下載
- 授權定為 Apache-2.0：加回 `LICENSE`，`pyproject.toml` 註明授權；`REQUIREMENTS.md` 新增 R-008
- 專案改為公開；`CLAUDE.md` 的版控說明同步更新

### 問題與解法（Problems & Solutions）
- 公開會讓歷史第一版的 Apache-2.0 授權一起被看到 → 先請使用者決定授權再公開
- 機密掃描報兩項高風險 → 都是誤報（「憑證」一詞與 `%LOCALAPPDATA%` 路徑）

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- GitHub 開啟機密掃描與推送保護
- 建立 GitHub Release v0.2.0（指向 62b059f），上傳 Windows 安裝檔；匿名下載後雜湊相同
- `README.md` 改為從 Releases 下載安裝檔；同步更新 `docs/packaging.md`、`TODO.md` 與計畫網頁

### 問題與解法（Problems & Solutions）
- 安裝檔是 2026-12-27 打包的，早於公開的 commit → 解開逐一比對，兩個執行檔裡的 ClipTwin 程式碼與該 commit 相同，不必重新打包
- 授權檔裡出現 GPL 字樣 → 只有 PyInstaller（有允許散布的例外條款）與授權原文的提及，沒有 x265

### 待辦事項（TODO）
- 把 Windows 安裝檔放到 GitHub Release（已完成）→ TODO.md

## 2026-12-30

### 修改內容（Changes）
- 用使用者的 71 張相機照片與 3 組真實連拍完成第一階段照片驗收：找回 100%、誤配 0、連拍誤判 0；沒有改程式
- 結果寫進 `docs/evaluation.md`，更新 `README.md`、`TODO.md` 與計畫網頁

### 問題與解法（Problems & Solutions）
- 連拍第 1 組仍有同一次快門的兩個檔案，會讓 eval 判定未通過 → 在暫存複本拿掉其中一張，使用者的資料夾不動，並在結果中註明

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 使用者確認第一階段驗收通過，`TODO.md` 打勾並更新計畫網頁；第 1.5 階段先不開始

### 問題與解法（Problems & Solutions）
- 原完成條件寫「使用者同意開始第 1.5 階段」，和這次的決定不符 → 改為「使用者確認第一階段驗收通過」

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 更新 GitHub Release v0.2.0 的說明，換成相機照片的測試結果
- 用一萬張圖測第 1.5 階段的候選速度與命中率，結果寫進 `docs/evaluation.md`；更新 `TODO.md` 與計畫網頁，沒有改正式程式

### 問題與解法（Problems & Solutions）
- 使用者指定的資料夾只有 8510 張 → 用左右翻轉的特徵補到一萬，並在結果註明
- 同時處理一億像素的照片，記憶體用完 → 先縮小原圖並減少程序；正式實作時要限制同時處理的大圖
- 裁切留 50% 等情境的內點不夠 → 特徵點從 400 增加到 1500 可達 97%，但要壓縮才符合每張 60 KB
- 介面相同的截圖有大量內點 → 尚未解決，列為待辦

### 待辦事項（TODO）
- 找出能擋掉「介面相同的截圖」的複核方法 → TODO.md

### 修改內容（Changes）
- 依使用者要求新增 R-009：測試不再存取 2026-12-30 速度測試用的照片來源；`TODO.md` 的截圖複核項目註明要另找圖片，並更新計畫網頁

### 問題與解法（Problems & Solutions）
- 無

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 用程式產生 1152 張假截圖，測試「對齊後比較畫面」能不能擋掉介面相同的截圖；結果寫進 `docs/evaluation.md`，更新 `TODO.md` 與計畫網頁，沒有改正式程式

### 問題與解法（Problems & Solutions）
- 只看內點擋不住介面相同的截圖 → 對齊後逐格比較，一致的格子要占 80%，誤列從 1671 對降到 5 對
- 特徵點太多會超過每張 60 KB → 1500 點、描述子降到 32 維，約 54 KB
- 裁切留 50% 與模糊 1% 未達標，速度也太慢 → 尚未解決，細節在 TODO.md

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 第 1.5 階段實驗：加速、重疊規則、改進裁切留 50% 與模糊 1%，用一萬張圖庫驗證；結果與做法寫進 `docs/evaluation.md`，更新 `TODO.md` 與計畫網頁，沒有改正式程式

### 問題與解法（Problems & Solutions）
- 模糊 1% 與裁切留 50% 找不到 → 挑特徵點時保留大的點並分散到整張圖，比較前先讓兩張模糊程度相近；找到 98.6% 與 99.3%
- FLANN 找候選推算要 33 分鐘 → 改用分群後整批計算，461 秒
- 配對與畫面比較太慢 → 重複使用記憶體、先用重疊規則淘汰、達標就提早結束；400 對的判定和加速前相同
- 分群查詢把記憶體用完 → 暫存表只留需要的部分
- 統計腳本的名稱對不上，截圖找回率顯示 0% → 修正後重算；規則沒有更動
- 只有一小塊不同的圖仍擋不住 → 尚未解決，細節在 TODO.md

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 新增 R-010：只有一小塊不同的圖列為待確認可以接受，不算誤列；更新 `TODO.md` 與計畫網頁

### 問題與解法（Problems & Solutions）
- 修正 ↑ 2026-12-30：「只有一小塊不同的圖仍擋不住 → 尚未解決」→ 不需排除（使用者決定，R-010）

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 用使用者提供的 248 張真實截圖驗證第 1.5 階段的規則；結果寫進 `docs/evaluation.md`，更新 `TODO.md` 與計畫網頁，沒有改正式程式

### 問題與解法（Problems & Solutions）
- 同一種頁面、不同紀錄的截圖有 13 組被列為待確認，未達標 → 尚未解決，改法與限制寫在 `docs/evaluation.md`

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 新增 R-011：同一種頁面、不同紀錄的截圖算誤列
- 實驗「缺損」與「兩邊都有內容但不同」分開計算；結果寫進 `docs/evaluation.md`，更新 `TODO.md` 與計畫網頁，沒有改正式程式

### 問題與解法（Problems & Solutions）
- 同一種頁面、不同紀錄被列為待確認 → 限制散在各處的衝突格不超過 0.8%，新的假截圖從 1160 對降到 14 對
- 缺損一半的圖衝突偏高 → 原因是估計模糊程度時把空白也算進去，改成只看兩邊都有內容的區域
- 貼上一塊圖的會一起被排除 → 扣掉相連的最大一塊再算；貼圖占 15% 時仍會少找到一些
- 格線相同的表格擋不住 → 尚未解決，細節在 TODO.md

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 第 1.5 階段實驗：處理格線相同的表格，並用新規則重量一萬張的時間；結果寫進 `docs/evaluation.md`，更新 `TODO.md` 與計畫網頁，沒有改正式程式

### 問題與解法（Problems & Solutions）
- 表格不同的字集中在一欄，被當成一塊缺損 → 只有內部幾乎沒有相同格子的實心塊才算缺損或貼圖，誤列從 378 對降到 48 對
- 新規則一開始讓裁切留 50%、75% 掉到九成以下 → 原因是範圍外的黑色混進邊界，改用邊緣顏色延伸
- 一張圖同時缺三小塊時只找回 60% → 尚未解決，標準沒有列這個情境，限制寫在 `docs/evaluation.md`

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 用公開資料集 MobileViews 的 1570 張截圖驗證第 1.5 階段的規則，並用正式程式第一階段掃描同一批圖；結果寫進 `docs/evaluation.md`，更新 `TODO.md` 與計畫網頁，沒有改正式程式

### 問題與解法（Problems & Solutions）
- 修正 ↑ 2026-12-30：「誤列從 378 對降到 48 對」→ 只在假截圖成立，換成真實程式截圖沒有通過（同程式 25855 對仍列出 6010 對，模糊 1% 找回 69.8%）→ 尚未解決
- 正式程式第一階段把只差幾個字的截圖判為重複 → 尚未解決，原因是複核用的縮圖太小

### 待辦事項（TODO）
- 修正第一階段把內容不同的截圖判為重複 → TODO.md

### 修改內容（Changes）
- 修正第一階段把內容不同的截圖判為重複：`verify.py` 加入細部差異與模糊對齊（`VERIFY_VERSION` 3，不必重新掃描），`match.py` 改為跟著最像的代表、待確認合併成組，`app.js` 在待確認群組加「這張是重複」按鈕；補了測試
- 新增 `src/scripts/public_benchmark.py` 與 `docs/benchmark.md`，記錄公開資料集的評分（R-012）；更新 `CLAUDE.md`、`README.md`、`docs/architecture.md`、`docs/evaluation.md`

### 問題與解法（Problems & Solutions）
- 只差幾個字的截圖判為重複 → 逐個 6×6 小方塊比對內容，公開資料集從 2212 對降到 0，照片與漫畫找回率維持 100%
- 整張輕微模糊的同一張圖被當成不同 → 先把較清楚的一張調到差不多模糊再比
- 修正後待確認暴增，縮小版也跟錯原圖 → 待確認依代表合併成組（504 組降到 193 組），縮小版跟著明顯最像的那張
- 很小的字（寬 1080 時約 32 像素以下）只差一個數字仍可能漏掉 → 尚未解決，限制寫在 `docs/evaluation.md`

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 使用者接受小字的限制，「修正第一階段把內容不同的截圖判為重複」打勾，重新產生計畫網頁

### 問題與解法（Problems & Solutions）
- 無

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 第 1.5 階段實驗：用公開資料集改善模糊找回率與誤列；結果寫進 `docs/evaluation.md`、`docs/benchmark.md`，更新 `TODO.md` 與計畫網頁，沒有改正式程式

### 問題與解法（Problems & Solutions）
- 模糊的截圖找不到 → 原因是特徵點太少，另存兩組先模糊再取的特徵點，模糊 1% 與綜合的比對找回率都到 99.4%
- 只有導覽列和黑邊相同的頁面被列出 → 直線不算相同，兩邊都多出內容就排除，每 1000 張從 74.4 組降到 39.7 組，仍未達標
- 新規則一開始把真正的缺損也排除 → 缺口的邊框被當成多出的內容，改為整塊大多是直線的不計
- 截圖裁切 50% 在挑候選時就漏掉 → 只計位置與縮放一致的票，綜合從 79% 升到 93%，裁切 50% 仍只有 67%，尚未解決

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 第 1.5 階段實驗：處理空白頁誤列與候選漏掉，用沒看過的 `018_734.zip` 驗證；結果寫進 `docs/evaluation.md`、`docs/benchmark.md`，更新 `TODO.md` 與計畫網頁，沒有改正式程式

### 問題與解法（Problems & Solutions）
- 相似截圖占滿候選名額 → 第一階段已成組的圖只占一個名額，綜合的命中率到 100%；裁切 50% 只到 68.7%，尚未解決
- 載入中的空白頁被當成缺損 → 缺的地方以單一底色為主又沒有缺口邊框就不列，每 1000 張從 26.5 組降到 15.3 組，仍未達標
- 空白頁規則一開始讓照片補 30% 白塊的找回率從 96% 降到 58% → 只用在內容以單一底色為主的圖，恢復到 96%（調整用的圖；驗證時是 93%）

### 待辦事項（TODO）
- 無新增

## 2026-12-31

### 修改內容（Changes）
- 第 1.5 階段實驗：排除只有狀態列、導覽列等共用介面相同的誤列，用沒看過的 `016_870.zip` 驗證；結果寫進 `docs/evaluation.md`、`docs/benchmark.md`，更新 `TODO.md` 與計畫網頁，沒有改正式程式

### 問題與解法（Problems & Solutions）
- 只有共用介面相同的頁面被列出 → 同一塊內容出現在多組差很多的圖中就不算證據，每 1000 張從 19.9 組降到 10.5 組，仍未達標
- 同一個程式的相似頁面也被當成共用介面，缺損找不回來 → 只計整張相同不到 50% 的其他組，找回率恢復
- 幾乎空白的圖產生變形時出錯，之前沒算進找回率 → 改成沒有特徵點就算失敗

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 使用者決定同一頁只差跳出選單或還沒載入完不算誤列，寫進 `REQUIREMENTS.md` R-014；同步更新 `TODO.md`、`docs/evaluation.md`、`docs/benchmark.md` 與計畫網頁

### 問題與解法（Problems & Solutions）
- 已記錄的 10.5 組包含這種情況 → 測試圖片已刪除，不重算，在文件註明，下次評分起扣除

### 待辦事項（TODO）
- 無新增

### 修改內容（Changes）
- 第 1.5 階段實驗：試「相同對話框、背景不同」的規則，用沒看過的 `011_1152.zip` 驗證；結果寫進 `docs/evaluation.md`、`docs/benchmark.md`，更新 `TODO.md` 與計畫網頁，沒有改正式程式

### 問題與解法（Problems & Solutions）
- 對話框規則只少 1 組誤列，卻讓補兩塊的找回率從 98.8% 降到 90.0% → 不採用
- 修正 ↑ 2026-12-31：共用介面規則「找回率恢復」→ 常見畫面的缺損圖仍會漏掉，缺少下半只找回 83.8%（換檔案驗證才發現）→ 尚未解決
- `011_1152.zip` 有一半是同一個畫面，每 1000 張的組數偏低 → 另外計算每 1000 種畫面的組數，不當成達標

### 待辦事項（TODO）
- 修正共用介面規則漏掉常見畫面缺損圖的問題 → TODO.md

### 修改內容（Changes）
- 第 1.5 階段實驗：修正共用介面規則漏掉常見畫面缺損圖的問題，用沒看過的 `012_1138.zip` 驗證；結果寫進 `docs/evaluation.md`、`docs/benchmark.md`，更新 `TODO.md`、`REQUIREMENTS.md`「待確認」與計畫網頁，沒有改正式程式

### 問題與解法（Problems & Solutions）
- 常見畫面缺少下半時找不回來 → 看得出蓋掉一塊單色長方形、其他部分都相同時仍列出；011 從 83.8% 升到 97.5%，012 從 96.2% 升到 97.5%，誤列沒有增加
- 每 1000 張仍有 13.6 組誤列，未達標 → 多數是同一頁跳出對話框或狀態不同，算不算誤列待使用者確認

### 待辦事項（TODO）
- 確認同一頁跳出對話框或狀態不同算不算誤列 → TODO.md

### 修改內容（Changes）
- `REQUIREMENTS.md` 新增 R-015：同一頁只差對話框、錯誤訊息、按鈕狀態或些微捲動不算誤列；從「待確認」移除，並更新 `docs/evaluation.md`、`docs/benchmark.md`、`TODO.md` 與計畫網頁

### 問題與解法（Problems & Solutions）
- 修正 ↑ 2026-12-31：`012_1138.zip` 每 1000 張誤列 13.6 組、未達標 → 4.5 組、低於標準的 5 組（算法依 R-015 改變，規則沒有變；只有一個檔案，還不能說整體達標）

### 待辦事項（TODO）
- 用沒看過的檔案，依 R-015 再確認誤列數 → TODO.md

### 修改內容（Changes）
- 第 1.5 階段實驗：改進截圖裁切 50% 的候選，用 `016_870.zip` 調整、沒看過的 `013_1460.zip` 驗證；結果寫進 `docs/evaluation.md`、`docs/benchmark.md`，更新 `TODO.md`、`REQUIREMENTS.md`「待確認」與計畫網頁，沒有改正式程式

### 問題與解法（Problems & Solutions）
- 裁切 50% 的正確圖常排在投票第 20 名之後 → 取前 100 名，對齊縮圖比對畫面後重排；013 的命中從 86% 升到 98%，誤列沒有增加
- 截圖與漫畫檔同名，正確答案被蓋掉，3 張被誤算成找不到 → 照片與漫畫另外命名後重算
- 013 每 1000 張誤列 46.1 組，未達標 → 59 組是同一個單字表只差解釋展開或收合，算不算誤列待使用者確認

### 待辦事項（TODO）
- 確認同一頁的項目展開或收合算不算誤列 → TODO.md
- 量新做法處理一萬張的時間 → TODO.md

### 修改內容（Changes）
- `REQUIREMENTS.md` 新增 R-016：同一頁只差項目展開或收合不算誤列；從「待確認」移除，並更新 `docs/evaluation.md`、`docs/benchmark.md`、`TODO.md` 與計畫網頁

### 問題與解法（Problems & Solutions）
- 修正 ↑ 2026-12-31：`013_1460.zip` 每 1000 張誤列 46.1 組、未達標 → 4.9 組、低於標準的 5 組（算法依 R-016 改變，規則沒有變）

### 待辦事項（TODO）
- 用沒看過的檔案，依 R-016 的算法直接驗證誤列數 → TODO.md

### 修改內容（Changes）
- 第 1.5 階段實驗：用一萬張程式產生的圖量新做法的時間，結果寫進 `docs/evaluation.md`，更新 `TODO.md` 與計畫網頁，沒有改正式程式

### 問題與解法（Problems & Solutions）
- 一萬張約 60 分鐘，超過標準，最慢的是挑候選（多個執行緒無法真正同時執行投票） → 投票與重排改由多個程序執行，結果相同；模糊層先縮小再取特徵；推估約 27 分鐘

### 待辦事項（TODO）
- 用真實截圖重測縮小模糊層後的找回率與誤列 → TODO.md
- 試驗用 OCR 排除待確認中文字不同的配對 → TODO.md

### 修改內容（Changes）
- 第 1.5 階段實驗：用 012 與 013 測小型 OCR，並重測加速後的特徵；結果寫進 `docs/evaluation.md`，更正 `docs/benchmark.md`，更新 `TODO.md` 與計畫網頁，沒有改正式程式；下載的截圖與 OCR 套件測完已刪除

### 問題與解法（Problems & Solutions）
- 只比讀到的字會誤刪正確配對，只比文字位置的畫面排除不了真正的誤列 → 兩者都不同才排除（用 OCR 找位置再比畫面是使用者提議），013 真正的誤列從 8 組降到 4 組，沒有誤刪
- 修正 ↑ 2026-12-31：`013_1460.zip` 每 1000 張誤列 4.9 組、低於標準 → 5.6 組、未達標（「選擇國家」與「重設密碼」是不同頁面，上次誤歸為同一頁）
- 修正 ↑ 2026-12-31：一萬張推估約 27 分鐘 → 約 28～29 分鐘（真實截圖要算共用介面的比例較高）；加上 OCR 約 31～40 分鐘

### 待辦事項（TODO）
- 縮短 OCR 的時間，讓一萬張回到 30 分鐘內 → TODO.md

### 修改內容（Changes）
- `REQUIREMENTS.md` 新增 R-017：OCR 不改成掃描後的背景步驟，時間算進 30 分鐘的標準；更新 `TODO.md` 與計畫網頁

### 修改內容（Changes）
- `REQUIREMENTS.md` 新增 R-018：OCR 由使用者開關、預設關閉，時間不算進 30 分鐘；R-017 的時間部分由它取代；`TODO.md` 新增開關的待辦
- 第 1.5 階段實驗：OCR 只讀畫面不同的區塊，結果寫進 `docs/evaluation.md`，更新 `TODO.md` 與計畫網頁，沒有改正式程式；下載的截圖與 OCR 套件測完已刪除

### 問題與解法（Problems & Solutions）
- OCR 讀整張圖太慢，推估一萬張 3.4～7.8 分鐘 → 只讀兩邊都有內容但不同的區塊，降到 0.6～1.6 分鐘，沒有誤刪；013 真正的誤列是 5 組，比讀整張多 1 組

### 待辦事項（TODO）
- 加入「使用 OCR 輔助判讀」開關，預設關閉 → TODO.md

### 修改內容（Changes）
- 使用者決定開啟 OCR 時只讀畫面不同的區塊，寫進 `REQUIREMENTS.md` R-018 與 `TODO.md`
- 第 1.5 階段實驗：用沒看過的 `017_1416.zip` 做總驗證，結果寫進 `docs/evaluation.md`、`docs/benchmark.md`，更新 `TODO.md`、`REQUIREMENTS.md`「待確認」與計畫網頁，沒有改正式程式；下載的截圖與 OCR 套件測完已刪除

### 問題與解法（Problems & Solutions）
- 總驗證未通過：裁切 50% 找回 93.8%，低於 95% → 尚未解決
- 幾乎空白的圖讓挑候選的實驗程式當掉 → 特徵點不到 4 個時沒有候選，從那一步重跑

### 待辦事項（TODO）
- 改進裁切 50% 的找回率，再用新的檔案驗證 → TODO.md
- 確認同一頁但輸入或選擇的內容不同算不算誤列 → TODO.md
