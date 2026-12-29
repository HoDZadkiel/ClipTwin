# Windows 打包

產出 `dist/ClipTwin-<版本>-windows-x64-setup.exe`（不進版控，發行時上傳到 GitHub Releases）。版本號在 `src/cliptwin/__init__.py`。

## 在 Linux 上（目前的做法）

```
python3 src/scripts/build_on_linux.py
```

需要的系統套件寫在該檔開頭；全新的容器還要裝 `python3` 與 `ca-certificates`。Wine 只負責執行 PyInstaller，Python 與套件都是官方的 Windows 版；做安裝程式前會核對每個 DLL／PYD 和來源相同。

2026-12-27 在 WSL 的 Ubuntu 24.04 容器裡實際跑過，約 4 分鐘，產出 32.2 MB。它用 Python 3.12；在 Windows 上打包會用當時環境的 Python（這次是 3.14），所以兩份檔案清單不同，掃描同一份測試資料的匯出結果則完全相同。

## 在 Windows 上

先安裝 [uv](https://docs.astral.sh/uv/) 與 [NSIS 3](https://nsis.sourceforge.io/)，再執行：

```
uv sync --no-dev --group build --extra window
uv run --no-sync python src/scripts/build_windows.py
```

2026-12-27 在 Windows 11 用 NSIS 3.13 實際跑過，產出 34.3 MB，解開後的檔案與打包來源相同。

## 內容

- `ClipTwinApp.exe`：桌面視窗，捷徑指向它
- `cliptwin.exe`：命令列
- `THIRD-PARTY-LICENSES.txt`：第三方授權，打包時產生

## 安裝程式的行為

- 裝在 `%LOCALAPPDATA%\Programs\ClipTwin`，可以改位置，不需要系統管理員
- 資料庫在 `%LOCALAPPDATA%\ClipTwin`，升級不會動到；移除時可以勾選一併刪除，預設保留
- 預設把安裝資料夾加入使用者的 PATH，可以取消勾選；移除時一併拿掉
- 升級：直接執行新版安裝檔，資料庫會自動更新格式
- 程式開著時會請使用者先關閉，包括正在使用 MCP 的 AI 程式
- 移除只刪 ClipTwin 自己的檔案；安裝資料夾裡有別的東西時會留下

## 測試範圍

| 項目 | Wine | 真的 Windows |
| --- | --- | --- |
| 全部測試（48 個） | 通過 | 通過（2026-12-27，Windows 11，從原始碼執行，當時 65 個） |
| 命令列：掃描、比對、匯出、驗收資料 | 通過 | 通過（2026-12-27，安裝版跑過掃描、比對、匯出；驗收資料用打包後、未安裝的程式） |
| 安裝、從 0.1.0 升級、移除、PATH | 通過 | 通過（2026-12-27，靜默執行，原 PATH 1745 字）；移除時勾選「一併刪除資料」未測 |
| MCP：以官方用戶端連安裝版，查詢與掃描 | 通過 | 通過（2026-12-27，Claude Code 2.1.358 接安裝版）：查詢、重新掃描、拒絕清單外的資料夾、關閉後接著掃。`--allow-judge` 未測 |
| 程式開著時安裝會提醒 | 不能測（Wine 不鎖執行中的檔案） | 通過（2026-12-27，修正後）：提醒、重試、關閉後繼續安裝；靜默安裝會以代碼 2 結束，檔案不變 |
| 開不了視窗時改用瀏覽器、重複啟動 | 通過（從原始碼執行） | 未測；直接用 `app --browser` 開瀏覽器並自動登入通過（2026-12-27，安裝版，Edge） |
| 桌面視窗 | 不能測（沒有 WebView2），改在 Linux 用 WebKitGTK 測過開啟、選資料夾、關閉時詢問 | 開啟、「瀏覽…」、掃描、匯出 CSV、開啟所在資料夾、關閉時詢問通過（2026-12-27） |

2026-12-27 以前打包的 0.2.0 與更早版本不會提醒（已修正），用那些安裝檔重裝前要先自己關閉 ClipTwin。改 `WaitClosed` 時注意：NSIS 的 `${Errors}` 讀過一次就會清除。

Wine 裡測的是把 numpy 換上墊片的複本，因為 Wine 9 缺少它要的函式；安裝檔裡是原檔。

## 簽章

沒有簽章時，SmartScreen 會警告「已保護您的電腦」。要消除警告需要付費的程式碼簽章憑證，由使用者決定。
