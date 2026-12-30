# 截圖標註與渲染 QA

在有截圖、紅框、游標標註或 DOCX 渲染時閱讀本規格。標註語意 QA 與 DOCX 版面 QA 是兩個必經關卡。

## 0. 結果回報邊界

所有 renderer 偵測結果、權限問題、fallback 與未完成的視覺驗證，必須**對話中向使用者回報**。它們**不得寫入 DOCX**；交付文件只保留使用者確認的操作內容，不得在使用提醒、表格、圖說或更新紀錄加入執行環境警語。

## 1. 標註語意 QA（先於 DOCX 建置）

先依 [screenshot-completeness-workflow.md](screenshot-completeness-workflow.md) 確認完整頁面主圖及覆蓋清單，再依 [incremental-qa-workflow.md](incremental-qa-workflow.md) 管理代表圖校準、小批次與變更失效。主圖須保留頁面定位與操作上下文；單欄位／按鈕裁切圖即使紅框正確，也不能通過主圖驗收。

所有圖片改用 [screenshot-manifest.md](screenshot-manifest.md) 的單張統一 manifest。每次 capture 都重新保存 capture state 和 raw SHA256；raw hash 改變，即使 PNG 尺寸相同，也要重新測量每筆 redaction／annotation bbox。不能把前張圖的固定 y range、列距或日期／表單座標套到另一張圖。

每張標註圖建立**結構化 manifest**，並與 raw、redacted（如有隱碼）、annotated PNG 一起保存於受限 QA 工作區。raw 圖只作來源比對，不得進入交付封裝、DOCX 媒體或 reviewer 報告；每筆至少記錄：

```json
{
  "sourceImage": "raw/create-task.png",
  "originalImageSize": { "width": 1920, "height": 1080 },
  "viewportCssSize": { "width": 1536, "height": 864 },
  "annotations": [
    {
      "id": "1",
      "controlName": "儲存",
      "caption": "紅框 1：儲存按鈕。",
      "bbox": { "x": 1050, "y": 670, "width": 92, "height": 40 },
      "source": "dom",
      "status": "verified"
    }
  ]
}
```

manifest 必須保留**原始截圖尺寸**、控制項名稱、座標、caption 編號、標註來源與驗收狀態。每個紅框／游標對應一筆資料；圖說只能使用已驗收項目的 id 與控制項名稱。

能取 DOM 時，先以 `getBoundingClientRect` 取得控制項邊界。把 CSS viewport 座標換算為候選框前，先確認 device pixel ratio、scrollbar 裁切、full-page 重排、固定 header 覆蓋和工具的 scroll 定義；不要全局假設 1:1，也不要機械套用 `pngWidth / viewportWidth`。一般 viewport 截圖可在確認縮放模型後換算 `x = rect.left × pngWidth / viewportWidth`、`y = rect.top × pngHeight / viewportHeight`；若有 scrollbar 裁除或內容仍 1:1，應依已知控制項逐張校正。全頁截圖須依實際輸出尺寸及工具定義換算文件座標（含適用的水平／垂直捲動），不能用全頁高度除以 viewport 高度作為像素倍率；固定元素、內部捲動區和連續 viewport 需逐張對照實際圖像並在 100% 做 pixel-level 檢查。僅在工具契約允許時讀取 DOM。人工操作只做**最終微調**；新 DOM 流程要保留 source bbox、transform、capture id／raw hash，使用 `dom-manual-adjusted` 時另記調整原因，並維持標註 `pending` 直到直接檢視。若實際 bbox 與重算結果不同，先修正 mapping 或重新擷取，不能只改 status 繞過座標 gate。沒有可證明的 viewport／clip 轉換時不能猜座標。

要遮蔽或標註畫面上的實際文字時，在工具契約允許的目前 DOM context 內，優先用目前節點的 `Range.getBoundingClientRect()` 取得文字邊界，再只回傳數值座標；不要把文字值回傳或寫入 manifest：

