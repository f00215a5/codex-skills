# Derick's Skills

Codex 市集提供 7 個外掛，Claude 市集提供其中 2 個。先從下表找到需要的外掛，點選名稱可查看準備資料、使用範例和交付內容。

## 選擇哪一個 Plugin

| 外掛與使用說明 | 用途與交付內容 | Codex | Claude |
| --- | --- | :---: | :---: |
| [互動簡報與講稿](docs/plugins/slides-generate.md)<br>`slides-generate` | 從程式碼或系統畫面整理操作流程，製作可離線播放的互動式 HTML 簡報，並附逐頁講稿。 | 可安裝 | 可安裝 |
| [UI 操作說明書（輕量版）](docs/plugins/ui-ops-manual-lite.md)<br>`ui-ops-manual-lite` | 用實際截圖、紅框編號、操作步驟和欄位說明製作 DOCX 手冊，核對圖文與文件結構。無需 Word 或 LibreOffice。 | 可安裝 | 可安裝 |
| [UI 操作說明書（完整版）](docs/plugins/ui-ops-manual.md)<br>`ui-ops-manual` | **包含輕量版的手冊製作、內容與結構檢查**，再逐頁檢查字型、換行、表格與圖文分頁。 | 可安裝 | 未提供 |
| [Word Render](docs/plugins/word-render.md)<br>`word-render` | 用 Word 或 LibreOffice 逐頁預覽現有 DOCX，找出文字截斷、表格超出頁邊或圖說跨頁的位置。 | 可安裝 | 未提供 |
| [UI Diagrams](docs/plugins/ui-diagrams.md)<br>`ui-diagrams` | 搭配 draw.io 製作流程圖、泳道圖或狀態圖，說明操作分支與角色分工，保留可編輯的圖檔和 PNG。 | 可安裝 | 未提供 |
| [Mantis Excel 更新](docs/plugins/mantis-excel-update.md)<br>`mantis-excel-update` | 按問題單號比對 Mantis CSV 與 Excel，新增或更新問題單、統計各類狀態，保留人工備註、公式和格式。 | 可安裝 | 未提供 |
| [Derick's Skill Maintenance](docs/plugins/derick-skill-maintenance.md)<br>`derick-skill-maintenance` | 整理個人技能的分工、排除重複執行，或在分享外掛前檢查 ZIP 內容與市集相容性。 | 可安裝 | 未提供 |

表中的 Claude 包含 Claude Code，以及可加入自訂市集的網頁版、桌面版與 Cowork。簡報和手冊需要能執行 Python 及建立檔案。雲端環境若無法存取本機專案或內網，請提供可分享的檔案和畫面。

### UI 操作說明書怎麼選？

**兩版擇一安裝即可。** 以「查詢客戶」為例，兩版都會核對步驟中提到的「查詢」按鈕是否與截圖上的紅框一致。

- **輕量版**適合在 Codex 或 Claude 製作手冊、核對圖文與欄位說明，不檢查實際分頁。
- **完整版**可在 Codex 完成上述工作，再逐頁確認欄位表有沒有超出頁邊、截圖和圖說是否被拆到兩頁。

## 安裝方式

以下以「互動簡報與講稿」為例。其他外掛的安裝指令、更新方式與本機來源請看[完整安裝說明](docs/installation.md)。

### Codex

在「外掛程式」選擇「新增」→「新增市集」，貼上 `https://github.com/f00215a5/codex-skills.git`，再從 Derick's Skills 選擇外掛。也可以在終端機執行下列指令，安裝後開啟新任務。

```sh
codex plugin marketplace add https://github.com/f00215a5/codex-skills.git
codex plugin add slides-generate@codex-skills
```

### Claude

在 Plugins 選擇 Add → Add marketplace → Add from a repository，輸入 `f00215a5/codex-skills`，再加入需要的外掛。使用 Claude Code 時，可在終端機執行下列指令。

```sh
claude plugin marketplace add f00215a5/codex-skills
claude plugin install slides-generate@derick-skills
```

若 GitHub 來源尚未包含 Claude 市集，請使用[本機安裝方式](docs/installation.md#本機安裝)。

[Word 安裝指南](docs/Dericks-Skills-安裝方式.docx) · [Word 外掛使用指南](docs/Dericks-Skills-使用指南.docx) · [MIT 授權](LICENSE)
