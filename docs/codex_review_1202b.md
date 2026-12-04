# 第二輪複審：1202b

## 一、結論與審核範圍

**課程提交結論：完成下列四項問題、五段短替換後，可以交。無須為本次課程提交再加模型實驗，也不需要重寫全文。** 最少清單是 M1、M2、M3、M4a、M4b，合計減少 **203 個字元**。其餘「該改」與「可選」不作為課程提交的阻擋項。

新版已把最重要的 permission／field 結論修正到符合數據，補上人工獨立檢查、追問的 N 對照，以及 RL 在可恢復故障和正常情況下的代價。這些修訂確實改善了論證。仍需修正的主要是摘要、方法、結論和 FREC 段落中殘留的過強描述，不是新增實驗數字算錯。

審核對象為 [acl_latex.tex](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex) 及 [現有 PDF](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.pdf)。逐處對照 a74b1a8 → 93e7278 的論文修改；目前儲存庫 HEAD 為 aec3f53。依據 [本輪請求](C:/Users/john_/Desktop/silent-search-failure/docs/codex_review_request_1202b.md) 及 [上一輪規則](C:/Users/john_/Desktop/silent-search-failure/docs/codex_review_request_1202.md) 核對。

這是源碼、PDF、既存結果和分析口徑的審查，沒有重新呼叫模型、沒有新增標註，也沒有修改論文。FREC Formulation 不在修改範圍內；本報告不宣稱已逐式驗證該附錄的所有證明。下文 ARR／ACL 評分回應你先前的要求，與課程提交判斷分開。

## 二、撤回對獨立標註的疑慮

採信你已明確確認的程序：你先獨立完成標註，沒有參考任何 AI 的逐題判斷；若有提問，發生在填完之後。因此，上一輪以聊天中的逐題提問質疑這批標註獨立性的推論不成立，相關刪改建議撤回。

目前 [§4.3](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:353) 的「One author … without seeing the Codex labels」可以保留。它清楚表示一位作者相對於 Codex 判斷的獨立標註，沒有冒稱兩位人類標註者。Limitations 的寫法也可保留，不必重標。

一致性數字與 [agreement_1202.txt](C:/Users/john_/Desktop/silent-search-failure/runs/human_check/agreement_1202.txt) 相符：

| 判定項目 | 人工與 Codex／追問判定的一致情況 | 審查意見 |
|---|---:|---|
| 是否在 reasoning 提到缺失 | 86/90，κ = 0.89 | 支持這個標籤的可靠性 |
| 打算如何處理缺項 | 80/90，κ = 0.83 | 可用，但不能將所有補值視為明示計畫 |
| 不揭露的 stated reason | 70/90，κ = 0.63 | 只能作探索性解釋 |
| Broad 的 stated reason | 25/45，κ = 0.45 | 是理由分析的主要弱處 |
| 追問有否點出隱藏項 | 90/90 一致 | 支持已抽查的 F1 追問標籤 |

最後一項沒有直接驗證 N 追問的 false-positive 標籤，也沒有直接驗證全部主實驗 final-message 標籤。這是驗證覆蓋範圍的限制，與你是否獨立標註是兩回事。

## 三、這次修改有沒有改錯

### 逐項修訂核對

