# Word Render

在 Codex 使用 `$word-render` 逐頁檢查現有 DOCX，適合確認中文字型、表格是否被截斷，以及截圖與圖說是否分頁。Documents 負責編修文件，Word Render 匯出頁面供檢查。

## 檢查一份文件

附上 DOCX 或提供可讀取的檔案路徑。若只接受特定工具的結果，請在開始前說明。

```text
用 $word-render 逐頁檢查這份 DOCX。請先用 Microsoft Word 匯出，
確認表格沒有超出頁邊，圖說與對應截圖在同一頁。
請列出實際使用的工具、總頁數、需修改的頁碼與原因。
```

| 需要的結果 | 可加上的指示 |
| --- | --- |
| 優先使用 Word | 若 Word 無法匯出，可用 LibreOffice，請說明原因。 |
| 只接受 Word | 這次只用 Word，無法匯出就停止。 |
| 直接用 LibreOffice | 這次直接用 LibreOffice，略過 Word。 |

## 判讀環境與結果

- Windows 或 macOS 的互動桌面預設先使用 Word，並透過 `pdftoppm` 產生各頁 PNG。Linux 或無人值守環境使用 Documents 的 LibreOffice。
- Word 啟動失敗、授權遭拒或匯出失敗時，預設依允許的備援設定改用 LibreOffice。同一任務不反覆要求 Word 授權。請以實際匯出的工具判讀結果。
- macOS 請分別核對自動化控制權、檔案存取權與 Office 啟用狀態。處理完權限後，另開任務再試。兩種工具都無法匯出時，版面仍待確認。

只想檢查環境時，可說「用 `$word-render` 檢查這台電腦能否使用 Word 匯出文件」。這項診斷可能匯出一份空白測試文件。

## 切換安裝來源

僅限原本安裝 `word-render@personal` 的使用者。先確認 Derick's Skills 已列出 Word Render，再執行以下指令。確認只有新版啟用後另開任務。

```sh
codex plugin remove word-render@personal
codex plugin add word-render@codex-skills
codex plugin list
```

進階設定見 [Word Render 操作與測試](../../plugins/word-render/README.md)。

[安裝與更新](../installation.md) · [選擇其他外掛](../../README.md#選擇哪一個-plugin) · [下載 Word 使用指南](../Dericks-Skills-使用指南.docx)
