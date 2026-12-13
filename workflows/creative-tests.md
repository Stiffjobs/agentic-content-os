# 開場、影片與成效回放

在品牌工作區執行。KEY 取自本次獲授權的帳號。先查當期策略、禁用項目、冷卻和斷路器。測試資料只放隔離副本。

## 選題與開場

1. 先說清楚哪一種人在哪個步驟遇到問題，能拿出什麼證據。執行 `python3 tools/feedback.py formulas KEY --scenario workflow`，將 workflow 換成真實情境。選擇有證據支撐、符合當地語氣的寫法。保留原有五大家族和品牌情境限制。時間差需要等量任務的計時，沒有計時可改用步驟拆解。公式只描述結構，成稿須依實況重寫。
2. 查本帳號的 `plan KEY`、近期成敗、研究候選。先用家族層級選方向，做細項實驗時固定已選家族。一般家族實驗比較整組開場，不能把結果歸因給單一字幕或公式。與對照組只差一項的候選，先用 `plan KEY --rank` 比較。沒有可比資料時安排小測試，保留對照組。每輪只執行一個實驗。
3. 依流程 02 做 3–6 稿和至少三種家族。公式測試通常需要四稿，兩稿同家族加兩種對照家族。單一影片元素實驗共用通過的貼文文案。開頭詞仍需不同。未過情境或品質檢查的稿件一律排除。進入競賽前記下每稿的設計和證據，避免事後配標籤。

## Reels 分鏡

一般有聲動畫依[動畫製作](animation.md)執行。pick 會自動加入 motion。保留這一欄供後續成效比較，明確區別整支動畫手法與首幀 visual。

為每個候選分開寫首幀動作、第一句口播、精簡畫面字、何時兌現承諾，另寫貼文說明。Hook 家族依通過檢查的貼文首行記錄。口播與首行要傳達同一承諾。分鏡表標示每段起訖時間、聲音、畫面變化和可驗證的結果。靜音看首幀能理解問題，單聽口播也能說出價值。字幕可以輔助無障礙閱讀，畫面標題獨立設計。先驗證節奏與首幀，成片再核對聲音、裁切和證據。用以下四欄記錄實際設計。

| 欄位 | 可選值 | 測試方式 |
|---|---|---|
| visual | result, screen, split, motion, scene, diagram | 先看成果、操作、對照、動態、情境或圖解 |
| spoken | question, claim, story, warning, instruction | 問題、主張、故事、警示或指令 |
| overlay | number, contrast, label, question, outcome | 數字、對比、標籤、提問或結果 |
| payoff | early_demo, late_demo, early_receipt, late_receipt, steps, live_edit | 前半或後半展示操作或證據、逐步交付，或在單一活體卡片上原地改寫演進 |

`live_edit` 僅用於題材本身有明確可改造的單一對象（如文案、Prompt、帳單、表單或流程）時，作為 `payoff` 的可測選項與既有對照組比較，不強套所有題材。

例子只用於理解標籤。若測試首幀，把第一個 visual 從 screen 換成 split，口播、畫面字、交付時間和其餘條件保持一致。新題材、不同客群或不同版型同時變動時，記為觀察，不能宣稱某一因素有效。

## 從競賽到回收

沿用流程 02 的 tournament 並加 `--json`。確認成功，將完整 JSON 暫存於本地，不上傳。依 `survivors` 的原順序填入等長的設計陣列，沿用同一 KEY、題材、客群、情境、格式與呈現。下例假設通過的兩稿依序為 proof_number、pain_question，另有對照稿未通過。實際代碼取自本地設定。

```sh
python3 tools/feedback.py pick KEY --context TOPIC PERSONA workflow voiced_reel demo \
  --hook proof_number --alternate '{"visual":"split"}' --designs '[
    {"formula":"receipt","visual":"screen","spoken":"claim","overlay":"number","payoff":"early_demo"},
    {"formula":"repeat_work","visual":"screen","spoken":"question","overlay":"label","payoff":"steps"}
  ]' < tournament.json
```

