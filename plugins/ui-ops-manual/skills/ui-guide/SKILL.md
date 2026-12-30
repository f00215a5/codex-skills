---
name: ui-guide
description: Use when creating or revising a system UI 操作說明書, user manual, or DOCX guide that needs screen captures, annotated controls, field definitions, operation steps, and release-aware evidence.
---

# UI 操作說明書

建立可操作、可驗證的系統 UI 說明書。先確認畫面範圍與預設模板；用實機和來源證據描述畫面，而不是猜測控制項或後續影響。

## 審核工作分配

- 預覽用 `annotate.py draw --defer-pixels --provenance-output <file>`。檢視後以 `annotate.py check --require-approved` 檢查狀態，凍結時以 `validate_screenshot_manifest.py --verify-annotation-output --require-coordinate-provenance` 唯一執行正式像素驗證。將繪製紀錄路徑填入 manifest 的 annotationProvenance，確認 annotation_output.status 與 manifest_status 均為 pass，核對父圖、輸出、座標、工具與輸入 hash。任一變更重驗。未核對不得建置。單獨使用 draw 仍預設自行驗證。僅支援紅框 #D64545，其他顏色需求先說明限制，不能以文件主色代替。
- 以 [審核清單](references/independent-delivery-review.md) 與 scripts/review_checklist.py 整理證據。製作者自查，獨立審閱者直接核對同一份成品並判斷，每項結論只填一次。四類彙整不另開審核輪次。缺證據或無獨立審閱者時保留待審。

## 操作文字與預設配色

首次撰寫或修訂操作文字前，閱讀 [references/manual-writing-standard.md](references/manual-writing-standard.md)（writing-0.7.0）。用畫面原名說明一般使用者在哪裡做、會看到什麼、要查哪個欄位。依序連讀標題、步驟、表格、圖說和結果，刪去重複結論與說教。計算先用白話，保留條件、順序、否定、數值和必要警告。未知限制只記在 QA，缺少必要依據須補查或保留待審。實際介面文字照錄。沿用既有 finding ledger 與審核項目。

預設採海軍藍。主標題、副標題、章節標題、圖說與表頭文字用 #173F70，表頭底色用 #D8E8FA，使用提醒及必要的重點底色用 #EEF5FD。正文深色，表格仍依可用內容區置中。保留系統畫面的原色。截圖上的操作框、編號底色與游標沿用紅色 #D64545，不得套用文件主色。既有文件或指定版型有配色要求時記錄差異。

兩版使用同一套文字規則與 [DOCX 建置器](scripts/build_docx.py)。各自安裝即可使用。含圖步驟分別撰寫操作文字和圖說。舊稿只填 `caption` 時，修訂前先將操作改放 `action`。比較兩種驗證方式時，先依完整版規範確認一份文稿、圖說、隱碼圖及版面，建置一次並記錄 DOCX 的 SHA-256。兩版對這份檔案分別驗證，不改稿或重建第二份。共同的文字判讀只做一次，逐版保留各自的驗證證據。若改稿，重新建置並同步更新兩版受影響的檢查。單獨使用輕量版時仍依本版流程，不需要完整版或渲染器。

文件版本、日期與本次修改內容只列在「更新紀錄」。每次修訂在同一張表新增一列，保留既有歷史。建置清單以 `updateLog` 為準，舊清單的 `revision` 不另輸出。

## 產製路由與必要 gate

依序完成「範圍盤點與最小代表案例矩陣骨架 → 一張代表圖端到端實測與嵌入可讀性 → 小批次證據與隱碼 → 建置前完成語意 inventory 核對 → 文件建置 → renderer／完整版面 QA → 獨立交付審核」。每一關留下可追溯結果；各模型可調整內容分段與版面細節，但不能跳過證據、隱碼、渲染或審核關卡。以下 refs 依階段必讀，不得只讀最新 review 訊息或只按關鍵字挑選：

整改也依此順序推進：每輪先判斷下一步是否能實質提高讀者完成主要流程的可用性；原始證據、隱碼或標註存在阻擋項時，不得進入文件建置／渲染。只讓受影響依賴失效並重做；未變且 hash／依賴可驗證的資產可承接既有語意結果。保留最近可用基底；連續同類返工沒有有效改善時停止相同策略，改做最小局部修復、依使用者已明示的範圍縮限，或如實回報阻擋，不得無限重建或把有阻擋的成品當成 pass。

