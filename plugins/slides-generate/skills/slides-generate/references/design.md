# 風格與操作偏好

## 同一套設計裡的三種配色

1. 頁面用主題的底色、文字與分隔線，決定閱讀順序。強調色優先留給本頁要辨認的關係或結果。
2. 操作區以選取記號、文字與顏色表達可用操作和目前狀態。保留警告與錯誤的辨識度，未選取的路徑仍能讀出條件與去向。
3. 自製插圖可加輔助色。依物件外觀、類別和背景選擇輪廓與填色，同一物件跨頁保持一致。先看整頁能否分清物件與操作，再微調個別圖形。品牌指定與原圖保真要求優先。

自製圖解先參照當前主題的設計文字稿，大面積底色優先用該主題的淺色。長時間閱讀的靜態區先用對齊、細線、淺底和字重區分層次，鮮色留給小圖形、必要標記及當前操作。自製 SVG 也要看整頁的色塊占比，尤其是標頭和結果底板。若結果只靠整塊飽和底色凸顯，試改成淺底、深色數值和一處局部強調。保留狀態語意與品牌色，不對所有色票套用同一飽和度上限。

設計文字稿要交代靜態區、互動區與插圖各怎麼處理，另說明暗底如何讓次要資訊退後。外部插圖、品牌、照片與系統畫面保持原色。對可編輯的自製圖，先辨認哪些標籤、輪廓或連線直接落在投影片的底色上，哪些有自己的底色。相同色碼在不同物件上可能有不同用途。按[自製 SVG 主題版本](artwork.md)保留原尺寸和語意，依[圖文共用留白](readability.md#圖文共用留白)複驗標題和導句。

## 個人偏好

只試播空白模板或明確套用播放設定檔時，改依[空白試播與播放設定](trial.md)操作，產製器不會拿個人檔覆蓋播放設定。

製作新簡報時依[啟動結果](trial.md#啟動結果)決定是否開啟設定頁。需要核對個人偏好時才執行 `python -B -X utf8 scripts/preferences.py show`。只修講稿時略過。Markdown 僅沿用輸出位置。不要把自訂圖片編碼貼進對話。

首次開啟設定頁時，左側說明這一頁的用途、常用指令與保存方式。回訪可按「說明與常用指令」。第一次明示略過設定且未指定外觀時，使用 `--themes folio`，預設投影、閱讀倍率 125%。已有設定或匯入完成的設定時，沿用選擇。

「記住這份設定」「以後都用」等明確要求才可[儲存播放設定](trial.md)。單次試播、匯出和換色均不寫入個人檔。既有檔案缺少 `first_run` 時視為已使用過，保留原有主題切換方式。

新版仍用 pulse 指向暖石灰銅橙，舊偏好無須更名。若明確傳入舊版品牌配色，尊重外部色票。依[設定轉換規則](trial.md#讀取既有設定)移除舊偏好的 `preview`。初次說明由 `first_run` 控制。實稿單頁試排仍可用 `build.py --preview 頁碼`。

## 匯出風格

執行 `python -B -X utf8 scripts/design.py --out <新目錄>` 匯出所有主題，或加 `--theme pulse` 只匯出暖石灰銅橙。可加 `--config` 提供外部配置。此步驟只輸出設計文字與配置，不讀取業務內容或個人檔。實稿的插圖換色及重繪版本依[圖片規範](output.md)處理。

## 選色及風格文字稿

| 選項 | 適合場合 | 主要手法 |
| --- | --- | --- |
| A 藍墨朱橙 folio | 操作說明與會議，預設主題 | 全稿暖白，選取步驟用淡藍底和深藍字，等待用淡麥色。 |
| B 金黃炭黑 poster | 短場發表 | 柔金封面配炭黑粗標，內頁和表格用奶油白，自製圖解的標頭和大面積資訊區可用淺金底（#F5E7BF），等待用琥珀色。 |
| C 松綠淡杏 grove | 交接與長篇閱讀 | 米杏封面搭葉片，內頁用灰綠白，等待用灰杏色。 |
| D 暖石灰銅橙 pulse | 操作與資料核對 | 封面及內頁共用暖石灰 #CDC9C3，深棕內文，明體標題，銅橙與米杏色雙曲線。 |

原有 paper、night、tea 仍可從主題選單使用。參考案例包含 [MIT Technology Review](https://www.pentagram.com/work/mit-technology-review) 的編排、[Tribeca 廣告](https://www.pentagram.com/work/tribeca-festival-2023) 的色組、[Re-Source 展覽](https://www.pentagram.com/work/re-source) 的系列平面，以及 [COLLINS 的 Spotify 設計](https://wearecollins.com/case-studies/spotify/) 的雙色手法。色碼與構圖由本套件另行設計。

用[配色表](../assets/themes.json)與[風格說明](../assets/style-notes.json)產生 `styles/<主題>/design.md` 及 `style.json`。文字稿描述場合、配色角色、字體、比例、圖形、選取與禁忌，可交給其他模型或工具。精確重現本版 HTML 配置要同時提供配色檔及相容模板。跨平台或換字型要複驗換行及投影，不能只憑文字稿承諾畫面完全相同。

## 誰保存什麼

- `style.json` 是可隨專案攜帶的設計。用 `--config` 指定，未指定時讀取環境變數 `SLIDES_GENERATE_CONFIG` 的路徑。主題優先順序為本次 `--theme`、配色檔的 `default`、偏好主題、內建 folio。只改色票的外部檔不搶走已選主題。特定專案主題若不在內建列表，要一併提供外部檔案，不能單靠偏好中的名稱。
- [個人偏好範例](../assets/preferences.example.json)使用格式 4。輸出資料夾依[輸出位置](output.md#輸出位置)決定。工具標記 `plugin_version` 與已確認的 `settings_revision`。投影用 projection，閱讀用 reading。size 為閱讀倍率 100、125、150、175 或 200，預設 125。即使從投影開始，也保留切換閱讀時的倍率。單次改動用 `--theme`、`--mode`、`--size`。
- Codex 的個人檔位於 `$CODEX_HOME/slides-generate/`，未指定時使用 `~/.codex/slides-generate/`。若已有 `preferences-v2.json` 優先使用該檔，否則使用 `preferences.json`。格式以檔內的 `version` 為準。Claude 的位置依[啟動設定](../SKILL.md#啟動設定與選版)決定。指定 `--profile` 時只用指定檔，重設也只移除選定檔。切勿把個人圖示、設定檔或客戶資料放入外掛套件。
- 先核對所選主題能在本次配置中使用。只在明確長期選擇時，依現有值與指定欄位準備 JSON。助手代建的來源檔放在這次工作專用的暫存目錄，回讀成功後只清理自己建立的暫存副本，保留使用者匯出檔。首次記錄用 save，明確變更才附 --replace，僅在明確要求清除時用 reset。用 show 回讀比對，核對未指定欄位仍是原值。

```text
python -B -X utf8 scripts/preferences.py save --from <已確認的設定檔>
python -B -X utf8 scripts/preferences.py save --from <已確認的設定檔> --replace
python -B -X utf8 scripts/preferences.py reset --confirm
python -B -X utf8 scripts/preferences.py show
```

測試時用 `scripts/preferences.py --profile <隔離檔> show`，儲存與重設同樣在子命令前指定路徑。build.py 也接受 `--profile`。遇到唯讀、格式錯誤、主題缺失或工具無法使用時保留原檔，告知未能沿用或記住的欄位。經使用者指定，可用 `--no-profile` 做單次產出，外部配色檔仍有效。缺 Python 時可依文字稿與版面規範製作可行的實稿，說明未經內建工具驗證，不假稱已保存。
