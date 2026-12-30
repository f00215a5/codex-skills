# 風格與操作偏好

## 同一套設計裡的三種配色

1. 頁面用主題的底色、文字與分隔線，決定閱讀順序。強調色優先留給本頁要辨認的關係或結果。
2. 操作區以選取記號、文字與顏色表達可用操作和目前狀態。保留警告與錯誤的辨識度，未選取的路徑仍能讀出條件與去向。
3. 自製插圖可加輔助色。依物件外觀、類別和背景選擇輪廓與填色，同一物件跨頁保持一致。先看整頁能否分清物件與操作，再微調個別圖形。品牌指定與原圖保真要求優先。

自製圖解先參照當前主題的設計文字稿，大面積底色優先用該主題的淺色。長時間閱讀的靜態區先用對齊、細線、淺底和字重區分層次，鮮色留給小圖形、必要標記及當前操作。自製 SVG 也要看整頁的色塊占比，尤其是標頭和結果底板。若結果只靠整塊飽和底色凸顯，試改成淺底、深色數值和一處局部強調。保留狀態語意與品牌色，不對所有色票套用同一飽和度上限。

設計文字稿要交代靜態區、互動區與插圖各怎麼處理，另說明暗底如何讓次要資訊退後。切換主題時，HTML 會改用對應樣式，外部插圖保留原色。若有衝突，可在自製圖裡加一層相容的畫布或另製版本。

## 個人偏好

建立新 HTML 前先執行 `python -B -X utf8 scripts/preferences.py show`。無設定時直接從藍墨朱橙、投影、閱讀倍率 125% 開始。單次指定不寫檔。只有明確表示「記住」「以後都用」等長期選擇才儲存，保留未指定的欄位。若只改本次配色，切勿覆寫偏好。只修講稿或輸出 Markdown 時略過此步驟。

新版仍用 pulse 指向暖石灰銅橙，舊偏好無須更名。若明確傳入舊版品牌配色，尊重外部色票。既有偏好的 preview 欄位原值可保留，本版不使用它，也不因它詢問或中止製作。實稿試排使用 build.py 的 --preview 頁碼，與個人偏好無關。

## 匯出風格

執行 `python -B -X utf8 scripts/design.py --out <新目錄>` 匯出所有主題，或加 `--theme pulse` 只匯出暖石灰銅橙。可加 `--config` 提供外部配置。此步驟只輸出設計文字與配置，不讀取業務內容或個人檔。切換實際簡報主題時，獨立插圖仍沿用原色。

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
- [preferences.json 範例](../assets/preferences.example.json)使用版次 1、theme、mode、size。投影用 projection，閱讀用 reading。size 為閱讀倍率 100、125、150、175 或 200，預設 125。即使從投影開始，也保留切換閱讀時的倍率。單次改動用 `--theme`、`--mode`、`--size`。
- `$CODEX_HOME/slides-generate/preferences.json` 是本機個人檔。沒有 CODEX_HOME 才用 `~/.codex/slides-generate/preferences.json`。不寫入外掛目錄或檔案庫，不另存專案內容、講者稿、客戶資料、路徑或點擊紀錄。瀏覽器不直接寫這個檔案。對話中說明往後的偏好即可由助手代建設定，不用手動匯出。
- 先核對所選主題能在本次配置中使用。只在明確長期選擇時，依現有值與指定欄位準備 JSON。助手代建的來源檔放在這次工作專用的暫存目錄，回讀成功後只清理自己建立的暫存副本，保留使用者匯出檔。首次記錄用 save，明確變更才附 --replace，僅在明確要求清除時用 reset。用 show 回讀比對，核對未指定欄位仍是原值。

```text
python -B -X utf8 scripts/preferences.py save --from <已確認的設定檔>
python -B -X utf8 scripts/preferences.py save --from <已確認的設定檔> --replace
python -B -X utf8 scripts/preferences.py reset --confirm
python -B -X utf8 scripts/preferences.py show
```

測試時用 `scripts/preferences.py --profile <隔離檔> show`，儲存與重設同樣在子命令前指定路徑。build.py 也接受 `--profile`。遇到唯讀、格式錯誤、主題缺失或工具無法使用時保留原檔，告知未能沿用或記住的欄位。經使用者指定，可用 `--no-profile` 做單次產出，外部配色檔仍有效。缺 Python 時可依文字稿與版面規範製作可行的實稿，說明未經內建工具驗證，不假稱已保存。
