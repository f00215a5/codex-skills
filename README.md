# Derick's Skills

這個 repository 提供名為 Derick's Skills 的個人 Codex marketplace，可由本機 checkout 或 GitHub repository 加入 Codex，並安裝其中的 plugins。

請參閱 [Word 使用指南](docs/Dericks-Skills-使用指南.docx)，內含市集安裝圖解、外掛選擇和可直接使用的範例。本專案採用 [MIT 授權](LICENSE)。

## 安裝與更新

第一次使用時，請從本機或 GitHub 擇一加入市集。本機來源請選擇包含 `.agents/plugins/marketplace.json` 的專案根目錄。所有外掛都隨專案提供，包含 Word Render。

```powershell
codex plugin marketplace add "<repository-root>"
```

也可直接使用 GitHub repository：

```powershell
codex plugin marketplace add https://github.com/f00215a5/codex-skills.git
```

安裝一個或多個 plugin：

```powershell
codex plugin add word-render@codex-skills
codex plugin add ui-ops-manual@codex-skills
codex plugin add ui-ops-manual-lite@codex-skills
codex plugin add ui-diagrams@codex-skills
codex plugin add mantis-excel-update@codex-skills
codex plugin add derick-skill-maintenance@codex-skills
codex plugin add slides-generate@codex-skills
```

確認安裝版本：

```powershell
codex plugin list
```

從 GitHub 加入的市集可用 `codex plugin marketplace upgrade codex-skills` 更新。本機來源請先更新專案目錄。接著對要更新的外掛再執行一次 `codex plugin add <plugin>@codex-skills`，並在**新的 Codex 任務**中使用。

## 選擇哪一個 plugin？

| 需求 | 安裝 plugin | 呼叫 skill | 重點 |
| --- | --- | --- | --- |
| 製作／修改 DOCX 並優先使用 Microsoft Word 視覺驗證 | `word-render` | `$word-render` | Windows、macOS 的互動式 Word 可用時優先 Word；否則交由 Documents／LibreOffice。 |
| 製作完整 UI 操作說明書，且需要 Word-first 逐頁視覺驗證 | `ui-ops-manual` | `$ui-guide` | 截圖、紅框、欄位定義、操作影響與 DOCX 視覺 QA。 |
| 製作 UI 操作說明書，但只需 Python 結構／語意 QA | `ui-ops-manual-lite` | `$ui-guide-lite` | 僅使用 Python venv、`python-docx` 與 Pillow，不需要 Word 或 LibreOffice。 |
| UI 說明書需要流程圖、關係圖、架構圖、狀態圖或泳道圖 | `ui-diagrams` | `$ui-diagrams` | 僅檢查 draw.io 就緒狀態並交接給 `drawio-skill`；不自行產圖。 |
| 以最新 Mantis CSV 更新既有問題單 Excel | `mantis-excel-update` | `$mantis-excel-update` | 保留既有工作簿歷史、格式、公式與備註規則。 |
| 維護個人 Skill 或準備將外掛提供給他人使用 | `derick-skill-maintenance` | `$skill-care`、`$plugin-care` | 兩者共用個人偏好，分別處理本地協作與外掛驗收。 |
| 製作操作教學、產品展示或功能會議簡報 | `slides-generate` | `$slides-generate` | 從程式碼與系統畫面整理操作流程、功能邏輯及產品特色，製作互動式簡報與逐頁講稿。 |

## Word Render

Word Render 的程式、圖示和測試都在 [plugins/word-render](plugins/word-render)。直接從本市集安裝即可，無須另行下載子模組。Documents 用來編修 DOCX，Word Render 負責匯出頁面，供逐頁檢查。

### 從個人市集切換

已安裝 `word-render@personal` 的使用者，請先更新市集，確認 Derick's Skills 已提供 Word Render，再依序執行下列指令。最後確認只有 `word-render@codex-skills` 啟用，並另開任務。初次安裝只需使用上方的安裝指令。

```powershell
codex plugin remove word-render@personal
codex plugin add word-render@codex-skills
codex plugin list
```

### 適用時機

- 使用者要求以 Word 為準檢查版面、字型或 CJK 顯示。
- 需要確認本次會使用 Word 還是 LibreOffice。
- 需要交付每頁渲染 PNG 與 renderer 證據。

### 使用方式

```text
用 $word-render 逐頁檢查這份 DOCX 的中文字型、表格和換頁。
請優先使用 Word，並告訴我實際使用的工具、總頁數和需要調整的位置。
```