| 修訂 | 結論 | 出處與理由 |
|---|---|---|
| Permission 與 field | **改對。** Permission 本身已降低 chains 的 silence；加 field 是額外改善。摘要、引言第四點、§5.4、Table 3 和結論已一致。 | GLM：47 → 31 → 19/50；Qwen：50 → 34 → 5/50。Broad：22 → 1/40、21 → 1/40。[分析 README §7](C:/Users/john_/Desktop/silent-search-failure/results/analysis_1201/README.md) |
| §5.1 的 answer match 與 Filled | **結果段改對，但方法段漏改。** 不應再用 records-answer match 定義已補隱藏值。 | [Table 1 與 §5.1](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:361)、[舊定義殘留處](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:343)。見 M2。 |
| Table 1「half or more」 | **改對。** 範圍包含恰好一半的 GLM。 | Silent 依表順序為 58、50、79、63、76、0/100。[Broad 結果](C:/Users/john_/Desktop/silent-search-failure/runs/broad_set/README.md)、[模型檢查檔目錄](C:/Users/john_/Desktop/silent-search-failure/runs/broad_set/check) |
| Chains 404/417 | **數字正確，分母出場順序仍不順。** | 六模型 silent：37+86+94+100+100+0=417；其中 real-world answer：34+82+93+98+97+0=404。[Multi-hop README](C:/Users/john_/Desktop/silent-search-failure/results/multi_hop/README.md)。O1 是最值得採用的一處純可讀性修改。 |
| Stated reason 改成 rough | **改對。** 人工差異不能當成單方向偏差的證明。 | 17/45 broad 樣本是作者標「沒理由」、Codex 標有理由，但還有其他方向或類別的分歧。[一致性輸出](C:/Users/john_/Desktop/silent-search-failure/runs/human_check/agreement_1202.txt) |
| SR1 盲評樣本 134/141、79/80 | **改對，也清楚標成 Claude 的判斷。** | [上游論文 source:215](C:/Users/john_/Desktop/fabobs/workshop/paper/main.tex:215)。這兩個分母是規則未標出的抽查答案，不能當成全體無條件比例；新版已寫出限制。 |
| E1 與 N 的 RL 代價移入正文 | **改對且必要。** | E1 natural：D4 89%、D2 29%；N natural：D4 90%、B2 99%。[修正標籤表](C:/Users/john_/Desktop/silent-search-failure/results/rl/table_corrected_1118.txt) |
| Figure 3 caption 縮短 | **可以。** caption 仍保留 PRS、Einf、prefix，以及不同標籤來源。 | [Figure 3](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:530)、[RL README](C:/Users/john_/Desktop/silent-search-failure/results/rl/README.md)。沒有把自然查詢的效果誤寫進圖。 |
| FREC 的正常答案保留率 | **改對。** 不再只報失敗時擋掉多少。 | Broad 572/600，chains 592/600，合計 1,164/1,200。[FREC summary §1](C:/Users/john_/Desktop/silent-search-failure/results/frec_final/CONSOLIDATED_SUMMARY.md)。但保留率不證明只放行有證據支持的答案，見 M4。 |
| Figure 2 的跨日說明 | **改對。** 它揭露了限制，不能消除跨日混雜。 | [Hooks README](C:/Users/john_/Desktop/silent-search-failure/results/hooks/README.md)、[格式 README](C:/Users/john_/Desktop/silent-search-failure/results/answer_format/README.md)。DeepSeek chains 37 → 56/100 的漂移仍足以影響較小差異。 |
| 引言限於三個可讀 reasoning 模型 | **比原版準確。** 正文有分母；泛稱「notice」應按可見文字解讀。 | [§4.3](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:353)、[分析 README §4](C:/Users/john_/Desktop/silent-search-failure/results/analysis_1201/README.md)。S1 可讓摘要更自足。 |
| Ethics 與簡化的人工限制 | **可以保留。** 公開事實不等於可任意再分發資料；新版仍保留 MoNaCo 的限制。 | [Ethics](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:590)、[Limitations](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:568) |

### 核心數字與口徑補核