- **取證前**閱讀 [references/screenshot-completeness-workflow.md](references/screenshot-completeness-workflow.md)、[references/screenshot-redaction-policy.md](references/screenshot-redaction-policy.md)、[references/screenshot-manifest.md](references/screenshot-manifest.md) 與 [references/incremental-qa-workflow.md](references/incremental-qa-workflow.md)。先依功能 → 主／子配置區 → 造成獨特操作的條件狀態建立盤點與最小代表案例矩陣；共用流程只解說一次，差異以表格記錄。實際系統截圖是預設；示意／重繪 UI 只有在使用者明示時才可使用。身分 ID、地址、保單號、帳單號、合約號等預設遮蔽；金額預設保留。
- **開始排版／build 前**閱讀 [references/default-document-layout.md](references/default-document-layout.md) 與 [references/visual-consistency-standard.md](references/visual-consistency-standard.md)。plugin 規範決定文件結構；參照文件只提供可重用的視覺標準。表格以容器可用內容區為基準置中，寬高可依內容調整。
- **標註、renderer QA 前**閱讀 [references/render-and-annotation-qa.md](references/render-and-annotation-qa.md) 與 [references/safe-word-render-policy.md](references/safe-word-render-policy.md)。
- **準備交付／review 前**閱讀 [references/independent-delivery-review.md](references/independent-delivery-review.md)。第二輪以既有通過 review 或使用者明確接受的範圍／限制為基準；保持整份版面檢查，只有 hash 與依賴均可驗證且未變的內容才可承接語意 review。reviewer 直接讀取需求、成品與原始證據，不採信 builder 的 `verified`；無獨立 reviewer 時明確標記 `independent review pending`，可繼續其他工作，檔名、資料夾或交付對話只能將產物標示 `draft`。

本技能每次交付都必須讀 [references/acceptance-rule-catalog.json](references/acceptance-rule-catalog.json)，並在最終 review artifact 的 `acceptance.items` 逐項回報 `id`、`applicable`、`status`、`reason`、`evidence` 與實際輸出 `actual_artifacts`。catalog 的每個 `required: true` row 都要出現一次；`always` row 不得改成不適用，`conditional` row 只有明示 scope 例外才可用 `na`／`not_applicable`。它把適用規範分成原子項目，四類既有 checks 仍只作摘要；每個適用項目的 reason 或支援欄位要寫明 target scope、location 與 rationale；evidence 必須回指 `reviewed_files` 並能定位最終 DOCX、所有最終渲染頁面、嵌圖或外部 QA。來源規範本身不能代替最終輸出證據；缺項、重複、無法檢視、pending／blocked 或 hash 不符不得宣稱 pass。

擷取前必讀 [references/screenshot-completeness-workflow.md](references/screenshot-completeness-workflow.md)：先跑通完整頁面擷取、隱碼、紅框／編號、嵌入及渲染，再依 [references/incremental-qa-workflow.md](references/incremental-qa-workflow.md) 由一張代表圖校準實際嵌入可讀性後按畫面與狀態小批次製作。完整頁面是主圖，局部放大只能補充；依代表案例矩陣逐項驗收，不能以草稿或少量補圖結束尚可繼續的工作。

每張圖片的 raw／redacted／annotated 路徑、source SHA、capture state、座標與狀態，統一依 [references/screenshot-manifest.md](references/screenshot-manifest.md) 保存。使用者在目前任務已接受預設或明示略過範圍確認時，沿用該確認，不重複詢問同一授權。

QA record 同時記錄本次使用的 `ui-ops-manual` 版次（目前基礎版次為 `0.7.0`；本機安裝若有 build suffix，以 plugin manifest 完整版本為準）、實際讀過的相對 reference 路徑與適用 schema 版次；依 [references/incremental-qa-workflow.md](references/incremental-qa-workflow.md) 維護唯一累積 finding ledger、案例矩陣、唯一 inventory、資產凍結／checkpoint 與失效依賴，並分開記錄各 QA phase 的 active／等待時間與返工原因。並行區段只計一次共享 wall time，不把等待重複加到工作時間；這些是觀測紀錄，不是硬性時間配額。每次 review 都保留前一輪未解缺陷清單，將新 findings 合併追蹤，優先修正阻擋項並記錄修正證據；不影響主要流程的措辭精緻度、次要欄位深度或輕微美觀可附 reason／evidence 記為 accepted limitation，不反覆退回，不能只以最後一則訊息取代歷史缺陷。