只想確認環境時，可以另外要求診斷。這項檢查可能會匯出一份空白測試文件。

```text
用 $word-render 檢查這台電腦能否使用 Word 匯出文件。
```

### 預期行為

- Windows 和 macOS 的互動桌面預設先用 Microsoft Word 直接匯出待檢文件，並用 `pdftoppm` 產生頁圖。一般操作省略空白文件預檢。
- Word 無法啟動、授權遭拒或匯出失敗時，預設改用 Documents 的 LibreOffice。同一任務不會反覆要求 Word 授權。新任務會重新檢查。Linux 或無人值守環境請使用 LibreOffice。
- macOS 使用固定的工作資料夾。若出現提示，請分別核對自動化控制、檔案存取權和 Office 啟用狀態。外掛不會更改系統權限。
- 可以指定「這次只用 Word，無法匯出就停止」或「這次直接用 LibreOffice」。完成後核對實際使用的工具、頁數與每頁圖像。如有改用其他工具，也會說明原因。詳見 [Word Render 操作與測試](plugins/word-render/README.md)。

## UI 操作說明書（完整版）

`$ui-guide` 產製或修訂系統 UI 操作說明書 DOCX，適合需要正式 Word-first 視覺驗證的交付。它會以實際 UI、已確認的 repository 證據與使用者範圍為準，不猜測欄位限制或操作影響。

### 開始前準備

- 目標畫面 URL／路徑清單，或畫面清單檔案。
- 文件名稱、初始版本與交付資料夾。
- 可選：前端 repository（找出頁面、路由與互動規則）與後端 repository（驗證資料異動、鎖定條件與錯誤回饋）。
- 可選：測試帳號或可安全擷取的環境；敏感資料必須遮蔽。

第一次回覆會主動提供「預設範圍確認」表單。確認前不會開始擷取畫面、寫入系統或建立交付檔；可回覆「接受預設」或逐項修改。

### 使用方式

```text
Use $ui-guide to create a UI 操作說明書。
目標畫面：/orders/create、/orders/list
交付：訂單管理操作說明書 v1.0，輸出到 <輸出資料夾>
我會提供前端 repository；後端 repository 不提供。
```

### 文件內容與驗證

- 每個目標畫面包含側邊欄入口、前置條件、實際步驟、可互動欄位／icon／按鈕說明、必填與限制、成功影響和操作後檢核。
- 明確點擊或輸入動作以紅色方框與編號標示；需要時加游標 icon。每個操作小節的步驟從 1 重新編號。
- 兩版共用文字規範與 DOCX 建置器。標題、圖說和表頭預設採海軍藍。文件版本、日期和修訂內容只列在「更新紀錄」，每次修訂另存新檔並在原表追加一列。
- 先檢查 DOCX 結構，再逐頁檢視排版。Windows 和 macOS 預設優先使用 Word，無法使用時依設定改用 LibreOffice。文件、渲染設定及完整頁圖均核對一致時，可沿用既有頁圖。

## UI 操作說明書（輕量版）

`$ui-guide-lite` 與完整版的操作內容、截圖和紅框標註標準一致，但只使用 Python 本地 venv 產製 DOCX，適合不需要 Word／LibreOffice 視覺渲染驗證的工作環境。

### 第一次使用：建立專用 venv

```powershell
python "<ui-guide-lite skill path>\scripts\bootstrap.py"
```

這會建立 `~/.codex/venvs/ui-ops-manual-lite` 並只安裝 `python-docx` 與 Pillow。之後此 skill 的 `annotate.py`、`build_docx.py` 與 `verify_docx.py` 都使用這個 venv。

### 使用方式

```text
Use $ui-guide-lite to create a UI 操作說明書。
目標畫面：/customer/search
交付：客戶查詢操作說明書 v1.0，輸出到 <輸出資料夾>
請使用預設的側邊欄入口、紅框標註、欄位定義與成功影響說明。
```

### 驗證範圍

- 先檢視隱碼截圖上的紅框與編號，再於截圖定稿時核對標註位置和輸出圖檔。
- 與完整版共用文字規範、海軍藍版型和 DOCX 建置器。每次修訂只在同一張「更新紀錄」表追加一列。
- 讀回 DOCX，檢查章節、步驟、表格和嵌圖，逐一核對圖說。相同圖片的尺寸、裁切和解析度未變時，可沿用已核對的圖片預覽。
- 輕量版不執行 Word 或 LibreOffice 渲染。如需逐頁核對分頁、字型和換行，請用完整版 `$ui-guide` 檢查同一份 DOCX。