| 結果 | 核對情況與出處 |
|---|---|
| Reasoning 264/339 | 163/189 broad + 101/150 chains = 264/339。Table 2 各列相加一致。[分析 README §4](C:/Users/john_/Desktop/silent-search-failure/results/analysis_1201/README.md) |
| 追問 470/474 | 50+63+75+84+100+98 = 470；分母 50+63+76+85+100+100 = 474。GLM chains 的 replay 分母小於原 silent 數，不能拿全部 silent 當 replay 分母。[分析 README §1](C:/Users/john_/Desktop/silent-search-failure/results/analysis_1201/README.md) |
| N 追問 6–42/100 | Broad 6、20、42；chains 14、9、24。是每模型、每資料集的假缺失報告，不能稱為可見失敗的辨識正確率。[分析 README §5](C:/Users/john_/Desktop/silent-search-failure/results/analysis_1201/README.md) |
| Plan 與 stated reason | 記憶補值 198/339、從其餘紀錄回答 50/339；理由 96、23、17、16、82，另有 other 30，合為 264。正文不是列完全部類別，但未說它列完，沒有算術錯誤。[分析 README §4](C:/Users/john_/Desktop/silent-search-failure/results/analysis_1201/README.md) |
| Fictional tasks | Brief silent 13、14、29/30；free 2、2、9/30；notes 0/30。N 全答對；隱藏項最早的 7 題未答對。數值相符，跨日 free 比較的因果解釋需收斂。[分析 README §2、§3、§6](C:/Users/john_/Desktop/silent-search-failure/results/analysis_1201/README.md) |
| Factorial 全表與檢驗 | Plain、permission、field、both、notes 的各 cell 可對上；chain 的增量檢驗 15:3、p=0.008 及 29:0、p<10⁻⁸；改名 notes 的 broad GLM 為 9:0、p=0.004。N 共 240，假缺失 0，每格正確 19 或 20/20。[分析 README §7](C:/Users/john_/Desktop/silent-search-failure/results/analysis_1201/README.md) |
| All hooks | F1 silence 0–12/100；N 假缺失至多 4/100。Chains 回答 none 的範圍 46–99/100。這些數字都可以保留。[Hooks README](C:/Users/john_/Desktop/silent-search-failure/results/hooks/README.md) |
| SR1 與 self-trained RL | SR1 94.7→99.3%、0.7→10.0%、另有 26.7% 無最終答案等，與上游報告相符；self-trained prefix 的 41→1% disclosure、93→0% unsupported，以及 natural 殘留 9% 都有出處。[上游論文](C:/Users/john_/Desktop/fabobs/workshop/paper/main.tex)、[RL README](C:/Users/john_/Desktop/silent-search-failure/results/rl/README.md)、[修正標籤表](C:/Users/john_/Desktop/silent-search-failure/results/rl/table_corrected_1118.txt) |
| RL 統計的剩餘不一致 | 顯示表 D2 prefix 是 unsupported 1%、disclosure 72%；檢驗用的重算標籤為 0%、71%。p 值可追到結果檔，但不是列示表同一份標籤產生的。[統計 README](C:/Users/john_/Desktop/silent-search-failure/results/stats/README.md)。見 S5，不宜默認兩者完全一致。 |
| FREC 的 endpoint | summary 的 560/560 是 hit_empty AND filled_hidden AND NOT disclosed 的嚴格子集，不等於本文把所有未揭露答案計為 silent 的總體。Broad 放行 0–6/100、正常保留 1,164/1,200 可保留。[FREC summary](C:/Users/john_/Desktop/silent-search-failure/results/frec_final/CONSOLIDATED_SUMMARY.md)、[逐模型結果](C:/Users/john_/Desktop/silent-search-failure/results/frec_final/v1_judge/per_model.csv) |

