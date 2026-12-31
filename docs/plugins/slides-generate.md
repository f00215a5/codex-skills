# 互動簡報與講稿

用程式碼、操作畫面或已確認的資料製作教學與產品展示。預設交付可離線播放的 `index.html` 和逐頁講稿 `speaker.md`。內建 HTML 與 Markdown 工具只需要 Python 3.9 以上版本的標準函式庫。

## 先試播空白模板

| 環境 | 在對話中輸入 |
| --- | --- |
| Codex | `$slides-generate 我要試播空白模板` |
| Claude Code | `/slides-generate:slides-generate 我要試播空白模板` |
| Claude 聊天與 Cowork | 輸入 `/`，選取簡報技能後說「我要試播空白模板」。 |

空白試播使用內建範例，會產生 `index.html` 和 `playback.json`，不讀取業務專案或個人偏好。製作正式簡報時，請交代聽眾、時間和想讓聽眾看懂的差異，並附上可用的畫面或專案位置。

```text
請用附件的訂單流程，為客服同仁製作 10 分鐘的互動教學簡報。
用同一張訂單比較出貨前後能否取消，標出核對結果的位置。
附上逐頁講稿，說明何時切換到實機示範。
```

## 調整與保存設定

1. 首次製作時開啟設定頁，或輸入「我要調整設定」。若想直接製作，請說「這次略過設定」。沒有本機瀏覽器時，下載 HTML 後在電腦開啟。
2. 選擇主題、圖示和內頁排版，按「套用並試播」。可選單一主題，或選多個主題在播放時切換。內頁可依內容自動安排全寬、分欄或對角配置。
3. 在「播放設定」匯出 `playback.json`。若要保存為本機預設，請附檔並說「以後都用這份設定」。單純試播或匯出不會改變偏好。
4. Codex 與 Claude 的本機偏好分開保存。雲端環境可能無法跨對話保留，請下載設定檔供下次上傳。分享前檢查檔內的自訂圖示與資料夾路徑。

## 找到成品

本機預設每次詢問位置。「固定輸出」遇同名檔會自動編號，「每次建立新資料夾」會將簡報與講稿放進同一個日期時間子目錄。設定頁可按「瀏覽」或輸入路徑。當次指定的位置優先，僅能下載時請直接保存交付檔。

需要會後閱讀版時可指定 Markdown。若有可用的簡報工具，也可指定 PowerPoint，互動分支會改為分頁或對照呈現。

更多設定見[試播與 Mac 啟動](../../plugins/slides-generate/skills/slides-generate/references/trial.md)、[主題與偏好](../../plugins/slides-generate/skills/slides-generate/references/design.md)、[自製 SVG](../../plugins/slides-generate/skills/slides-generate/references/artwork.md)與[輸出格式](../../plugins/slides-generate/skills/slides-generate/references/output.md)。

[安裝與更新](../installation.md) · [選擇其他外掛](../../README.md#選擇哪一個-plugin) · [下載 Word 使用指南](../Dericks-Skills-使用指南.docx)
