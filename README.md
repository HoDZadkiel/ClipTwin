# ClipTwin

找出重複或改過的圖片與影片。圖形介面、命令列和 MCP（給 AI 程式用）共用同一份資料，只讀取檔案、列出結果，**沒有移動或刪除檔案的功能**。所有比對都在自己的電腦上進行。

> [!NOTE]
> 目前是 0.2.0，只有第一階段可以用。相機照片只測過 71 張，請自己看過再決定要不要刪圖。

| 階段 | 找什麼 | 狀態 |
| --- | --- | --- |
| 一 | 同一張圖的不同解析度版本 | 可以使用 |
| 1.5 | 裁切、缺損、旋轉、翻轉的圖片 | 未開始 |
| 二 | 同一部影片的不同解析度或轉檔版本 | 未開始 |
| 三 | 角落加了廣告的影片 | 未開始 |
| 四 | 插入廣告片段的影片 | 未開始 |

## 安裝

**Windows 安裝檔**：從 [Releases](https://github.com/HoDZadkiel/ClipTwin/releases/latest) 下載 `ClipTwin-<版本>-windows-x64-setup.exe` 執行，裝好後從開始功能表或桌面開啟 ClipTwin。不必裝 Python，也不需要系統管理員。安裝檔沒有數位簽章，Windows 可能會跳出「已保護您的電腦」，要按「其他資訊」→「仍要執行」。升級時直接執行新版安裝檔，掃描結果和判斷都會保留。要自己打包請看 [docs/packaging.md](docs/packaging.md)。

安裝版不能讀 iPhone 的 HEIC 照片；需要時請用下面的方式從原始碼安裝。

**從原始碼安裝**：需要 Python 3.12 以上和 [uv](https://docs.astral.sh/uv/)，Windows 和 Linux 測試過，macOS 沒有測過。

```
git clone https://github.com/HoDZadkiel/ClipTwin
cd ClipTwin
uv tool install .
```

要讀 iPhone 的 HEIC 照片，最後一行改成 `uv tool install ".[heic]"`。

## 圖形介面

```
cliptwin app
```

會用瀏覽器開啟，只有這台電腦連得到。Windows 安裝版開的是自己的視窗；從原始碼安裝時，加上 `window`（`uv tool install ".[window]"`）也會開視窗，`--browser` 可以改回瀏覽器。

掃描到一半關閉視窗會先詢問；已完成的部分會保留。

1. **資料夾**：加入要檢查的資料夾，按「掃描全部並比對」。上方會顯示進度，可以隨時停止，下次接著做。
2. **重複**：程式認為是同一張的圖，標出建議保留哪一張。點圖片可以並排或重疊比較。
3. **待確認**：太小或差異介於中間的圖，按「是重複」或「不是重複」。
4. **判斷紀錄**：你標記過的結果，重新掃描後仍會保留，也可以復原。

鍵盤：`↑` `↓` 換組，`Y` 是重複，`N` 不是重複。

## 命令列

Windows 安裝版會把 `cliptwin` 加入 PATH（安裝時可以取消勾選）。裝好後要開新的終端機才會生效。

```
cliptwin run D:\Photos          掃描加比對，一次做完
cliptwin run                    之前掃過的資料夾全部更新一次，適合放進工作排程器
cliptwin list                   列出群組
cliptwin show 1a2b3c4d5e        看一組的比對依據
cliptwin judge 1a2b3c4d5e yes   標記是重複（no 是不是）
cliptwin export -o 結果.csv --format csv
cliptwin folders                看資料夾清單
cliptwin doctor                 檢查環境
```

只掃描用 `scan`，只比對用 `match`。所有指令加 `--help` 會列出選項。

結束代碼：0 成功、1 有資料夾沒完成、2 用法錯誤、3 已有另一個工作在執行、130 被停止。

## 接到 AI 程式（MCP）

先在 ClipTwin 加入資料夾，再執行 `cliptwin mcp --config`，它會印出填好路徑的設定。

Claude Code：

```
claude mcp add --scope user cliptwin -- cliptwin mcp
```

Claude Desktop 等用 JSON 設定的程式（`command` 建議用 `--config` 印出的完整路徑）：

```json
{
  "mcpServers": {
    "cliptwin": { "command": "cliptwin", "args": ["mcp"] }
  }
}
```

接好後可以直接問，例如「更新 ClipTwin 的掃描，列出最占空間的十組重複圖片」。

| 工具 | 做什麼 | 預設 |
| --- | --- | --- |
| `cliptwin_query` | 查總覽、進度、群組、比對依據、讀取失敗、判斷紀錄 | 開啟 |
| `cliptwin_scan` | 重新掃描已加入的資料夾，或停止掃描 | 開啟 |
| `cliptwin_judge` | 標記是不是重複，會註明是 AI 標的，可以在 UI 復原 | 關閉，加 `--allow-judge` 開啟 |

AI 不能加入新資料夾、看圖，也不能移動或刪除檔案。檔名和路徑會送到你用的 AI 服務。

## 判斷方式

- **同一張**：每張圖存一個 256 位元的畫面雜湊，相近的再用縮圖複核，位移、局部差異和細部（例如文字）都相同才算。
- **不會當成同一張**：連拍、畫面中有東西走動、局部被改過的圖。
- **建議保留**：像素最多的；像素相同時選檔案較大的。被放大過的圖像素也多，程式分不出來，請自己看。

## 測試結果

把 183 張漫畫頁各縮成最多 4 種尺寸、2 種 JPEG 品質，共 1464 個版本：

| | ClipTwin | Krokiet 12.0.2，預設值 | Krokiet，不略過小檔 |
| --- | --- | --- | --- |
| 和原圖分在同一組 | 100% | 37.4% | 42.6% |
| 至少和一個同圖版本同組 | 100% | 74.3% | 100% |
| 不同圖片配在一起 | 0 | 0 | 0 |
| 模擬連拍分在同一組 | 0／183 | 64／183 | 64／183 |

這些版本由 ClipTwin 自己的工具產生，門檻也是為這類版本調整的，所以對 ClipTwin 有利。Krokiet 找的是「相似」圖片，把連拍放在一起不算它的錯；它用同版本的命令列程式測試。

找不到的：裁切、缺損、旋轉、翻轉過的圖。模糊得明顯，或縮到短邊 64 以下的圖，可能只列為待確認或找不到。

另外用 71 張相機照片測試，568 個縮小版本全部找回，不同圖片沒有誤配；3 組真實連拍共 57 對，沒有誤判為重複，1 對列為待確認。

用公開資料集的 1570 張手機截圖測試，沒有把內容不同的截圖判為重複；只差幾個字的會列為待確認。寬 1080 的畫面只差一個數字、字又小於約 32 像素時，仍可能判為重複。

公開資料集的評分見 [docs/benchmark.md](docs/benchmark.md)，完整數據與限制見 [docs/evaluation.md](docs/evaluation.md)，架構見 [docs/architecture.md](docs/architecture.md)。

## 用自己的照片驗收

```
cliptwin testset make D:\原圖 D:\cliptwin-test
cliptwin testset eval D:\cliptwin-test
```

`make` 會挑最多 200 張原圖，產生各種尺寸、品質和模擬連拍；原圖不會改動。有真的連拍照片時，每組放一個子資料夾，加上 `--bursts D:\連拍`。

## 開發

```
uv sync
uv run pytest
```

## 授權

[Apache-2.0](LICENSE)。打包成安裝檔時，第三方套件的授權會列在 `THIRD-PARTY-LICENSES.txt`。
