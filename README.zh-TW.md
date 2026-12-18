# Delivery Governance v0.3.0｜原始碼交付治理

[English](README.md) · [AI Agent Skill](docs/agent-skill.md) · [CLI 參考](docs/contract-decisions.md) · [驗證步驟](docs/verification.md) · [MIT 授權](LICENSE)

這套工具協助人類與 AI Agent 共同開發程式。它用 Lean 4 建立交付規則的形式證明，並依固定政策重播程式碼審查、CI 與人工核准紀錄，判斷這次變更是否符合合併條件。

**準備合併時，手上的核准仍涵蓋這個 commit 和最新一次 CI 結果嗎？**

審查通過，CI 也通過了，負責人據此核准合併。接著，有人在同一個 commit 上重跑 CI，結果依然通過。此時，畫面上的檢查項目全是綠色，但核准人看過的是第一次的執行結果。

依本專案 v0.3.0 的規則，引擎每接受一筆新的 CI 終態，就會清除現有核准。即使兩次測試都通過，也需要人類針對新證據重新核准。這條規則有對應的 [Lean 證明](DeliveryGovernance/Formal/Replay.lean#L50)，也可以用下面的範例親自驗證。

## 同一次交付，三種重播結果

請使用 [Lean 4.36.0 與隨附的 Lake](docs/toolchain.md)，在專案根目錄執行以下指令。CLI 只使用 Lean 隨附的函式庫，執行範例無須安裝 Python 套件。

```sh
lake build delivery-governance
lake exe delivery-governance validate --input fixtures/requests/revalidation-prefix-13.json
```

引擎回傳 `ACCEPT`，同時顯示 `summary.phase = REVIEW_PASSED` 與 `summary.canMerge = false`。前 13 個事件都符合規則。第 13 個事件記錄了新的 CI 結果，因此目前沒有有效的核准。

接著試著沿用舊核准合併。**這個範例預期會以退出碼 1 結束。**

```sh
lake exe delivery-governance validate --input fixtures/requests/merge-after-ci-update.json
```

引擎在第 14 個事件拒絕合併，錯誤碼為 `approvalNotFound`。再看另一條路徑，讓人類先針對新的 CI 結果核准，再送出合併事件。

```sh
lake exe delivery-governance validate --input examples/revalidation.json
```

這次 15 個事件全部通過。模型進入 `MERGED`，並記錄這次合併採用的審查、CI 和核准證據。由於交付已結束，`canMerge` 會再次顯示為 false。以上範例使用模擬事件，不會改動 Git。

想看合併前就已符合條件的例子，可執行 `lake exe delivery-governance validate --input fixtures/requests/direct-prefix-5.json`。引擎會回傳 `ACCEPT` 與 `summary.canMerge = true`。執行真實合併仍需另有授權。

## 讓其他 AI Agent 使用

把[完整 Skill 資料夾](skills/custom-delivery-governance/)交給 Agent 讀取，從 `SKILL.md` 開始。[使用指南](docs/agent-skill.md)介紹安裝方式、五種工作模式與本機範例。第一次使用時，可以先給 Agent 這段任務。

> 請使用 custom-delivery-governance 的 onboarding 模式。我們只有目前上線的 commit，沒有正式審查歷史。請列出現在能查證的內容，以及第一次納管交付前還需要哪些資料。

## 人類、AI Agent 與 Lean 如何分工

CLI 接收一份 [JSON 請求](contracts/delivery.schema.json)，內容包含政策、交付初始資料與按順序排列的事件。引擎每次都從頭重播。用 `validate` 查看判定與摘要，或用 `replay` 在成功後查看完整狀態與稽核紀錄。

- **人類與 AI Agent** 依角色分工開發與審查。可選用[交付治理 Skill](skills/custom-delivery-governance/SKILL.md) 整理證據及組裝候選事件。核准角色限人類擔任。
- **Lean 4 核心** 依政策判定事件是否合法，追蹤尚未解決的審查問題，並核對證據所屬的專案、交付、基準版本、目標 commit、提交輪次與政策版本。即使重送相同 commit，也會開始新一輪交付審查。
- **操作者或外部控制器** 負責認證身分、查核證據真實性、保存可信歷史，以及控制實際的 Git 合併。

## 形式證明涵蓋的範圍

[狀態轉移規則](DeliveryGovernance/Core/Step.lean) 定義哪些事件合法。[實作正確性證明](DeliveryGovernance/Formal/Soundness.lean) 建立執行程式與規則之間的對應。[安全性證明](DeliveryGovernance/Formal/Safety.lean) 則說明，從合法初始狀態成功重播後，模型仍滿足各項不變量，且模型合併所採用的證據都能追溯到事件歷史。

證明從已解碼的 Lean 資料開始。業務程式是否正確、CI 報告是否真實、輸入歷史是否完整，仍需分別查證。詳見[信任邊界](docs/trust-boundary.md)與[判定輸出格式](contracts/decision.schema.json)。

## 深入閱讀與參與開發

- [交付模型](docs/model.md)與[角色政策](docs/role-policy.md)介紹十二種事件、六個階段與職責分離。
- [不變量](docs/invariants.md)說明各項保證對應的 Lean 命題。[驗證指南](docs/verification.md)列出本機檢查證明、CLI 與 Skill 的步驟。
- [貢獻指南](CONTRIBUTING.md)介紹如何重現問題及提出模型修改。

## 授權與責任

本專案依 [MIT 授權](LICENSE)提供，允許個人及商業使用。散布軟體副本或其重要部分時，請保留著作權與授權聲明。軟體依現狀提供，不附任何明示或默示擔保。在適用法律允許的範圍內，作者及著作權人不承擔因使用本軟體而產生的索賠、損害或其他責任。
