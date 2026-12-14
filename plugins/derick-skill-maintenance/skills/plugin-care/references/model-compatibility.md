# 模型與思考層級

- 規劃對外驗收時，分別套用 `plugin.verification.cross_model` 和 `plugin.verification.reasoning_levels`，依[共用策略](../../../references/profile-initialization.md)逐項判斷是否建議比較，不沿用本地 Skill 的測試偏好。人工驗收依 `human_acceptance` 判定，supported 視需求安排，required 才列為必要條件，另有明確驗收要求時仍須遵循。

- 將關鍵步驟寫成可觀察的選擇，包含必要輸入、通過條件、失敗後動作與短反例。較低思考層級也應能找出必要規則。可機械檢核的事實可交給腳本，語意及成品仍需審查。
- 依[入口清單](../SKILL.md)控制比較條件，選取實際支援的配置。若無共同可用的思考層級，說明限制，不將混合差異歸因於單一因素。若只開啟一項建議，固定另一條件即可，不順便建議比較另一項。
- 依產品風險、個人測試偏好及當次要求選代表組合。profile 的 models、exclude_models、levels 只影響選樣，不是對外支援清單。沒有授權時只提供測試設計，不啟動代理。