## 新任務第一輪回覆（強制）

對**每一個新建或修訂** UI 操作說明書的任務，無論使用者資訊看似是否完整，第一輪回覆都**必須先**輸出下列「預設範圍確認」表單，並明確要求使用者確認或改寫。不可只在資訊不足時才詢問；不可先開始擷取、登入、寫入系統或建立交付檔。

只有使用者在**目前任務**明確接受既有預設（例如表示「都用預設配置」）且已提供必要的目標畫面與交付資訊時，才可略過表單；仍須回覆已採用的預設範圍。缺少必要目標或交付資訊時，仍須只詢問缺少的項目。

### 預設範圍確認（首次回覆的固定格式）

先輸出以下內容。使用者可修改、新增或移除任一項：

> **預設範圍確認**
>
> 1. 是否願意提供**前端 repository**（可選）？請提供 URL／本機路徑及 branch、tag 或 commit；若不提供，將僅以實機 UI 取證。
> 2. 是否願意提供**後端 repository**（可選）？請提供 URL／本機路徑及 branch、tag 或 commit；若不提供，將不做後端版本推論。
> 3. **目標畫面**：請提供 URL／路徑清單或上傳清單；不自行猜測畫面範圍。
> 4. **交付**：請確認文件名稱、初始版本與交付資料夾。
> 5. **截圖與操作流程**：每個畫面預設包含側邊欄入口與到達路徑、主要操作流程、如何操作介面，以及介面選項說明。
> 6. **UI 說明**：預設說明每個可互動的欄位、icon、按鈕與可見狀態；每個填入欄位附欄位定義、是否必填與已查證的參數限制。
> 7. **互動標註**：每個明確點擊或輸入動作，預設以紅色方框和編號標示，必要時加游標 icon 指向目標。
> 8. **成功影響與驗證**：預設說明資料異動後的影響與檢核方式；若有 `word-render`，採用 Word-first 渲染驗證。
> 請回覆「接受預設」或逐項告訴我修改內容。

使用 `request_user_input`（可用時）或簡短自由文字提問取得確認；不得把第 1、2 項隱藏在未說明用途的選項中。即使使用者已提供部分資訊，也要在表單中回填已知內容並讓使用者確認其餘預設。

## 初始化必問

首次表單中必須逐字主動詢問「是否願意提供**前端 repository**？」與「是否願意提供**後端 repository**？」；兩者均為**可選**，不提供不阻礙以實機 UI 製作手冊。

- 前端 repository／tag：用來找出新增或修改畫面、路由和互動規則，提出候選畫面後請使用者確認。
- 後端 repository／tag：用來確認資料儲存、成功後影響、鎖定條件與錯誤回饋；不得用後端名稱推測不存在的 UI。
- 只提供其中一方時，僅將它當作可驗證證據；未提供時省略對應版本推論。

## 預設範圍確認

在擷取畫面或撰寫前，依「新任務第一輪回覆」輸出固定表單，並用下列預設項目讓使用者確認、增列、移除或修改。未取得確認時，不開始產製。

| 項目 | 預設 | 需要確認的資訊 |
| --- | --- | --- |
| 前端 repository | 可選 | 是否願意提供 URL／本機路徑與 branch、tag 或 commit？ |
| 後端 repository | 可選 | 是否願意提供 URL／本機路徑與 branch、tag 或 commit？ |
| 目標畫面 | 必要 | 請提供**目標畫面 URL／路徑清單**，或**上傳清單**。未提供時先索取，勿自行猜測。 |
| 截圖 | 啟用 | 每個畫面含側邊欄入口、主要**操作流程**與**介面選項說明**。 |
| UI 覆蓋 | 啟用 | 說明**所有可互動**欄位、icon、按鈕與可見狀態；填入欄位附欄位定義、是否必填、已查證的參數限制。 |
| 標註 | 啟用 | 點擊或輸入處以**紅色方框**和編號標示；必要時加游標 icon。 |
| 成功影響 | 啟用 | 每一項會改變資料的操作，均說明**修改成功後的影響**與檢核方式。 |
| 交付 | 必要 | 文件名稱、初始版本與**交付資料夾**。未提供時詢問，勿將檔案寫到未授權位置。 |
| 渲染驗證 | 啟用 | 若已安裝 `word-render`，依其 Word-first 流程渲染並逐頁檢視。 |