- Threads 每稿只填 `{"formula":"receipt"}` 等公式標籤。家族測試省略 `--hook`，每個家族一個設計。測試公式或分鏡時使用 `--hook` 固定家族。測試 Reel 時固定家族只留一份通過的文案，用 `--alternate` 另給一項影片元素。兩版共用同一個 index，依 action 選用分鏡。公式測試省略 alternate，同家族只改公式。測試其他因素時提供已選設計的通過稿，其餘家族只供對照。只有確實完成盲評才加 `--judged`。任何缺稿、標籤不符或命令失敗都要修正後重跑。
- 讀取 `index` 所指的原 survivors 稿件，從 0 起算。`ranking` 為校準後的文案參考順序，`test` 和 `designTest` 記錄最終採用的實驗。確認與預先指定的變因一致。保留 `action` 和對照條件，完成所有發布前檢查。若改稿，須重跑並更新選擇。
- 確認發布後才將 `action` 加上真實 `at` 和必要的 `slot`，包成陣列交給 `feedback.py record KEY`。排程稿先留在本地。舊紀錄維持原樣。不可回填事後猜的預測分數。重做 `plan KEY --rank` 時去掉 prediction、at、slot 和成效，只給設計與決策欄位。
- 24、48 小時各自記錄累計值。原有必要欄位不變。有相同視窗及同一批觀眾的數據才附加整數 `starts`、`held3`、`completed` 和 `reach`。依序為開始觀看、留到第 3 秒、看完及觸及。缺的欄位省略。不要把播放量當觸及，或將平均觀看時間換算成人數。

## 研究與發現

`python3 tools/feedback.py audit KEY` 從 stdin 接收二維 JSON 陣列。每個子陣列代表一個不同的參考帳號，每筆僅包含 `{"views":123,"formula":"receipt"}`。按時間連續取樣，每組至少六篇同平台、同格式、相近發布年齡的內容。一次只看一種情境。排除付費曝光、重複內容與觀測不完整者。不得保存身分、原文、截圖或連結。

既有公式說不清楚時，拆成「開場物件、轉折、證明」三段。例如物件特寫留下疑問，再實機揭示，就記為 `probe.object.gap.demo`。只從下列詞彙各取一個，無法描述時填 `unknown`，保留在分母中，避免硬套。

- 開場可用 scene、object、number、dialogue、result
- 轉折可用 contrast、gap、reversal、sequence、constraint
- 證明可用 demo、chart、receipt、checklist、story

`audit` 在各帳號內比較兩端各三分之一，同分留在同側，兩端重疊或中位數為零則跳過。比較同一公式在兩端各自的占比。至少兩組偏向高表現且支持組多於反對組才進 hypotheses。每個測試只在本地 HOOK_LAB 更新一則假設與下次檢驗條件，跨帳號彙總、情境、結構與反例留在當期報告。沒有可比組時標示缺口。外部樣本不可交給 record。

試用新結構時，將同一 probe 代碼作為 formula，改寫成情境允許的家族。無法通過家族檢查就留在研究階段。歷史 other 可標記結構供研究。自家 `plan` 的 discoveries 只納入已達樣本門檻、跨日有合格行動、無負面及衰退訊號的結構。符合情境的候選會出現在 formulas 的 localCandidates。用同家族既有公式對照，持續勝出才寫進品牌常用公式，反轉就撤回。不可自動改共用規則或其他帳號。

## 怎麼讀成效

- `reelDiagnostics` 顯示最近可測的 48 小時樣本，和同帳號同版型先前中位數比較。hold 是 held3 / starts，finish 是 completed / held3，share 是 shares / reach。分母不足就省略。優先檢查最早變弱的一段。開頭流失先試首幀，若無改善再分輪試口播或畫面字。中段流失試提早展示成果。分享偏低試呈現方式。缺資料或負面回饋時先查原因。這些都是假設。
- `calibration` 比較同帳號、格式、情境、客群的跨日配對。依品牌回饋權重計算結果。只用有原始預測、曝光足夠的 48 小時樣本。分數或成效同分、歸因欄位不一致時棄權。最近六個有證據的配對日分前後兩組，兩組方向一致且至少五天支持同方向才調整。持續失準的項目降為 0.5 倍，持續吻合的項目升為 1.25 倍，其他維持原權重。重新計算可還原。盲評以對戰得分率計，預設最多加 10 分。只影響通過檢查的稿件優先順序。樣本偏差與同時變動的因素仍需人工審查。
