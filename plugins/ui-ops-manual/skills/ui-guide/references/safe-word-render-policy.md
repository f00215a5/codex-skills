# UI 操作說明書的渲染政策

## 選擇方式

Windows、macOS 的互動桌面都預設先用 Word。每次先確認本次 DOCX 的結構，再直接嘗試必要的匯出。Word 無法啟動、授權遭拒或匯出失敗時，改用 Documents 的 LibreOffice。新任務會重新嘗試 Word。全程不更改系統權限。

1. 每項任務在工作區建立新的驗證資料夾。字型、代表圖、成品和修訂使用同一個 `--session-dir`，每次另指定空的輸出目錄。Word 使用固定的 `--work-root ~/.codex/tmp/word-render`。PowerShell 可用 `Join-Path $HOME '.codex/tmp/word-render'` 展開路徑。
2. 讀取 `render_policy.py get --work-root <root>`。沒有舊設定時為 `default/auto`。已記住的 `allow` 繼續允許備援，`deny` 禁止 LibreOffice。損毀或無法讀取時為 `ask`，先釐清原意。除非使用者要求，不更改舊設定。
3. Word Render 的 `--get-preference --work-dir <root>` 讀取工具偏好。未指定為 `auto`。明確要求使用單一工具時才用 `--renderer word` 或 `--renderer libreoffice`。後者完全略過 Word。若與 `deny` 衝突，停止並說明。無人值守環境禁止啟動 Word。
4. 以實際產出的 `render-evidence.json` 確認工具、來源雜湊及頁數。權限遭拒時，同一任務不換目錄重試。使用者處理完權限且要求再試，才開新任務目錄。若中途改用 LibreOffice，用同一任務重跑字型及代表圖，確認最終排版。

## 執行

先查看 Word Render 的 `--help` 是否支援 `--session-dir` 及 `--structure-report`。新版使用以下命令。代表頁用 `--stage sample`，與 `manual` 一樣必須提供對應的結構報告及圖片清單。只有獨立的純字型診斷 `--stage glyph` 省略報告。不另做空白 Word 預檢。

```text
<python> "<ui>/scripts/audit_delivery.py" --docx "<manual.docx>" --output "<qa>/audit.json" --image-evidence "<qa>/images.json" --require-default-layout
<python> "<ui>/scripts/render_policy.py" render --stage manual --settings "<qa>/settings.json" --work-root "<root>" --session-dir "<qa>/session" --word-render "<word-render>/scripts/render_docx.py" --docx "<manual.docx>" --structure-report "<qa>/audit.json" --output-dir "<qa>/final" --emit-pdf
```

用 Documents 隨附的 Python。無圖片才省略 `--image-evidence`，非預設版型才省略 `--require-default-layout`。每次建置後重做結構檢查。圖檔未通過、結構失敗或報告與文件不符，先修正再渲染。`manual_review` 需逐項目視判定。獨立審核仍在渲染後完成。

若只裝舊版 Word Render，明示只用 LibreOffice 時直接呼叫 Documents。其餘沿用舊版實際文件轉檔並傳入既有政策，勿多做空白預檢。失敗後本次其餘工作直接使用允許的備援，禁止備援時停止。若未裝 Word Render，記錄原生驗證工具缺失，按上述政策採用 Documents 或停止。兩者皆失敗時保留結構結果，視覺驗證未完成。

## 何時沿用匯出

在本任務建立 settings.json，包含非空字串 fonts（實際字型及字型版本或檔案雜湊）、layout（版型、建置器及邊界版本）、rendererVersion（允許的引擎版本與工具版本）。變更時另存新檔，缺少可核實的環境資訊時不可跨環境沿用。每次匯出使用 180 DPI，從 render-evidence.json 凍結來源、工具、頁碼與每頁 PNG 雜湊至 render-receipt.json。

同一任務同一份完稿換審閱者、補佐證或只修改審核文字時，在相同命令加上 `--reuse`，沿用原輸出目錄。通過只代表檔案相符。紀錄缺漏就補看漏頁，不因此匯出。未通過先核對差異，文件、版型、字型、引擎或頁圖已改變、遺失才重建受影響成果，另存新目錄。正文或圖說即使只改一字也可能重新分頁，同批改完匯出整份一次，逐頁以 100% 檢查。使用者指定的審閱者必須自行判讀。

舊工具的相容路徑若缺少原生證據，需由同一匯出程序整理來源 SHA-256、實際引擎、版本、總頁數及逐頁路徑，並以 render_receipt.freeze 建立對應紀錄。無法證明來源及完整性時不給正式通過。

## 偏好與回報

使用者要求記住或重設本技能的備援偏好時才執行 `render_policy.py set --work-root <root> --fallback-policy allow|deny` 或 `render_policy.py reset --work-root <root>`。重設後回到預設。跨任務工具偏好需另行明示才使用 Word Render 的 `--set-preference`。偏好不代替系統授權。

只在對話及驗證紀錄回報工具、政策來源、失敗分類、缺字檢查和逐頁檢視結果。文件內只放使用者的操作內容。