同時確認登入／測試資料的授權範圍。只用於取證；遮蔽密碼、權杖、個資與不應外流的業務資料。遇到會寫入、送出、刪除或觸發排程的 UI 動作，先取得當下確認。

## 代表頁與完稿

先定字型與版型，再以第一張真實、已隱碼標註的主圖製作校樣。依 [代表頁校準](references/cjk-render-preflight.md) 一次驗證正文、表格、主圖及圖說。通過後才批量製作。一般首版只需校樣及完稿各一次匯出。例外依實際變更判斷，不以次數認定合格。

## 初始化：安全 Word renderer 政策（僅本技能）

完成範圍確認後、製作代表頁前，必須閱讀 [references/safe-word-render-policy.md](references/safe-word-render-policy.md)。此政策只作用於本機目前使用者的 `ui-ops-manual` 任務；不改變使用者直接呼叫 `word-render` 或其他技能時的 fallback 行為。

- Windows 和 macOS 預設先用 Word。無法完成時自動使用 Documents／LibreOffice，並記錄原因。明示只用 Word 或已記住 `deny` 時停止備援。使用者指定 LibreOffice 時完全略過 Word，若與 `deny` 衝突先釐清。
- 用 `scripts/render_policy.py render` 串接新版 Word Render。字型、代表圖、成品與修訂共用同一個 `--session-dir`，個別輸出目錄分開。拒絕授權後，同一任務不再喚起 Word。新任務重新判斷。
- 請求重設 UI 驗證政策時只清除此技能的偏好。工具偏好與系統授權各自獨立。


## 取得目標與版本依據

1. 以使用者提供的 URL／清單為準。若沒有清單，先請使用者提供，不以選單名稱推測範圍。
2. 若提供**前端 repository 或 tag**，閱讀變更與路由／頁面元件，找出可能的**前端新增／修改畫面**；提出候選 URL／畫面清單並**請使用者確認**後才納入手冊。若另提供後端 repository 或 tag，僅用其確認資料異動與下游影響。
3. 若只提供 repository，詢問比較基準；若只提供 tag，確認可用的來源與比較對象。將版本、日期、commit 或 release note 僅寫入可驗證的事實。
4. **不提供 repository 或 tag**時，照樣以 UI 實機取證製作手冊，但**省略版本依據**章節與任何版本推論。

不要採用任何特定專案的 release 工作流；這是通用技能。

## 開工盤點與建置前唯一來源

在第一張截圖前，先在同一份 QA record 建立範圍盤點／代表案例矩陣、建置前語意 inventory 與資產台帳三個相互連結的骨架；它們是工作唯一來源，不另造重複的審核關卡。矩陣與 inventory 可先有候選列和 `unknown` 狀態，隨實機取證回填 `captureState`／來源；呼叫 builder 前才完成必要的控制項類型、必填、值來源與作用條件核對。矩陣每列至少包含：`featureId`、主功能、主配置區、子配置區、會造成獨特操作的條件／狀態、最小代表案例、來源證據與狀態。由實機 UI 確認目前可見與可操作的內容；提供的前端原始碼只能協助找候選路由、元件與條件，本機程式碼不是部署事實，若與實機不一致就記為 `待確認`，不可自行推論。

用矩陣選出能覆蓋每個獨特控制項、條件狀態、成功／失敗結果的最小案例集合。共用流程只在一個章節解說一次；其他配置用差異表說明實際不同的欄位、條件或結果，只有狀態、權限、資料或操作結果真的不同才新增主圖。資料筆數、頁數、圖片張數或「每種類型一張」都不是完成標準，也不是重複拍攝同一頁的理由。

