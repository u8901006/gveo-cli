# gveo-cli

用 **Google AI Studio 網頁版的免費額度**生圖、生影片的命令列工具。參考 [ffroliva/gflow-cli](https://github.com/ffroliva/gflow-cli) 的做法：以 Playwright 開啟你自己已登入的瀏覽器設定檔，自動操作 AI Studio Playground，再把結果存到本機。

> AI Studio 的說明：*Usage in AI Studio UI is free of charge when no API key is selected.*
> 因此 gveo 每次執行前都會確認「No API key selected」；若偵測到已選 API key 會直接中止（除非加 `--allow-api-key`）。

> 註：`aistudio.google.com/models/veo` 的「Get started」現在導向 **Gemini Omni**，AI Studio 影片模型即為 Omni 1.2 / 1.1 Flash。

## 安裝

```powershell
uv tool install --editable E:\gVEOcli
```

需要已安裝 Google Chrome（預設使用系統 Chrome；可用環境變數 `GVEO_BROWSER_CHANNEL=msedge` 改用 Edge）。

## 第一次登入

```powershell
gveo login
```

會開一個 Chrome 視窗，登入 Google 帳號直到看到 AI Studio Playground，視窗會自動關閉。登入狀態存在 `%USERPROFILE%\.gveo\profile`（可用 `GVEO_HOME` 改位置）。

```powershell
gveo status
```

## 生圖（Nano Banana）

```powershell
gveo image "一顆放在木桌上的紅蘋果，棚拍" -a 16:9 -r 2K
gveo image "把背景換成海邊" -i .\photo.jpg          # 參考圖 / 修圖
gveo image "貓咪貼紙" -n 4 -m nano-pro               # 跑 4 次，用 Nano Banana Pro
```

## 生影片（Gemini Omni）

```powershell
gveo video "紙船漂在平靜的池塘上，微微漣漪" -d 4 -r 360p
gveo video "鏡頭慢慢推近" -i .\start.png -a 9:16 -d 8   # 圖生影片
```

## MCP server（讓 Claude 直接呼叫）

`gveo mcp` 以 stdio 執行 MCP server，提供四個工具：

| 工具 | 說明 |
|---|---|
| `generate_image` | prompt、model、aspect_ratio、resolution、reference_images、out_dir |
| `generate_video` | prompt、model、aspect_ratio、resolution、duration_seconds（3–15）、reference_files、out_dir |
| `list_models` | 列出模型別名 |
| `check_status` | 檢查登入狀態與是否未選 API key |

結果預設存到 `~/.gveo/outputs`（可用環境變數 `GVEO_OUT` 改），工具回傳檔案的絕對路徑。

註冊到 Claude Code（所有專案可用）：

```powershell
claude mcp add --scope user gveo -- gveo mcp
```

或在 Claude Desktop / 其他 MCP client 的設定加入：

```json
{ "mcpServers": { "gveo": { "command": "gveo", "args": ["mcp"] } } }
```

需先在終端機執行過一次 `gveo login`。每次生成會跳出 Chrome 視窗，完成後自動關閉；同一時間只會執行一個生成。

## 共用選項

| 選項 | 說明 |
|---|---|
| `-m, --model` | 別名或模型 ID（`gveo models` 列出） |
| `-o, --out` | 輸出資料夾，預設 `outputs` |
| `-n, --count` | 重複執行次數 |
| `--headless` | 隱藏瀏覽器。AI Studio 目前會拒絕 headless 執行（Permission denied），所以預設會開出 Chrome 視窗 |
| `--timeout` | 每次等待秒數，預設 600 |
| `--json` | 以 JSON 輸出結果（進度訊息走 stderr） |

結束碼：0 成功、3 未登入、4 生成失敗（例如額度用完，訊息會顯示 AI Studio 的回覆）。

## 模型

```
image  nano2       gemini-3.1-flash-image         Nano Banana 2 (預設)
image  nano2-lite  gemini-3.1-flash-lite-image    Nano Banana 2 Lite
image  nano-pro    gemini-3-pro-image             Nano Banana Pro
image  nano21      gemini-nano-banana-2.1         Nano Banana 2.1
image  nano        gemini-2.5-flash-image         Nano Banana
video  omni        gemini-omni-1.2-flash          Gemini Omni 1.2 Flash (預設)
video  omni-1.1    gemini-omni-1.1-flash          Gemini Omni 1.1 Flash
```

也可直接傳 AI Studio 上看到的任何模型 ID。

## 注意事項

- 非 Google 官方工具。它操作的是你自己的帳號與網頁介面，Google 的服務條款適用；介面改版時選擇器可能失效。
- 生成時會跳出一個 Chrome 視窗（AI Studio 拒絕 headless），請勿操作它，完成後自動關閉。失敗時截圖與頁面文字存於 `~/.gveo/debug`。
- 每次生成都會在 AI Studio 的 Library 留下一筆 prompt（與手動操作相同）。
- 免費額度由 Google 決定、隨時可能變動；額度用完時 gveo 會回報錯誤而不會改用付費 key。