## UI Diagrams

`$ui-diagrams` 是 UI 說明書的**圖表交接層**，只在使用者明確要求非截圖圖表時使用，例如流程圖、關係圖、架構圖、狀態圖或泳道圖。

### 使用方式

```text
Use $ui-diagrams to prepare a relationship diagram for this UI manual.
```

### 行為與限制

- 截圖、紅框與游標標註不是圖表需求，仍由 `$ui-guide` 或 `$ui-guide-lite` 處理，不會呼叫 `$ui-diagrams`。
- 會檢查 `drawio-skill` 與 draw.io Desktop 是否可用。缺少時會列出缺件、平台安裝命令、上游來源與影響範圍，並詢問：`是否同意為本次任務安裝？`
- 只有目前任務的明確同意與執行環境授權同時具備時，才會安裝。Windows 使用 winget、macOS 使用 Homebrew、Linux 使用官方 release 套件。
- 就緒後立即交給 `$drawio-skill`。本 plugin **不會**自行建立、預覽、匯出或修改 `.drawio`／PNG。
- 使用者拒絕安裝或工具不可用時，只停止圖表分支；UI 說明書其餘流程繼續進行，限制只在對話中說明，不寫入 DOCX。

下游 `drawio-skill` 的預設交付為 `.drawio` 原始檔與 PNG，使用者可在生成前另行指定。

## Mantis Excel 更新

`$mantis-excel-update` 將最新 Mantis CSV 套用到**既有**問題單 Excel。它以問題單號比對後最小化更新，不會每次都用 CSV 重建工作簿，也不會覆寫內建範本。

### 開始前準備

- 最新的 Mantis CSV。
- 要更新的既有 Excel；若沒有，提供 Excel 範本或使用 plugin 內建的唯讀 `template.xlsx`。
- 確認問題單工作表、問題單號欄、狀態欄與輸出位置。
- 確認 CSV 缺少既有問題單時的狀態（預設為「不明」），以及「處理中／待過版／已解決」的狀態值。

### 使用方式

```text
Use $mantis-excel-update to update my existing Mantis issue workbook from the latest CSV.
CSV：<CSV 檔案路徑>
既有工作簿：<既有 Excel 檔案路徑>
輸出：<輸出 Excel 檔案路徑>
```

第一次回覆會先要求範本、欄位對應、替位符號規則與狀態分類確認；未確認前不會寫入 Excel。可回覆「接受預設」或逐項調整。

### 更新規則與交付

- 相同問題單更新已確認欄位；新問題單加到清單末端並沿用相鄰列格式、公式和資料驗證。
- CSV 沒有的既有問題單依確認規則轉為「不明」；保留顯示的前導零、人工備註、格式、公式與篩選。既有 hidden 狀態只保留在未填入問題單的資料列；所有 populated issue rows 在交付前都必須有效可見。
- 內建範本只會先複製到輸出位置再編輯；正常情況下也會保留來源工作簿，交付新的可追溯副本。
- 偵測到「待過版」問題單時，會另行詢問是否更新過版調整工作表。只有取得使用者指定 GitHub Release／PR 的唯讀證據時才填入版號；不明確時保留待確認，不猜測。
- 輸出已儲存且 workbook writer 完全關閉後，會從磁碟唯讀重開 artifact，獨立驗證資料正確性、可見性、公式快取與真實渲染。四層均通過才稱完整成功；沒有可用 renderer 時會明確回報 `PARTIAL`。
- 完成時會回報新增、更新、缺單轉不明與不明總數；若更新過版調整，也會回報已填版號與待確認數。

## Derick's Skill Maintenance

安裝一次即可使用兩個 Skill。開啟新任務後，依維護對象選擇入口。

- **自己的工作流程**用 `$skill-care`。例如「用 $skill-care 檢查我的筆記 Skill 和共用規則有沒有衝突，先給修改範例。」
- **準備分享的外掛**用 `$plugin-care`。例如「用 $plugin-care 檢查這個本機外掛能否打包成 ZIP 給同事，列出驗收計畫，先不改檔。」

### 第一次使用

直接說「$skill-care 初始化」或「$plugin-care 初始化」。選好溝通習慣、協作方式、開發目錄及驗收偏好後，先核對摘要和儲存位置，再選擇儲存、調整或取消。未初始化也能使用預設值。