最小案例只能合併實機已證明相同的重複流程；選案前先從實機導覽、主配置頁與可到達的子 Tab／設定清單列出候選項目，再決定哪些流程共用。主要主／子配置區缺少畫面、控制項或操作證據就是缺件，不能自行標為 `accepted limitation`。

在呼叫 builder 前，從已確認的實機與提供來源建立同一份欄位／控制項 inventory，後續覆蓋表、步驟、欄位表與 caption 都只引用它。每項至少記錄：控制項名稱、控制項類型、必填狀態、值來源、作用／顯示條件、操作結果、`captureState.id`／來源與信心狀態；控制項類型、必填、值來源或條件無法確認時明寫 `待確認`／`unknown`，不可用泛用模板補齊。建置後若 inventory 改變，只使其受影響章節、圖片與渲染／review 證據失效。

## 擷取與說明

每個目標功能依代表案例矩陣建立覆蓋清單，再寫入文件。對每個互動元素記錄：名稱／icon、控制項類型、用途、觸發結果、顯示或可用條件、欄位定義、是否必填、值來源、格式與參數限制、錯誤或成功回饋。共用步驟不要在每種配置重複撰寫；差異回指同一份 inventory 與差異表。無法從 UI 或來源確認時，只在 QA 盤點標為「待確認」，不要捏造限制。

呼叫 builder 前，逐項以唯一 inventory、實際畫面的 `captureState.id` 和 manifest `source` 對照盤點可互動欄位、表頭、必填標記與可見選項。每個 `captureState` 都要核對當下實際可見視窗、載入完成／資料狀態與目標控制項；尚未開啟的表單不能標成表單，短暫的 loading 空清單也不能直接判為無資料。每欄用途要按畫面具體描述，不能用同一句泛用模板代替；未在證據中觀察到的欄位不得為湊完整度新增；必填狀態無法確認時在 QA 記為「待確認」，補查前不預設為否。

每個操作流程使用下列順序：

1. 側邊欄／導覽入口截圖和到達路徑。
2. 操作前置條件與可修改／鎖定條件。
3. 完整頁面的主畫面操作截圖（長頁依完整性規格擷取），在操作區加紅框與編號，按實際順序列步驟；局部圖只能補充。
4. 填寫或選擇欄位的說明表。
5. 依實際動作說明成功、失敗或取消後的結果，發生修改時說明影響。
6. 交代從哪個欄位確認結果。可併入步驟或欄位表，不強加「操作後檢核」標籤。

**各操作小節獨立**使用真正的 Word 編號清單，並從**步驟 1**開始；不要讓新章節延續成「步驟 25」。圖說的紅框編號要與同張圖的標註一致，同一張圖不可重複，且必須與目前 annotated manifest 的 id 一一對齊；不要把圖號當成操作步驟號。

先依 [references/screenshot-redaction-policy.md](references/screenshot-redaction-policy.md) 判定來源與隱碼範圍，再取原始證據並產生 redacted／標註副本。操作截圖預設保留實際系統畫面；除非使用者明示，不得用重繪或生成 UI 取代它。身分 ID、地址、保單號、帳單號、合約號等識別資訊精準遮蔽，金額依預設保留。每個需互動的紅框應緊貼目標控制項，不遮蔽文字；圖說寫明紅框編號、控制項名稱與用途。若同一畫面有多個動作，拆成可讀的完整頁面操作圖，分別標示當步操作區；不得以局部裁切取代完整主圖。

若 CUA screenshot 契約回傳 `Uint8Array`，可在同一 Node runtime 以 `fs/promises.writeFile` 保存到受限 QA 路徑後計算 hash；不可杜撰 API、把瀏覽器替代控制當成保存限制，或用生成 UI 取代實機來源。工具契約允許時，優先以該次 capture 的 DOM element／文字 `Range.getBoundingClientRect()` 取得實際 bbox；DOM 不可用時不可猜測座標，也不可跨圖沿用固定 y range。

新 DOM 標註流程要在同一 `captureState` 保存 viewport／clip、PNG 實際尺寸、transform、capture id／raw hash 與 source bbox，呼叫既有 `transform_css_viewport_bbox` 產生候選框，並以 `--require-coordinate-provenance` 執行 manifest validator。這個 calibrated 機械結果不等於 visual pass；框線與隱碼仍維持 `pending`，直到 100% 直接檢視，且實際 bbox 不符重算結果時要先修正 mapping 或重新擷取，不能只改 status。無法證明 viewport／clip 映射、full-page 重排、舊 hash 或未知來源時停止並記錄 blocked，不猜 offset。

