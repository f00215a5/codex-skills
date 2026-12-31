# Derick's Skill Maintenance

在 Codex 安裝一次 `derick-skill-maintenance`，即可使用兩個技能。先看工作成果要給誰用，再決定入口。

| 要處理的工作 | 使用的技能 |
| --- | --- |
| 個人技能、工作流程或多個技能重複執行 | `$skill-care` |
| 要分享的外掛、ZIP、市集相容性或發布前驗收 | `$plugin-care` |

## 初始化共用偏好

在新任務輸入 `$skill-care 初始化` 或 `$plugin-care 初始化`。確認對話習慣、開發目錄及驗收偏好後，再決定是否儲存。只想看看建議可在摘要選擇取消，未初始化也能沿用預設值。

兩個入口共用 `$CODEX_HOME/derick-skill-maintenance/profile.yaml`。若未設定 `CODEX_HOME`，根目錄為 `~/.codex`。個人設定留在本機，不放入外掛或 ZIP。驗證一般 YAML 需要 Python 3 與 PyYAML，只有 Python 3 時可使用 JSON 格式的 YAML。

## 指定工作範圍

```text
用 $skill-care 檢查我的筆記技能和共用規則是否重複執行。
先給修改範例，不改檔案。
```

```text
用 $plugin-care 檢查這個本機外掛能否打包成 ZIP 給同事。
列出已驗證項目、仍需測試的環境和比較條件，先不發布。
```

純本地驗收和 ZIP 分享可直接使用開發目錄。若要實作、提交、推送、建立 PR 或重裝，請說明要執行到哪一步。驗收時區分實測結果、建議與尚未確認的限制。

## 維護本專案的 Claude 市集

維護者更新 `.codex-plugin/plugin.json` 後，在專案根目錄執行下列指令。第一行依 Codex 索引與 `PLUGINS` 清單產生 Claude 描述檔。第二行只檢查差異，第三行執行同步測試。

```sh
python scripts/sync_marketplaces.py
python scripts/sync_marketplaces.py --check
python scripts/test_sync_marketplaces.py
```

新增 Codex 外掛不會自動加入 Claude 市集。用 `claude plugin validate --strict .` 檢查市集，再將 `.` 換成各外掛目錄逐一驗證。發布時一併納入產生的描述檔。

[安裝與更新](../installation.md) · [選擇其他外掛](../../README.md#選擇哪一個-plugin) · [下載 Word 使用指南](../Dericks-Skills-使用指南.docx)
