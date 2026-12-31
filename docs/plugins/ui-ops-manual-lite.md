# UI 操作說明書（輕量版）

輕量版與完整版都會用實際截圖、紅框編號、操作步驟和欄位說明製作 DOCX 手冊，並核對圖文與文件結構。輕量版省去逐頁排版檢查，在 Codex 與 Claude 都能使用，無需 Word 或 LibreOffice。

## 開始一份手冊

| 環境 | 在對話中輸入 |
| --- | --- |
| Codex | `$ui-guide-lite 請先確認客戶查詢手冊的範圍` |
| Claude Code | `/ui-ops-manual-lite:ui-guide-lite 請先確認客戶查詢手冊的範圍` |
| Claude 聊天與 Cowork | 輸入 `/`，選取輕量版手冊技能，再附上畫面與需求。 |

```text
請製作「客戶查詢操作說明書」v1.0，畫面為 /customer/search。
附上查詢前、查無資料及查詢成功的畫面。請遮蔽個資，標出查詢條件、
查詢按鈕及結果欄位，完成後提供可下載的 DOCX。
```

先核對「預設範圍確認」，可接受預設或逐項調整。無法連到內網時，請提供已獲授權的實際畫面、操作順序與各畫面的狀態。缺少必要證據時會列出待補項目。

## 第一次使用 Python

本機可請助手建立專用環境，或將下列路徑換成已安裝的 `ui-guide-lite` 技能目錄。macOS 和 Linux 可將 `python` 換成 `python3`。

```sh
python "<技能目錄>/scripts/bootstrap.py"
```

- Codex 預設使用 `~/.codex/venvs/ui-ops-manual-lite`。若有設定 `CODEX_HOME`，使用該目錄下的 `venvs/ui-ops-manual-lite`。
- Claude Code 優先使用外掛資料目錄中的 `venv`。可用 `--venv` 指定位置。只需 `python-docx` 與 Pillow，後續工具使用回傳的 `VENV_PYTHON`。
- 雲端隔離環境可加 `--use-current` 檢查套件，不會安裝或建立環境。缺少套件時需先補齊才能產檔。

## 驗收範圍

讀回 DOCX，核對章節、步驟、表格、圖說與嵌圖。兩版共用文字、海軍藍版型和紅框規則。修訂時另存新檔，保留原有更新紀錄。無獨立審閱者時，交付狀態為草稿。

輕量版不驗證最終分頁、字型及換行。若有逐頁檢查需求，可在 Codex 用[完整版](ui-ops-manual.md)檢查同一份 DOCX。

[安裝與更新](../installation.md) · [選擇其他外掛](../../README.md#選擇哪一個-plugin) · [下載 Word 使用指南](../Dericks-Skills-使用指南.docx)
