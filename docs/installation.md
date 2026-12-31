# 安裝與更新 Derick's Skills

[回到外掛選用表](../README.md#選擇哪一個-plugin) · [下載 Word 安裝指南](Dericks-Skills-安裝方式.docx)

同一個 GitHub 專案提供兩個市集。Codex 使用 `codex-skills`，Claude 使用 `derick-skills`。每個平台只需加入市集一次，之後安裝需要的外掛即可。

- [Codex 圖形介面](#codex-圖形介面)及 [Codex CLI](#codex-cli)
- [Claude 網頁版與桌面版](#claude-網頁版與桌面版)及 [Claude Code](#claude-code)
- [本機安裝](#本機安裝)及[常見問題](#常見問題)

## Codex 圖形介面

1. 在 Codex 工作區開啟「外掛程式」。若已看到 Derick's Skills，請跳到第 3 步。
2. 按「新增」→「新增市集」，貼上 `https://github.com/f00215a5/codex-skills.git`。
3. 在 Derick's Skills 選擇需要的外掛，按「安裝」並確認已啟用。
4. 開啟新任務。若已安裝簡報外掛，可輸入 `$slides-generate 我要試播空白模板`。

![Codex 外掛程式畫面，紅框依序標出「新增」與「新增市集」](images/chatgpt-app-add-marketplace-annotated.png)

若介面沒有「新增市集」，可改用 Codex CLI。選單位置可能隨版本而異。

## Codex CLI

### 加入市集

```sh
codex plugin marketplace add https://github.com/f00215a5/codex-skills.git
```

### 選擇外掛

每一行安裝一個外掛。請只執行需要的行。

```sh
codex plugin add slides-generate@codex-skills
codex plugin add ui-ops-manual-lite@codex-skills
codex plugin add ui-ops-manual@codex-skills
codex plugin add word-render@codex-skills
codex plugin add ui-diagrams@codex-skills
codex plugin add mantis-excel-update@codex-skills
codex plugin add derick-skill-maintenance@codex-skills
```

### 確認與更新

執行 `codex plugin list --marketplace codex-skills`，核對外掛狀態為 `installed, enabled` 和目前版本。安裝或更新後開啟新任務。

從 GitHub 加入的市集，先更新清單，再重新安裝要更新的外掛。以下以簡報為例。

```sh
codex plugin marketplace upgrade codex-skills
codex plugin add slides-generate@codex-skills
codex plugin list --marketplace codex-skills
```

若原先使用 `word-render@personal`，請先核對新版，再依[Word Render 指南](plugins/word-render.md#切換安裝來源)切換來源。

## Claude 網頁版與桌面版

1. 開啟 Plugins。若側欄顯示 Customize，先進入 Customize → Plugins。在 Cowork 可從相同的外掛選單操作。
2. 選擇 Add → Add marketplace → Add from a repository，輸入 `f00215a5/codex-skills`。
3. 選擇「互動簡報與講稿」或「UI 操作說明書（輕量版）」並加入。若有組織限制，請確認管理員允許加入這個來源。
4. 在對話輸入 `/` 選取技能。安裝簡報可試「我要試播空白模板」，安裝手冊可試「請先確認訂單查詢手冊的範圍」。

若已取得個別外掛的 ZIP，可在 Plugins 選擇 Add → Upload plugin，逐一上傳。請使用單一外掛的安裝包，整個 GitHub 專案的 ZIP 包含多個外掛。手動上傳的版本需自行換用新版。

## Claude Code

### 加入市集與安裝

執行第一行加入市集，接著從兩條安裝指令中選擇需要的外掛。

```sh
claude plugin marketplace add f00215a5/codex-skills
claude plugin install slides-generate@derick-skills
claude plugin install ui-ops-manual-lite@derick-skills
```

Claude Code 2.1.292 以上也能用一行指令加入來源並安裝指定外掛，例如 `claude plugin install slides-generate --marketplace f00215a5/codex-skills`。

### 確認與更新

執行 `claude plugin list`，確認版本和啟用狀態。開啟新工作階段，或在目前的 Claude Code 對話輸入 `/reload-plugins`。

更新時先重新取得市集清單，再更新個別外掛。以下以輕量版手冊為例。

```sh
claude plugin marketplace update derick-skills
claude plugin update ui-ops-manual-lite@derick-skills
claude plugin list
```

## 本機安裝

若要試用尚未發布的版本，請在含有市集檔的專案根目錄開啟終端機。以對應指令取代上面的 GitHub 加入指令，接著照常安裝外掛。

| 平台 | 根目錄中的市集檔 | 加入目前目錄 |
| --- | --- | --- |
| Codex | `.agents/plugins/marketplace.json` | `codex plugin marketplace add .` |
| Claude Code | `.claude-plugin/marketplace.json` | `claude plugin marketplace add .` |

也可將 `.` 換成加上引號的完整路徑。本機來源需要先更新專案檔案，再更新或重新安裝對應外掛。若已加入同名市集，先核對來源，避免一直讀到另一份版本。

## 常見問題

- **找不到市集或外掛**　先核對來源的市集檔，再看[外掛選用表](../README.md#選擇哪一個-plugin)。Claude 目前只提供簡報與手冊輕量版。
- **無法產檔**　確認能執行 Python 和建立檔案。手冊還需載入 `python-docx`、Pillow 並取得實際截圖。
- **無法呼叫**　確認啟用後再開新任務。Codex 的 `$技能名稱` 和 Claude Code 的 `/外掛名稱:技能名稱` 寫法不同，請用各外掛說明中的範例。

官方說明可參閱 [Codex 外掛](https://developers.openai.com/codex/plugins/)、[Claude 外掛](https://support.claude.com/en/articles/13837440-use-plugins-in-claude)及 [Claude Code 安裝與更新](https://code.claude.com/docs/en/plugins/install)。
