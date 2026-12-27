# Windows 打包

產出 `dist/ClipTwin-<版本>-windows-x64-setup.exe`（不進版控）。版本號在 `src/cliptwin/__init__.py`。

## 在 Linux 上（目前的做法）

```
python3 src/scripts/build_on_linux.py
```

需要的系統套件寫在該檔開頭。Wine 只負責執行 PyInstaller，Python 與套件都是官方的 Windows 版；做安裝程式前會核對每個 DLL／PYD 和來源相同。

## 在 Windows 上

先安裝 [uv](https://docs.astral.sh/uv/) 與 [NSIS 3](https://nsis.sourceforge.io/)，再執行：

```
uv sync --no-dev --group build --extra window
uv run --no-sync python src/scripts/build_windows.py
```

這條路徑還沒有實際跑過。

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
| 全部測試（48 個） | 通過 | 通過（2026-12-27，Windows 11，從原始碼執行） |
| 命令列：掃描、比對、匯出、驗收資料 | 通過 | 未測 |
| 安裝、從 0.1.0 升級、移除、PATH | 通過 | 未測 |
| MCP：以官方用戶端連安裝版，查詢與掃描 | 通過 | 未測 |
| 程式開著時安裝會提醒 | 不能測（Wine 不鎖執行中的檔案） | 未測 |
| 開不了視窗時改用瀏覽器、重複啟動 | 通過（從原始碼執行） | 未測 |
| 桌面視窗 | 不能測（沒有 WebView2），改在 Linux 用 WebKitGTK 測過開啟、選資料夾、關閉時詢問 | 未測 |

Wine 裡測的是把 numpy 換上墊片的複本，因為 Wine 9 缺少它要的函式；安裝檔裡是原檔。

## 簽章

沒有簽章時，SmartScreen 會警告「已保護您的電腦」。要消除警告需要付費的程式碼簽章憑證，由使用者決定。