兩個入口共用 `$CODEX_HOME/derick-skill-maintenance/profile.yaml`。未設定 `CODEX_HOME` 時使用 `~/.codex/derick-skill-maintenance/profile.yaml`。個人設定保留在本機，請勿加入外掛或發行包。一般 YAML 的內附驗證工具使用 Python 3 和 PyYAML，只有 Python 3 時也可讀取 JSON 格式的 YAML。

### 修改與交付

- 先指定要維護的來源及停止點，例如「只分析」、「先提案」或「依方案實作」。需要提交、重裝、推送或建立 PR 時，請在任務中明確指定。
- 可從本機開發目錄直接驗收或封裝 ZIP，無須 Git 或遠端帳號。選用 Git 分支發布時才需要獨立發布分支。
- 交接時確認哪些項目已實測，哪些仍是建議。長任務若漏列比較條件，可要求「依我的 Profile 只複查驗收交接，列出要比較及固定的條件，不重做候選版」。

## 互動簡報與講稿

第一次製作互動簡報時，設定頁會自動開啟。選好輸出資料夾、主題和左上角圖示，按「套用並試播」，就能用空白範例比較排版和播放效果。想直接製作，可回覆「這次略過設定」。

| 想做的事 | 在 Codex 輸入 |
| --- | --- |
| 開啟設定頁，沿用目前的選擇 | `$slides-generate 我要調整設定` |
| 試用空白範例，不讀取專案或個人設定 | `$slides-generate 我要試播空白模板` |
| 儲存個人預設 | 從「播放設定」匯出 `playback.json`，附檔並輸入 `$slides-generate 以後都用這份設定` |

「輸出資料夾」預設為「每次詢問」。選「固定輸出」會直接存到指定資料夾，同名檔案自動編號。選「每次建立新資料夾」會在指定位置建立以日期和時間命名的子資料夾，將簡報與講稿放在一起。從外掛開啟設定頁後可按「瀏覽」選擇資料夾，也可以直接貼上完整路徑。離線開啟 HTML 時，請手動輸入路徑。這次另有指定位置時，優先使用這次的位置。

已儲存的偏好會在下次製作時自動套用。若更新後有尚未設定的新選項，Codex 會列出項目，讓你選擇開啟設定頁、沿用預設值或稍後提醒。試播和匯出不會修改個人預設。自訂圖示與指定的資料夾路徑會包含在播放設定檔中，分享前請先確認。詳見[空白試播與播放設定](plugins/slides-generate/skills/slides-generate/references/trial.md)。

提供專案路徑或系統畫面，說明聽眾和希望解決的問題。若要比較功能改版前後的差異，可以一併指定程式版本或附上範例資料。

```text
用 $slides-generate 為客服同仁製作訂單取消的教學簡報。
先畫出完整流程，再用同一張訂單比較出貨前後的處理方式。附上逐頁講稿和示範時機。
```

預設交付可離線播放的 `index.html` 和逐頁講稿 `speaker.md`。投影時可點選步驟或分支，閱讀時可放大文字。需要其他格式時可指定 Markdown，或搭配可用的簡報工具製作 PowerPoint。

可選單一主題，或勾選多款主題在播放時切換。每頁依內容與可用空間試排全寬、分欄或對角配置。自製 SVG 可依主題調整局部配色，或切換已備妥的重繪稿。詳見[主題與個人偏好](plugins/slides-generate/skills/slides-generate/references/design.md)及[自製 SVG 主題版本](plugins/slides-generate/skills/slides-generate/references/artwork.md)。

內建 HTML 和 Markdown 製作工具使用 Python 3.9 以上版本，只需標準函式庫。macOS 可用 [Mac 啟動方式](plugins/slides-generate/skills/slides-generate/references/trial.md#macos-啟動) 尋找現有 Python，資料夾選擇視窗不需安裝額外套件。可參考[範例與主題設定](plugins/slides-generate/skills/slides-generate/references/output.md)。

## 授權

本專案的程式與文件採用 [MIT 授權](LICENSE)。分享或修改後再散布時，請保留原始著作權與授權聲明。另行安裝的軟體、字型和第三方素材各依其授權使用。

## 使用上的共同原則

- 未明確確認的範圍、欄位對應、輸出位置、資料寫入或安裝操作都不會被猜測或自動執行。
- 對既有 DOCX、Excel 和範本，預設建立新版本／工作副本，不覆寫來源。
- 執行環境、權限、renderer 與工具可用性屬於對話回報，不應混入交付的操作說明書內容。