對任何紅框或游標標註，先閱讀 [references/render-and-annotation-qa.md](references/render-and-annotation-qa.md)。以 manifest 管理每個控制項、redaction 和 caption；在 DOCX 建置前完成標註語意檢核。不要把 Word 的最終渲染當成紅框位置正確的證明。

## 操作圖表（條件式）

只有使用者**明確要求**流程圖、關係圖、架構圖、狀態圖或泳道圖等非截圖圖表時，才呼叫共用技能 `$ui-diagrams`；由該技能處理圖表的就緒檢查與後續交接。本技能不自行重複 draw.io 的圖表生成。

截圖、紅框、游標等畫面證據與互動標註，仍依本 UI 操作說明書流程處理，**不呼叫 $ui-diagrams**。

若 `$ui-diagrams` 回報婉拒或無法使用，只停止圖表分支，繼續沒有該圖表的手冊工作流程；僅在對話中向使用者回報此限制，**不得寫入 DOCX**。

## 文件結構與版面

製作 DOCX 時使用 `documents` 技能，預設以本版 `scripts/build_docx.py` 建置。含圖步驟的 `action` 寫操作，`caption` 寫圖說。既有範本需保留原有格式時沿用相同文字規範。開始排版前閱讀 [references/default-document-layout.md](references/default-document-layout.md) 與 [references/visual-consistency-standard.md](references/visual-consistency-standard.md)。plugin 規範決定文件結構；預設基線或既有參照文件只提供可重用的視覺標準，不攜帶任何特定系統名稱、畫面或資料。

開始呼叫 builder 前，先依 default-document-layout 核對實際 builder 配置（頁面與 margin、容器可用寬、表格寬度／欄寬、真正 Word 編號與 renderer）；把與 defaults 的偏離記入同一份 QA record，未核對不得進入批量建置。依 [references/incremental-qa-workflow.md](references/incremental-qa-workflow.md) 使用同一個已受檢查 builder 套用各章格式，不逐章手寫不同格式。

若本次接受 plugin 預設且沒有自訂版型，執行 `audit_delivery.py` 時加上 `--require-default-layout`，核對第一張資料表的 `版本`／`日期`／`更新內容` 三欄，並攔截重複的版本表；它只回報機械 failure code，不證明完整格式或內容語意。只有使用者明示自訂並改變更新紀錄位置或表頭時才省略 flag，並在 QA record 記錄理由。flag 只跳過前置的單格表格且該表格內確實有巢狀表格；沒有巢狀表格的單格首表仍是候選表並明確失敗，不猜測其用途。

文件順序預設如下；使用者在範圍確認中明示調整時依確認結果執行：

1. 標題區塊：標題、副標題、適用畫面。
2. **更新紀錄**：標題區塊正下方的單一表格，集中列出所有版本；不要將更新紀錄散落在各章。
3. 版本依據：僅在有可驗證 repository／tag／release 資訊時出現。
4. 使用提醒與共通操作規則。
5. 一個目標功能一章：入口、前置條件、操作流程、UI 說明、成功影響、檢核。

既有 DOCX 修訂必須先建立新版本副本；保留前版和不在範圍內的內容。沿用既有視覺版面，除非使用者要求改版；章節順序與必要內容仍依目前 plugin 規範，不能因參照文件的舊結構而改變。

使用者要求**修正預設**（範圍、章節、截圖規格、版面或基線）時，先在任務工作區以目前基線**建立副本**並命名為可追溯的**新版本**，記錄基線版本與偏離項目。使用者個案的副本**不覆寫**已安裝的預設基線；只有使用者明確要求更新共用基線時，才另行建立新的基線版本。

## 文件驗證與交付