```javascript
const range = document.createRange();
range.selectNodeContents(observedTextNode);
const rect = range.getBoundingClientRect();
return { x: rect.x, y: rect.y, width: rect.width, height: rect.height };
```

`observedTextNode` 必須來自這次 capture 的目前頁面；若 DOM／evaluate 不在工具契約內，不能猜測座標。不要在網頁內執行遮罩，先保存 raw，再對離線副本處理。若 CUA screenshot 契約回傳 `Uint8Array`，可在同一 Node runtime 以 `fs/promises.writeFile` 落地後計算 hash；這不是瀏覽器替代控制，也不能自行發明 CUA API。

每張截圖在凍結後執行下列最後一行一次，讀取 coordinate_provenance.status、annotation_output.status 和 manifest_status。預覽與核准之間必須直接看圖。座標校準不證明標記語意。新 DOM 流程不可用 full-page、未知來源、舊 hash 或缺少 transform 的資料通過。

標註工具的正式命令使用目前 plugin 內的 `annotate.py`：

```text
<bundled-python> "<skill>/scripts/annotate.py" draw --defer-pixels --image "<qa>/redacted.png" --annotations "<qa>/one.json" --output "<qa>/annotated.png" --provenance-output "<qa>/annotation-provenance.json"
<bundled-python> "<skill>/scripts/annotate.py" check --image "<qa>/redacted.png" --annotations "<qa>/one.json" --require-approved
<bundled-python> "<skill>/scripts/validate_screenshot_manifest.py" --manifest "<qa>/one.json" --base-dir ".." --output "<qa>/one-manifest-validation.json" --require-coordinate-provenance --verify-annotation-output
```

`--verify-output` 與 `--verify-annotation-output` 只做父圖綁定、紅色框／badge／游標像素和 hash 的機械檢查；仍須直接檢視每張圖，確認目標控制項、狀態與文字沒有被遮住。輸出與 provenance 必須使用新檔名，不覆寫輸入或既有 checkpoint。

validator 只驗 hash、PNG 尺寸、bbox 範圍、protected area 不重疊、id／caption／source／狀態欄位；`geometry_status: "pass"` 不等於隱碼或標註語意通過。`manifest_status: "pass"` 也只代表 manifest 的機械檢查與明示 review state，`semantic_review` 仍為 `not_performed`。pending 預覽不得報成 manifest pass；builder 仍要逐張 100% 直接檢視，並由 independent reviewer 完成獨立交付審核。

在 **DOCX 建置前**，每張新建或受影響的 annotated PNG 輸出後都要直接開圖，將 raw + annotated 以 **100%** 並排逐張檢視；manifest 的 `checked` 不能代替這項實圖檢查。以該張 capture state／source hash 對照 caption 所描述的實際畫面狀態，狀態不符或 caption 沿用舊圖時退回重取。確認 badge／紅框不壓控制項文字，mask 只覆蓋實際敏感值及必要的文字 padding，不把整欄塗成黑條；座標落在空白或偏離控制項時退回重測。逐筆通過以下清單才將 `status` 設為 `verified`：

代表圖除上述原圖檢視外，必須先嵌入預定 DOCX／容器並以最終 renderer 實際檢查縮放後的完整主圖、操作位置、caption 與必要 detail 是否可讀；這是校準後續小批次的可讀性依據。後續只對新建或受影響的圖片重做語意檢查；未變且 asset ledger 的 hash／依賴可驗證者依 delta review 承接原結果。

1. raw 圖中確實有 manifest 指定的控制項，且紅框完整框住該控制項，不框到鄰近控制項或空白。
2. 紅框編號、manifest id 與 caption 編號三者一致；caption 使用畫面上的實際名稱。
3. 框線、編號和游標不遮蔽控制項文字、輸入值或錯誤訊息。
4. 截圖顯示的狀態與步驟相符（例如按鈕可用、對話框已開啟、成功訊息已出現）。

**紅框、編號、caption 三者一致**是獨立的交付條件。Word／LibreOffice 會驗證圖片是否被裁切、縮放或排版錯誤，**不能取代標註語意檢核**；若 raw 圖上的座標就錯，最終 DOCX 等比嵌入也無法修正它。

