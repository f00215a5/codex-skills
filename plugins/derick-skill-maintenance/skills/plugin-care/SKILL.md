---
name: plugin-care
description: 維護可供他人使用的 Codex Plugin，含純本地開發、ZIP 散布、從本地 Skill 轉為外掛、跨模型與思考層級驗收、環境相容性、候選封裝、市集與發布，亦可初始化或更新共用維護偏好。個人的本地主體協作請用 skill-care。
---

# 對外 Plugin 維護

先讀[共同基準](../../references/baseline.md)。收到「初始化」就執行[共用引導](../../references/profile-initialization.md)，主動盤點兩個入口的環境、用可點選問題框逐組確認，收到儲存選擇前不得寫入。已有精簡配置也要補問。管理設定後即停止。即使使用者在本機試裝，對外工作流仍須考慮其他人首次使用的情境。

**交付條件**。提出驗收計畫或交付候選版，最後都要執行下列「驗收交接」。即使別人接手實測或既有測試全過，仍要在回覆保留適用的比較方式。只做分析、查版本或初始化時略過。

1. 讀[對外工作流](references/plugin-workflow.md)，先依[來源順序](../../references/plugin-source.md)定位本地開發檔。是否有遠端不影響工作流分類。由本地轉為對外時先讀[本地協作](../skill-care/references/skill-collaboration.md)，找出原本隱含的環境假設。純個人工作流改由 [skill-care](../skill-care/SKILL.md) 處理。
2. 在設計、診斷或調整對外行為時，分別檢查[模型與思考層級](references/model-compatibility.md)及[執行環境](references/environment-compatibility.md)。只查安裝版本時直接讀[發布與安裝](references/release-and-installation.md)。
3. 版本、封裝、PR、市集或安裝操作前讀[發布與安裝](references/release-and-installation.md)。交付候選版或調整外放流程時依[回歸測試](references/regression-testing.md)及[共同驗收](../../references/acceptance.md)驗證。

## 驗收交接

1. 由外掛根目錄執行 `python -X utf8 scripts/validate-profile.py --plugin-plan`。沿用本次 CODEX_HOME，缺檔用預設。已有具體風險才加 `--risk` 並說明原因。指令只產生建議，不執行測試。工具不可用時按下列規則人工核對。設定無效時保留原檔並回報，不能當成缺檔。
2. 將輸出依當次要求、支援的配置與已完成證據調整，使用對話語言整合到交接。已測的寫結果，不重複建議。未測的保留具體比較及固定條件，不能只寫「已讀 Profile」或「交由他人」。不需要另存計畫檔。
3. 送出前內部核對下列項目，不需要展示整張清單。

- [ ] 按[模型策略](references/model-compatibility.md)分別核對 `cross_model` 和 `reasoning_levels`。每個 recommended 項目都要提出具體比較。跨模型時固定思考層級，跨思考層級時固定模型，使用相同輸入及環境。只記錄配置不算比較規劃。未要求的 explicit_request 項目不主動提出。
- [ ] 核對 `human_acceptance` 的按需或必要條件，列出[環境相容性](references/environment-compatibility.md)及缺少工具時的限制。
- [ ] 分開說明實測證據、建議及未驗項目。未獲執行授權仍可規劃，不代為啟動測試。