1. 先依 screenshot-completeness-workflow 的覆蓋表逐項比對已確認範圍、完整頁面主圖、必要操作／狀態與最終文件位置；每張新建或受影響圖片在 DOCX 建置前執行：`<bundled-python> "<skill>/scripts/validate_screenshot_manifest.py" --manifest "<qa>/one.json" --base-dir ".." --output "<qa>/one-manifest-validation.json" --verify-annotation-output`。新 DOM 標註另加 `--require-coordinate-provenance`。未變且 asset ledger 的 manifest／source hash／依賴可驗證時，可引用既有機械結果，但不能把它當成像素或語意 pass。含截圖的 build 後既有 audit 要以同一 QA record 的 `assetLedger` 凍結資料導出 `--image-evidence` 清單，並讀取報告的 `mechanical_status`／`image_evidence.status`；不能只看 audit exit code。再檢查章節、圖說、紅框標註、每章編號重設、欄位表及更新紀錄。缺圖返回取證補齊，不以少量示例或 draft 當成完成。
2. 依 [references/screenshot-redaction-policy.md](references/screenshot-redaction-policy.md) 檢查來源分類、預設敏感值遮蔽、金額處理、redacted／annotated 圖片與媒體清理；原始圖與敏感原值不得進入交付品。validator 的 `geometry_status`／`manifest_status` 只代表 hash、尺寸、bbox 與明示狀態，不能代替逐張圖片檢視或 independent review。
3. 檢查所有資料變更操作都有成功影響、鎖定條件、失敗／取消行為與操作後檢核。
4. 依 [references/default-document-layout.md](references/default-document-layout.md) 先執行 `audit_delivery.py`。結構失敗、圖片佐證缺失或檔案雜湊不符先修正。待目視確認的項目列入後續檢查。
5. 依 [references/render-and-annotation-qa.md](references/render-and-annotation-qa.md) 和 [references/safe-word-render-policy.md](references/safe-word-render-policy.md) 傳入本次文件的 `--structure-report`，渲染後逐頁檢視，回報**最終實際 renderer**。若工具中途切換，須用最終工具重新驗證 CJK 字型和代表圖。
6. 兩條路徑皆失敗或嚴格政策禁止備援時，保留結構檢查與失敗原因。**不得宣稱已完成渲染驗證**。
7. 依 [references/independent-delivery-review.md](references/independent-delivery-review.md) 執行獨立交付審核。reviewer 直接讀取需求、最終 DOCX／頁面、redacted 圖片與受限原始證據；不採信 builder 的 `verified`。依固定 review artifact schema 保存 artifact sha256、builder／reviewer id、reviewed files 與四類 checks；任何 `fail` 或未解阻擋項為 `overall: fail`，證據不足或無 reviewer 為 `overall: blocked`，非阻擋 limitation 可在 reason／evidence 中記錄並保留 `overall: pass`。
8. 無獨立 reviewer 時，在對話和外部審核紀錄明確標示 `independent review pending`；應持續完成所有不依賴 reviewer 的已授權工作，若交付目前產物則在檔名、資料夾或交付對話清楚標示 `draft`，不得宣稱審核通過。review environment、工具可用性、權限失敗與 fallback **不得寫入 DOCX**；交付文件只保留使用者確認的操作內容。
9. 交付前確認新檔版本、檔名、目標資料夾和副本未覆寫來源；回報代表性變更、驗證結果與未解限制。

## 常見錯誤

| 情況 | 正確處理 |
| --- | --- |
| 未提供目標畫面 | 先索取 URL／路徑清單或上傳清單。 |
| repository/tag 有變更但未列出畫面 | 從前端差異提出候選清單，再由使用者確認。 |
| 畫面找不到欄位限制 | 只在 QA 盤點記為待確認。手冊寫已確認的輸入方式，缺少必要條件時補查或保留待審。 |
| 成功儲存後就結束 | 加入資料、下游流程、鎖定規則與回查步驟。 |
| Word 受限 | 記錄實際錯誤，依政策轉用 LibreOffice 或停止。不反覆要求授權，也不把存取被拒記成未安裝。 |
| 紅框在渲染後跑版 | 先在原始／redacted PNG 與標註 PNG 做 100% 語意檢核；DOCX 渲染只驗證版面與縮放，完成後仍須獨立 reviewer 審核。 |
| 新章步驟續號 | 為每個操作小節建立獨立編號定義，從 1 起算。 |
| 更新紀錄插在章節末 | 維持標題區塊正下方的單一表格。 |