上述 manifest 的 `verified` 是標註製作階段的狀態，不代表獨立交付審核已通過；交付前仍須依 [independent-delivery-review.md](independent-delivery-review.md) 由 reviewer 直接檢查成品、需求與原始證據。

## 2. 渲染環境與錯誤分類

依 [safe-word-render-policy.md](safe-word-render-policy.md) 使用固定 Word 工作根目錄及本次專用的驗證目錄。完成結構檢查後，將最新報告傳入成品渲染命令。暫存檔及工具輸出使用可寫入的任務工作區，不改動永久環境設定。代表頁須有自己的結構報告。

若 DOCX 含 CJK live text，先依 [cjk-render-preflight.md](cjk-render-preflight.md) 用與正式文件相同的 renderer 校準代表頁中的可編輯文字。PDF／PNG 產生成功但代表頁文字出現方框、替代字元或不可讀文字時，分類為 **CJK glyph 預檢失敗**；不可宣稱渲染驗證已通過。只有 LibreOffice 路徑可使用任務限定的 `FONTCONFIG_FILE` 重試；Word 路徑需改用 Word 可讀的已驗證字型。

第一次實際匯出時確認 Word 是否可用。保留失敗分類和最終工具。實際工具若改變，重驗字型及代表圖。

| 類別 | 可觀察證據 | 後續處理與回報 |
| --- | --- | --- |
| **權限受限** | 系統拒絕自動化、檔案存取、使用者取消或沙箱限制。 | 記錄明確訊號。來源不明時只標示拒絕存取。預設改用 LibreOffice，明示限用 Word 或 `deny` 則停止。勿重試授權。 |
| **Word 無法完成匯出** | 缺少元件、Office 尚未啟用、轉檔失敗或工作目錄忙碌。 | 依同一備援政策處理。不可刪除其他工作檔案或把授權錯誤當成未安裝。 |
| **CJK glyph 預檢失敗** | 最終 renderer 產生 PDF／PNG，但可編輯的中日韓文字出現方框、替代字元或不可讀文字。 | Word：使用 Word 可讀的已驗證 CJK 字型重跑。LibreOffice：取得使用者確認的字型目錄，建立任務限定 Fontconfig 後重跑。兩者均不可把 exit code 0 當成通過。 |
| **文件或其他渲染失敗** | Word 可啟動，但特定 DOCX 匯出／轉檔失敗。 | 保留 evidence，修正文件或依 `word-render` 記錄 fallback reason；不要歸因為紅框座標問題。 |

交付時在對話或外部 QA 紀錄記錄**最終實際 renderer**、engine、Word／Office 版本（若有）、頁數、是否有 fallback，以及與初次失敗相關的路徑處理。只描述最後成功的 renderer；不要將 review environment、權限或備援工具資訊寫入 DOCX。

## 3. DOCX 版面 QA（在標註驗收後）

使用政策選定的工具產生最終 PNG，逐頁 100% 檢查**整份**文件的頁面裁切、截圖縮放、框線可讀性、caption 與圖像相鄰性、表格與分頁；表格置中與尺寸彈性判準見 [visual-consistency-standard.md](visual-consistency-standard.md)。DOCX 版面 QA 發現圖片框線偏移時，先回到 raw + redacted + annotated manifest 判斷是原圖座標、圖片裁切，還是文件版面問題；修正後重新執行受影響圖片的語意驗收與整份版面檢查。未變資產可承接語意 review，但 hash 不能代替像素／版面檢查；全域版面變更時所有頁面均須重檢。

同一輪 renderer 檢查每個操作小節的真正 Word numbering：第一個可見步驟必須從 1 開始，後續步驟依序增加，下一小節也必須重新從 1 開始。若畫面仍接續前節，回到 [default-document-layout.md](default-document-layout.md) 重新建立獨立 numbering definition，確認各使用 level 的重設設定，再依最新 renderer 重跑；不得用普通文字的「1.」前綴假裝編號。