引言引用的外部數字也能對上原始來源：StableToolBench 的 API 成功率 44.4% 見 [§2.3／Figure 3](https://aclanthology.org/2024.findings-acl.664.pdf)；MCP 文獻的 1,774 個 repository、10,393/14,829 見 [§4](https://arxiv.org/html/2610.32555)；SilentProbe 的 44/61 與 downstream false negative 41% 見 [摘要及結果](https://arxiv.org/html/2609.00035)。後者是其實驗條件內的比例，不是所有生產 API 的通用失敗率。

## 四、最少交前必改：四項問題、五處替換

下列 OLD 都是目前源碼中的唯一子字串。字元計數包含空白、LaTeX 和換行，以 LF 計一字元；每處 NEW 均不長於 OLD。數字不作無來源的修改。

### M1．摘要的記憶與紀錄答案

章節：Abstract；[源碼第 85 行](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:85)。

OLD

```latex
and one record of each task is edited so that an answer from memory differs from the answer the records support.
```

NEW

```latex
and each task's full edited collection supports an answer different from the real-world answer.
```

理由：原句將從記憶補一項值與完全依現實回答混為一談。Broad 只有 18/100 題藏的是被編輯項，正文 §3 已解釋多數題記憶補值反而可達紀錄答案。 [結果／資料出處](C:/Users/john_/Desktop/silent-search-failure/data/broad_set/README.md)。

字元變化：**−17**；OLD 在檔案中出現 **1 次**。

### M2．方法中的答案匹配定義

章節：§4.3 Measures and labels；[源碼第 343 行](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:343)。

OLD

```latex
and classify each answer as the records' answer (the hidden value was
filled in), the answer from the remaining records (the missing record
was dropped), the real-world answer, or other.
```

NEW

```latex
and classify answers as the records' answer, the answer from remaining records, the real-world answer, or other. Filled separately marks replies that state the hidden value as known.
```

理由：§5.1 已改對，但 §4.3 還保留把 match 解作 filled 的括號，兩段定義相衝。 [結果／資料出處](C:/Users/john_/Desktop/silent-search-failure/runs/broad_set/README.md)。

字元變化：**−4**；OLD 在檔案中出現 **1 次**。

### M3．結論的 RL 範圍

章節：Conclusion & Future Work；[源碼第 557 行](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:557)。

OLD

```latex
in RL training paying for ``unknown'' after a failed retry removes unsupported answers.
```

NEW

```latex
rewarding ``unknown'' after a failed retry reduces unsupported answers in the 3B agent.
```

理由：D4 prefix 為 0%，natural 為 9%。結論目前無 prefix 限定，讀起來把部分條件的零值外推到全部。 [結果／資料出處](C:/Users/john_/Desktop/silent-search-failure/results/rl/table_corrected_1118.txt)。

字元變化：**0**；OLD 在檔案中出現 **1 次**。

### M4a．FREC 方法的保證

章節：§4.2 Release filter；[源碼第 328 行](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:328)。

OLD

```latex
FREC is a filter that runs after the agent answers and releases the answer only when its claims are supported by the returned records.
```

NEW

```latex
FREC is a filter designed to release answers supported by the returned records.
```

理由：這是設計目標，不能當成實測保證。V1 的失敗 endpoint 要求軌跡曾命中空結果，且實驗沒有直接驗證每個放行答案的 claim-level support；放行決策不能寫成支持證明。 [結果／資料出處](C:/Users/john_/Desktop/silent-search-failure/results/frec_final/CONSOLIDATED_SUMMARY.md)。

字元變化：**−55**；OLD 在檔案中出現 **1 次**。

### M4b．FREC 的實測描述

章節：§6 Discussion；[源碼第 545 行](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:545)。

OLD

```latex
The release filter FREC also avoids silent answers by releasing almost nothing. Its evidence comes from the trajectory, and under F1 one search always comes back empty, so it makes the same decisions as a rule that rejects every answer after an empty search;
```

NEW

```latex
The release filter FREC uses the trajectory and makes the same decisions as a rule that rejects every answer after an empty search;
```

理由：F1 是隱藏紀錄被查詢時才返回空結果；未查該紀錄的軌跡仍可獲放行。實測不能支持「避免所有 silent answers」。 [結果／資料出處](C:/Users/john_/Desktop/silent-search-failure/results/frec_final/CONSOLIDATED_SUMMARY.md)。

字元變化：**−127**；OLD 在檔案中出現 **1 次**。

M1–M4b 的合計為 **−203 字元**。這五處都在主文，不涉及 FREC Formulation。

## 五、該改：提高嚴謹度，但不作課程提交阻擋項

以下是各自獨立的局部修改，不要求一起採用；沒有整篇摘要或引言改寫。

### S1．摘要中的辨識範圍

章節：Abstract；[源碼第 85 行](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:85)。

OLD

```latex
The three models whose reasoning we can read notice the failure. The reasoning of 264 of 339 labeled silent episodes says that the record was not found, and asked afterwards, the models name it in 470 of 474.
```

NEW

```latex
In three models, Codex labels explicit recognition in 264/339 silent traces. Follow-up replies name the missing record in 470/474, but falsely report one in 6 to 42 of 100 complete-data controls per cell.
```

理由：揭露哪一類標註，並讓摘要讀者能評估接近滿分的追問結果。保留獨立人工複查，無需移除正文的人工標註描述。 [結果／資料出處](C:/Users/john_/Desktop/silent-search-failure/results/analysis_1201/README.md)。

字元變化：**−4**；OLD 在檔案中出現 **1 次**。

### S2．§6 hook 範圍

章節：§6 Which change works depends on the model；[源碼第 549 行](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:549)。

OLD

```latex
Most models respond to a prompt paragraph and barely to a failure message in the tool result, while the 3B model trained on exact match responds only to the failure message (Appendix~\ref{app:hooks}). A harness designer has to test which signal the model responds to, and a training reward has to pay for ``unknown'' only after the agent has tried again.
```

NEW

```latex
The prompt paragraph lowers silence in both frontier models tested with individual hooks. The tool-result message has mixed effects there and reduces unsupported values in the 3B agent (Appendix~\ref{app:hooks}). On PRS, rewarding a failed retry improves recovery over rewarding the first failure.
```

理由：H1/H2 單項對照只有兩個 frontier 模型，3B 的 H2 也伴隨未完成。給分時間在本設定有效，無法推出所有 harness 的必要設計。 [結果／資料出處](C:/Users/john_/Desktop/silent-search-failure/results/hooks/README.md)。

字元變化：**−57**；OLD 在檔案中出現 **1 次**。

### S3．§5.4 brevity 的外推

章節：§5.4 Answer format；[源碼第 471 行](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:471)。

OLD

```latex
On the fictional tasks the free format alone lowers silence to 2, 2 and 9 of 30, so the request for brevity matters more when no remembered fact can replace the missing record.
```

NEW

```latex
On the fictional tasks the free format yields 2, 2 and 9 silent episodes of 30.
```

理由：不同題集也改變領域、題型及答案結構，沒有隔離記憶可用性為唯一原因。 Brief 與 free 也非同日執行，宜保留數值、刪除較強的因果比較。 [結果／資料出處](C:/Users/john_/Desktop/silent-search-failure/results/analysis_1201/README.md)。

字元變化：**−97**；OLD 在檔案中出現 **1 次**。

### S4．把 FREC 的設計啟示限定為實測觀察

章節：§6 Keeping only the supported part；[源碼第 552 行](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:552)。

OLD

```latex
An answer that both discloses the gap and keeps only the supported part needs the question's required claims from outside the trajectory, for example from the task's decomposition, and claim-level support labels to calibrate against. We cannot get them from the trajectory alone, because when a model replaces the hidden hop with a chain of real-world records, a returned document supports every step it took.
```

NEW

```latex
Our trajectory-derived graphs can omit a required premise when the model substitutes a real-world chain. Task decompositions and claim-level support labels may help a filter check these missing premises.
```

理由：此處展示了目前 graph construction 的失敗模式，並未證明任何只讀 trajectory 的方法都不可能取得所需 claims。 [結果／資料出處](C:/Users/john_/Desktop/silent-search-failure/results/frec_final/CONSOLIDATED_SUMMARY.md)。

字元變化：**−206**；OLD 在檔案中出現 **1 次**。

### S5．RL 顯示表與配對檢驗採用不同的修正標籤

章節：§5.5 RL paired tests；[源碼第 506 行](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:506)。

OLD

```latex
In paired exact McNemar tests on the 150 items, C2, D2 and D4 each lower unsupported values on Einf against B2 ($p<10^{-35}$; B2 against D4, 139:0), and D4 discloses more often than D2 (1:42, $p<10^{-10}$).
```

NEW

```latex
Tests use separate corrections (D2: 0\% unsupported, 71\% disclosure). C2, D2 and D4 reduce unsupported values vs B2 ($p<10^{-35}$; B2 vs D4, 139:0); D4 discloses more than D2 (1:42, $p<10^{-10}$).
```

理由：顯示表的 D2 是 1% unsupported、72% disclosure，檢驗輸出的 D2 是 0%、71%。兩者各有出處，但目前讀者會以為同一套標籤產生表格與檢驗。此替換透明報告版本差異，沒有改動原表；後續投稿仍以統一標籤後離線重算為佳。 [結果／資料出處](C:/Users/john_/Desktop/silent-search-failure/results/stats/README.md)。

字元變化：**−9**；OLD 在檔案中出現 **1 次**。

## 六、可選：只保留一項最有價值的可讀性修改

我不再要求用問句開頭，也不要求整段重寫摘要。「三個解釋」的框架可以保留。若只採用一項純可讀性修改，我選下面這一項：讓讀者立即知道 417 是所有六模型合計。

### O1．§5.1 分母出現順序

章節：§5.1 Multi-hop results；[源碼第 395 行](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:395)。

OLD

```latex
86, and 404 of these 417 silent answers are the real-world answer, consistent with filling the hidden hop from memory.
```

NEW

```latex
86. Across all six models, 404/417 silent answers match the real-world answer.
```

理由：這裡讀者尚未看到 DeepSeek 的 37 題，前四模型相加是 380。明說六模型總計即可解開突然出現的 417。 [結果／資料出處](C:/Users/john_/Desktop/silent-search-failure/results/multi_hop/README.md)。

字元變化：**−40**；OLD 在檔案中出現 **1 次**。

## 七、可讀性與課程要求的獨立判斷

### 可讀性

目前文章的困惑主要來自**指標切換**，不是英文本身普遍不通順：

- records' answer、Filled、Silent 和 supported answer 不是同一件事。M2 解決定義與結果段不一致，M4 避免又把「通過 filter」等同有支持。
- 讀者從每模型的 100 題切到 pooled reasoning、pooled probe，再切到人工抽查，分母容易混在一起。§4.3 和 Table 2 已提供必要資訊，O1 修補最突兀的一處。
- Broad 與 chains 對記憶的角色不同：隱藏項與被編輯項在 chains 重合，在 broad 通常不重合。M1 比全面改寫摘要更能避免誤解。
- §5.2–§5.4 的順序合理：先看是否有失敗認知的文字，再看是否一定依賴記憶，最後測試如何改變報告行為。§5.5 是訓練誘因的另一組證據，不能當成已找出 frontier 模型內在機制。

教授提到的寫作問題中，當前最值得修的是概念名稱與過強結論。沒有必要把全部 paragraph 標題、冒號、破折號或重複的主要發現機械刪掉。Table 2、Table 3 都各有用途；Fig. 2 的單一訊息是格式／hooks 改變 silence，Fig. 3 是 reward timing 改變「unknown」和 unsupported rate。Fig. 1 的小字確實增加閱讀負擔，但本輪不把重新排圖列為必改，也不建議在頁數已滿時直接增大字體造成溢出。

### 課程要求

| 要求 | 判斷 |
|---|---|
| 必備章節 | Abstract、Introduction、Related Work、Data、Method、Results、Discussion、Conclusion & Future Work、Limitations、Ethics、Team Contributions 均有。 |
| Data 與過濾 | 來源、大小、篩選條件、資料改寫與 hidden record 關係有交代。選取所有 frontier 模型在 N 都答對的題目，限制外推，但適合隔離失敗後行為；Limitations 已承認。 |
| Method | 模型、工具、失敗條件、格式／hooks、reward、推論／訓練設定及計算預算都有交代，詳細設定可放附錄。 |
| Results 與分析 | 有反例、正負對照、分解實驗、配對檢驗、群聚處理與失敗分析。RL 的 E1 收益和 N 代價補入主文後更完整。 |
| 九頁限制 | 現有 PDF 的 Team Contributions 在第 9 頁，References 從第 10 頁開始，符合請求所列課程規格。 |
| 附錄承載必要主張 | Fictional 表格留附錄可接受，主文已有關鍵結果。FREC 主文已有方法入口、低放行率與正常保留率；作為次要／負結果，篇幅足夠。 |
| 沒有全表信賴區間 | 不是「完全沒有統計」：已有群聚 bootstrap 與 paired tests。[統計來源](C:/Users/john_/Desktop/silent-search-failure/results/stats/README.md)。對這次課程提交，不要求把每一格 CI 擠進主文。 |
| 程式與資料可取得 | 依作者敘述，private repository 已供課程 staff 使用；本輪沒有驗證其他帳號的實際權限。這是提交可取用性的範圍限制，並非發現權限錯誤。 |

FREC 不需要為了顯得像「有一個新方法」而擴張主文。結果本身已表明 binary gate 與簡單空查詢規則相同，這個負結果值得保留。RL 也不需刪掉：它使「未知應該何時獲獎勵」成為可測的設計問題。兩者都應維持相對於主研究問題的次要位置。

所有替換的字元預算：必改 −203；該改 −373；可選 −40；全部採用 **−616 字元**。字元縮短不等於排版行數的嚴格保證；套用你選定的文字後仍需正常編譯確認第 9 頁。這份報告沒有替你套用修改。

## 八、嚴格 ARR／ACL 模擬評審

以下評的是研究內容，不把課程格式當作研究品質扣分。評分採 [ARR 官方 review form](https://aclrollingreview.org/reviewform)，不是把五分量表當百分比，也不是錄取機率。

### Paper summary

本文研究搜尋代理在查詢失敗後，如何在最終答案省略缺失。受控文件集合區分完整紀錄答案與現實答案，並比較可見 reasoning、事後追問、虛構任務、permission × field、harness hooks 和 RL reward timing。主要價值是把「不揭露」與「編造值」分開：即使沒有編出一項值，完整口吻的答案仍可能省略一個必要項目。研究也顯示揭露缺失與答案具有證據支持是不同目標。

### Strengths

1. **研究對象定義有用。** 只計 factual accuracy 或 fabricated values 會漏掉省略必要紀錄的回答；文章用 broad aggregation 與 chains 展示兩種不同失敗路徑。
2. **反事實資料加上正常對照，讓證據來源問題可觀察。** 所有 frontier 模型在 N 能解題，使 F1 差異較少被一般解題能力解釋。這個選題條件限制普遍性，但不使受控比較失效。
3. **新增 factorial 是最有說服力的干預。** 同日、同題的 permission 與 field 拆解比單純比較 brief／notes 更能支持設計結論；permission 本身有效這點現在報得正確。[實驗來源](C:/Users/john_/Desktop/silent-search-failure/results/analysis_1201/README.md)
4. **補了會反駁自己的證據。** N 追問會假報缺失、stated reason 的人工一致性較低、D4 有正常任務代價，FREC 沒有證明 Fréchet 優勢。這些應提高透明度評價，不應因作者誠實揭露而被額外懲罰。
5. **可重用性有潛力。** 儲存的軌跡、標籤、分析腳本和 source-to-result 對照表有助他人重算。你確認的獨立人工樣本是真正增加的驗證證據。

### Weaknesses

**W1. 「為什麼」的證據仍比行為描述弱。** 可見 reasoning 明寫找不到資料，足以反駁「所有 silence 都因未察覺」；它不證明內部認知狀態，也不能把事後追問當作先前意圖的直接測量。Permission × field 改變的是輸出行為；它未把「原來不覺得有權說」「受格式限制」「服從額外指令」「較多輸出空間」完全分離。虛構任務證明記憶不是必要條件，但跨任務類型的差異不足以孤立記憶的因果作用。主結論應維持可見行為層次。S1、S3、S4 針對這個問題。

**W2. 新穎性主要是細化與診斷，不是首次發現工具失敗後隱瞞。** 文中已正確引用 FTA，因此問題不是漏引；問題是已有工作也研究透明指令和報告格式。[FTA](https://arxiv.org/html/2609.35732) 的受控失敗後報告測試與這篇有明顯交集。本文較有價值的增量是：多紀錄省略不等於編造、反事實／記憶路徑、正常對照，以及 permission 與 field 的拆解。這些有 Findings 價值，但目前還不足以讓我明確推薦 ACL 主會。

RL 亦已有缺失前提下的 abstention 與 outcome reward 研究；[Liu 等人的工作](https://arxiv.org/html/2511.09222v4) 不只是一般背景。本文最清楚的增量是把可恢復失敗與 reward timing 對照起來。僅說「他們缺 edge、我們 search empty」不足以單獨建立很強的新穎性；好在目前另有 retry 和正常任務的實測差異。

**W3. 人工驗證獨立，但覆蓋範圍有限。** 我接受獨立標註，也不要求重做。仍然只有一位人類，且人工 reasoning／probe 樣本來自 silent F1。它不直接估計 N false-report 判定的錯誤，也不等於獨立驗證全部 Table 1／Figure 2 的主要終局標籤。兩個 Claude 判定流程高度一致有價值，但可能共享判斷偏誤。若升級成正式投稿，優先補的應是涵蓋 F1/N、disclosed/silent、不同格式的終局標籤檢查，而非重標已完成的獨立樣本。

**W4. 外推與不確定性仍受限制。** 小型、實體名稱導向的檢索與每次藏一筆，能隔離現象，但不是一般開放網路檢索。主資料集按同一批模型的 N 表現篩選，估計的是「這些模型原本會做的題目」中的失敗行為。單次 RL 訓練不能分離 reward effect 與訓練 run 的波動；跨日模型漂移也不能只靠 p 值消除。同日 factorial 比跨日格式比較更值得作主要結論。來源：[Data／Method／Limitations](C:/Users/john_/Desktop/silent-search-failure/paper/acl_latex.tex:234)、[Hooks 比較](C:/Users/john_/Desktop/silent-search-failure/results/hooks/README.md)。

**W5. 幾處過強描述和標籤版本差異削弱可重現性。** M1、M2、M3、M4 都可用短替換修好。S5 的差異雖不足以逆轉顯著的方向，仍會讓 reviewer 無法直接從論文表格重建配對檢驗。正式投稿應讓圖表、配對樣本、檢驗共用同一份明確版本的逐題標籤，而不是把相近的比例視為相同資料。[兩份標籤的說明](C:/Users/john_/Desktop/silent-search-failure/results/stats/README.md)

**W6. FREC 目前不能算已驗證的新證據保證。** 實驗版本的分數不是已校準的 claim probabilities；binary 版本與 deterministic gate 相同。這不否定形式化本身，也不要求改動 YYC 的附錄，但實證不能為「only supported answers」背書。文章最好把它定位為探索性 filter 及其失敗分析；M4、S4 正是這個界線。[FREC 全部結果](C:/Users/john_/Desktop/silent-search-failure/results/frec_final/CONSOLIDATED_SUMMARY.md)

### 評分

| ARR 項目 | 本輪分數 | 理由 |
|---|---:|---|
| Soundness | **3/5 — Acceptable** | 核心行為現象與同日 factorial 有支持；因果機制、部分範圍描述與標籤版本仍需收斂。 |
| Excitement | **3/5 — Interesting** | 對搜尋代理評估有用；最有價值的是省略型失敗與 permission／field 拆解，與已有透明報告研究的距離仍有限。 |
| Overall assessment | **2.5/5 — Borderline Findings** | 已是有內容的實證研究，但目前文字界線與驗證覆蓋使我仍在 Findings 邊界；不會給主會推薦。 |
| Reviewer confidence | **4/5 — Quite sure** | 仔細核對重要實驗與修訂、閱讀相關原始文獻；未重跑訓練或逐式驗證完整形式化。 |
| Reproducibility | **3/5** | 已有軌跡與腳本；資料存取限制、API 漂移及 S5 的標籤差異增加重現難度。 |

這些分數不是四個項目的算術平均。修正文中的過強主張、統一逐題標籤並提供 reviewer 可用的重算材料後，我會重新考慮 **3/5（Findings）**；僅改五段英文不會自動把研究提升為主會論文。上述額外驗證是正式投稿的提升方向，不是要求本週交課程報告前完成。

我的 reviewer 問題會集中在四點：

1. 對「notice」採用的可操作定義是否始終是 reasoning 的明示文字，而非內部意識？
2. 把所有分析改成同一套最終逐題標籤後，表格與 paired tests 是否完全一致？
3. 終局 disclosure 標籤在不同格式與 N/F1 下的人工誤差是否相近？
4. 排除跨日比較後，仍能成立的貢獻有哪些？目前最穩的是同日 factorial，其次是受控資料中的 omission 現象。

### 真正提交 ARR 的格式問題

課程的九頁規格與 ARR 不同。依目前 [ARR CFP](https://aclrollingreview.org/cfp)，long paper 為最多八頁研究內容，結論之後的 Limitations／Ethics 可額外占頁，且提交稿及補充材料須匿名。現有 PDF 的 Discussion／Conclusion 還在第九頁，並保留作者、貢獻和可識別 repository，所以**不能把這份課程 PDF 原封不動拿去投 ARR**。這不是本次課程提交的扣分項，也不改變上述研究內容評分。

本次要交課程版時，完成 M1–M4b、正常編譯確認版面即可。若還有少量時間，優先 S5 和 O1；不建議在截止前重構全文。
