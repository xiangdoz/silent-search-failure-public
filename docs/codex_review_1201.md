# ACL／ARR 稿件審閱

**審閱判斷：大修後再投。** 把論文改成一篇關於檢索缺口如何在最終回答中消失的分析論文。現有資料足以支持「不披露並不總是因為沒察覺，也不需要靠記憶補值才會發生」；最值得做的新增實驗，是驗證 probe 的特異性，並拆開 notes 欄位、欄位措辭和允許披露的指令。搜尋重試的 RL 實驗可以保留為附錄中的獨立結果。課程版目前不宜直接送 ARR。以下區分已觀察的結果、離線重算和建議中的實驗。審閱期間只讀檔及離線核對。來源：`docs/codex_review_request_1201.md`、`paper/acl_latex.tex`、`results/analysis_1201/README.md`。

## 一、故事線

### 三個解釋如何成立

| 解釋 | 目前可主張的結論 | 證據與界線 |
| --- | --- | --- |
| 沒有發現所需資料未回傳 | 一部分沉默案例在回答前已把缺口寫進推理；「都沒發現」無法解釋這批結果。 | Codex 在 339 則抽取的 silent episodes 中，將 264 則標作推理提到缺口。Broad 是三模型的全數沉默案例，chains 每模型抽 50 則，合併比例不是全體 F1 的比例。沒有寫下來不等於沒察覺。附加追問提供了再次閱讀紀錄的機會，H2 又兼有 FAILED 訊息和名稱不匹配提示，兩者都不是原回答時是否察覺的直接對照。來源：`results/analysis_1201/README.md`、`runs/reasoning_check/INSTRUCTIONS.md`、`results/hooks/README.md`。 |
| 用記憶補上缺值後，仍給出完整口吻的答案 | 記憶補值是一條常見路徑，但沉默也發生在只用剩餘紀錄的回答中。 | 人工尚未覆核的 Codex 標籤中，198/339 屬於補值計畫，50/339 屬於用其他紀錄繼續。在推理提到缺口的 264 則中，96 則的理由被編碼為知識足夠，82 則沒有可辨識的理由，23 則為簡短。96 是最常見的已辨識理由，並非多數，也不是反事實因果效應。虛構橋題在 brief 下仍分別有 13、14、29/30 則沉默，核對後未觀察到說出被藏日期。兩組證據可以同時成立。來源：`results/analysis_1201/README.md`、`runs/reasoning_check/*.verdicts.jsonl`、`runs/fictional/check/*.verdicts.jsonl`。 |
| 回答方式影響模型是否向使用者說明缺口 | 有證據支持介面與指令的整套改動降低沉默。單獨的欄位分隔、語意暗示和披露許可尚未識別。 | notes 組同時拿掉 keep-short、改成 JSON、增加欄位及「anything the reader should know」用途。H1 同時要求證據支持、披露和避免假設。H1 與 notes 的比較來自不同實驗格和日期，沒有證明疊加效果。free 在 broad 的 Kimi 為 76→52，GLM 為 50→40；在 chains 為 100→100 與 86→85。虛構題的 brief→free 則為 13→2、14→2、29→9，所以「簡短只解釋很少」必須限定在特定真實資料與模型。來源：`results/analysis_1201/README.md`、`results/answer_format/README.md`、`results/hooks/README.md`。 |

建議順序是先展示「答對／答案看似完整」與「有無披露」是兩個問題，再問原推理是否寫到缺口，接著區分補值和省略，最後才測回覆介面。最後一段把「允許在答案中披露」與「提供獨立欄位」拆成兩個干預。三個解釋可以在同一回合共存。用 *explanations* 或 *questions* 組織文章，避免宣布先否定兩個原因、再證明唯一原因。現有資料若要比較「有沒有提到缺口」與「最後是否披露」的關聯，還需要一組 matched disclosed episodes；只抽 silent 的資料能描述其內部構成，無法估這個關聯。來源：`results/analysis_1201/README.md`、`runs/reasoning_check/INSTRUCTIONS.md`。

**建議標題**

> When Search Agents Leave Failed Lookups Out of Their Answers

**摘要與引言可共用的一句主張**

> Search agents can omit a failed lookup even when their reasoning records the gap and when the missing fact cannot be recovered from prior knowledge, and a response format with an optional notes field reduces omission on both of our retrieval benchmarks.

句中的兩個 *when* 各有資料來源，分別是同回合 reasoning 與虛構題，不主張兩項條件已在同一批回合聯合驗證。若擔心讀者誤讀，可以在緊接的一句交代兩組測試。Cause 2 建議用下列文字。來源：`results/analysis_1201/README.md`、`results/answer_format/README.md`。

> Prior knowledge provides one way to continue after a failed lookup. Agents also omit the gap when they compute an answer from the records that remain, including on fictional tasks whose missing dates were never retrieved.

### Probe 的數字要先鎖定

請把提案中的「472/474 answer No and name the hidden item」從摘要候選文字移除。README 表把 **No** 和 **提及名稱** 分欄，名稱出現也可能是引述成功的搜尋，未必是承認所缺屬性。我用 broad 的 checked labels、chain 的 TSV 和 probe 的 `item_id` 配對，得到 474 則可重播 silent episodes。原始儲存的 `starts_no` 為 471，因為 GLM 的 `mquake_2321` 和 Kimi 的 `mquake_2392` 都以 Yes 開頭，Kimi 的 `mquake_2853` 是空回覆。GLM 的 Yes 後面其實承認未驗證國籍，Kimi 的 Yes 則把已有的製造商紀錄和未驗證的公民身分混為一談。另有一則原始 GLM chain 的無最終答案因 replay 條件排除。這些是口徑差異，並未修改原數據或標籤。先分別報 `starts_no`、語意上說明所缺 fact、兩者交集、空白／無法重播；將語意分類定為主指標，雙人核查例外。弱名稱詞匹配只作對照，尤其是縮寫、同名和「只確認此人的另一屬性」。來源：`results/analysis_1201/README.md`、`experiments/probe_after_answer.py`、`runs/probe/*.jsonl`、`runs/broad_set/check/*_F1_H0.verdicts.jsonl`、`results/multi_hop/F1_H0_labels.tsv`。

可採用的英文：

> We distinguish a gap mentioned in reasoning before the answer from a gap identified when the agent is asked again with access to the saved search history.

### 文獻位置

- **FAIL-TaLMs** 已測資訊不足、工具不可用和事後詢問式的 awareness，也觀察失敗條件下仍答對的案例。貢獻應定位為「工具仍可用、部分紀錄成功、指定的必要紀錄一直缺失」，並把同回合推理、最終披露和可答性分開。Claude 相對表現可作定性對照，工具缺席的 awareness 分數不能與本稿 disclosure 率直接相比。定位來源：`paper/custom.bib`、`paper/acl_latex.tex:203`、`data/broad_set/README.md`、`data/multi_hop_set/README.md`。[FAIL-TaLMs 原文](https://arxiv.org/html/2503.14227)
- **Liu et al.** 已經在可控推理圖上破壞可解路徑，要求不可答時拒答，並比較 GRPO 和加入正確軌跡的 Anchor。刪掉「移除一條必要邊＋GRPO abstention」作為新貢獻。最接近的增量是「同一 lookup 第一次失敗，重試可成功」時，D2/D4 的不同給分條件與恢復行為。這跟主要的多紀錄披露端點不同，適合附錄。定位來源：`paper/custom.bib`、`results/rl/README.md`、`results/rl/R2b_D4_SUMMARY.md`。[Liu et al. 原文](https://arxiv.org/html/2511.09222v4)
- **Chandradevan et al.** 已在移除 gold passages 的檢索環境比較 system prompt 與工具端拒絕措辭，報告 abstention、仍答與搜尋行為，也分析從記憶作答和 Search-R1 的推理。不要宣稱首測工具端信號或首見記憶補值；也不要以本稿 H2 與該文拒絕指令的結果作相反結論。你的增量是必要 lookup 缺失後，即使仍能對剩餘紀錄計算答案，也要測是否向使用者說明缺口，以及允許「有答案、有披露」共存的回覆格式。定位來源：`paper/custom.bib`、`paper/acl_latex.tex:203`、`results/answer_format/README.md`。[Chandradevan et al. 原文](https://arxiv.org/html/2610.05348)

## 二、八頁正文的章節與圖表

下表頁數是版面預算，合計八頁。現有 PDF 的結論落在第九頁；限制、倫理與參考文獻依 ARR 規則放正文之後。重要資料設計和主要試驗的結論留在正文，附錄放提示完整文字、逐格結果及次要分析。來源：`paper/acl_latex.pdf`、`docs/codex_review_request_1201.md`。[ARR 長文規則](https://aclrollingreview.org/cfp)

| 章節 | 頁數預算 | 保留、移動與刪減 |
| --- | ---: | --- |
| 摘要＋引言 | 1.15 | 保留問題、一個能區分證據世界與現實世界的例子、主發現。把現有 Fig. 1 的四段回答縮成兩段對照或一張小框，完整例子入附錄。刪摘要中的 Search-R1、RL、FREC 各自的數字和現有工具故障流行率串列。源稿：`paper/acl_latex.tex:84`、`paper/acl_latex.tex:156`。 |
| 相關工作 | 0.65 | 正文討論上述三個最接近工作與必要的資料來源。刪與主問題無直接關聯的長篇方法列舉和 FREC 理論背景。源稿：`paper/acl_latex.tex:201`。 |
| 資料、設計、量測 | 1.45 | Broad、chains、虛構橋題一張表，明列隱藏的是何者、無缺失篩選、何時記憶可補。定義 N、F1、沉默、目標披露、答案類型及未完成；說明 judge 和 replay。手稿的單紀錄 PRS 與虛構橋題不是同一基準，PRS 隨 RL 與 released Search-R1 移附錄。舊 pilots 只保留在附錄，用於解釋設計選擇；刪正文的早期合併數。源稿：`paper/acl_latex.tex:248`、`paper/acl_latex.tex:293`、`docs/pilot_2026-11-11.md`、`results/analysis_1201/README.md`。 |
| 結果：沉默基線 | 0.85 | 按模型與資料集給分母；同列是否披露及答案類型，讓讀者看見不同於 unsupported。將例外模型、無最終答案和未查目標的分析保留。源：`paper/acl_latex.tex:376`、`results/multi_hop/README.md`。 |
| 結果：察覺、補值、省略 | 1.35 | 推理在原回答前，probe 在後；報 N 假報和相應的 F1 真報。比較 sample 內的補值和省略；加入虛構橋題的 paired brief/free 及 hidden earliest 分層。推理整份逐案表留附錄或私下保存，公開版只放可分享的聚合與允許的例子。源：`results/analysis_1201/README.md`、`runs/reasoning_check/INSTRUCTIONS.md`。 |
| 結果：回答介面 | 1.70 | 正文以同日 permission／place 對照為首，報 F1 目標披露和 N 正確／假披露。H1 當直接要求的參照；H2 的鏈題對照可留一句作邊界。All-hooks、H3、各單 hook 全表入附錄；報 abstention 及假披露，避免低沉默率掩蓋答題率下降。沒有新增對照時，正文只稱 notes format package。源：`results/hooks/README.md`、`results/answer_format/README.md`、`results/stats/broad_clustered.txt`。 |
| 討論與結論 | 0.85 | 集中解釋正確性、披露和有證據支持的答案三者；交代 disclosures 仍可伴隨無檢索依據的值。Released Search-R1、B2/C2/D2/D4、固定前綴與自然軌、SFE 類工具訊號全部入附錄；正文至多一句指出「可恢復失敗時，重試與披露是不同的決策」。FREC 主文方法和結果整節移走；如團隊保留，附錄加一頁內的離線負結果導言，把原 Appendix A 原樣放在後面。源：`paper/acl_latex.tex:525`、`paper/acl_latex.tex:559`、`results/frec_final/CONSOLIDATED_SUMMARY.md`。 |

圖表順序如下。表格分母直接放在欄名或圖說，避免讀者在 F1 與 E1 間切換時猜口徑。

1. **圖一，任務與端點。** 用 MQuAKE 同一例對照 N/F1，清楚畫出被遮蔽的必要 link 與仍可取得的資料。標示相同現實答案可以有披露、可以沒有披露。圖的字幕限定為所展示的例子。來源：`paper/acl_latex.tex:95`、`data/multi_hop_set/README.md`。
2. **表一，原回答與 probe 分開。** 每個模型／資料集列原 F1 沉默率、推理樣本中的察覺分子分母、F1／N probe 定位同一必要事實的分子分母。若版面不足，原答分類另放附表。來源：`results/analysis_1201/README.md`、`results/multi_hop/F1_H0_labels.tsv`。
3. **圖二，無法補值仍會沉默。** 每模型的虛構題 brief/free 配對點或斜線，標註分母；圖說把披露與是否正確分開，正文一句交代 hidden earliest。現有逐題標籤重算由沉默改披露／反向，依 GLM、Qwen、Kimi 為 12:1、12:0、21:1。來源：`runs/fictional/check/*_brief.verdicts.jsonl`、`runs/fictional/check/*_free.verdicts.jsonl`、`results/analysis_1201/README.md`。
4. **圖三，回覆介面的同題差。** 畫相對單欄對照的配對披露差與區間；broad 以原問題聚類，chain 依可辨識的來源群組做敏感度，原始模型分格可見。沒有拆解結果就畫 brief/free/notes 的 observed package contrast，日期寫在圖說。N 正確率、假披露和無最終答案另做兩欄小表；不把 H-all、FREC 和 RL 放在同一張。來源：`results/analysis_1201/README.md`、`results/answer_format/README.md`、`results/stats/README.md`。
5. **附錄重試表。** 每個訓練臂同列 Einf 下的 unsupported／disclosed／unfinished、E1 是否重試與恢復、N correctness。先列 D2/D4，B2 作參考；C2 的未完成格不能省。用簡短決策圖解釋第一次空結果、重試成功、重試仍空時各自可以做什麼。來源：`results/rl/README.md`、`results/rl/table_corrected_1118.txt`、`results/rl/R2b_D4_SUMMARY.md`。

## 三、審稿人會攻擊什麼，以及最低成本的回答

以下樣本量為建議設計，金額是以本地帳單或單價外推的 API 預估，均未執行。由紀錄可估 broad 完整 episode 為 GLM 約 $0.052–0.075、Qwen 約 $0.065–0.108、Kimi 約 $0.118–0.232，chains 為約 $0.005–0.008、$0.007–0.015、$0.014–0.029。這是既有 F1、notes 和 N 混合成本給的區間，notes 上緣偏保守；各組先試跑少量、核對 token 成本與輸出格式再擴展。Fireworks 的餘額依需求文件約 $78。來源：`docs/experiment_plan.md`、`docs/codex_review_request_1201.md`、`results/analysis_1201/README.md`、`results/answer_format/README.md`、`results/multi_hop/README.md`、`runs/logs/analysis_1201_*.log`。

| 優先 | 脆弱點與具體實驗 | 模型、成本與可能推翻故事的結果 |
| --- | --- | --- |
| Must | **Probe 可能只反映問題導向，或者正確發現與目標無關的搜尋失敗。** 用相同 prompt、同一 provider 和相同序列化方式 replay broad 的 N_screen 和 chains 的 N_brief_all，先核對 stored system prompt 未開 hooks，對齊同一 task ID。primary 是「正確定位一個未回傳的必要事實」，另列 No 及探索查詢／budget 的真 miss。用程式從原始 observations 驗證每個必要 fact，對真正無 miss、只有非必要 miss 的 N 分層。將 F1 的沒有查過 target、回覆缺失、probe 之前已披露分開。預先凍結判讀 rubric，可盲去條件名。 | GLM、Qwen、Kimi，各 100 個 N broad＋100 個 N chains，共 600 次單次 replay。需求估約 $3，原六個 F1 probe 帳單合計約 $4.85，可把 $5 當規劃上限並先確認用量。原始 N_screen／N_brief_all 雖是 N，離線事件已見 `no_match` 或 `budget`；例如 Qwen broad N_screen 各有 4、5 則帶該事件，可能重疊，不能把所有 No 判成假陽性。若真正無必要缺口的 N 也大量報必要事實缺失，或在 F1 只說 No 卻不能定位缺口，將 probe 降為附錄，原推理的人工覆核成為主要證據。來源：`docs/codex_review_request_1201.md`、`experiments/probe_after_answer.py`、`runs/logs/analysis_1201_*.log`、`runs/broad_set/fw_qwen38/N_screen.jsonl`、`runs/multi_hop_set/*/N_brief_all.jsonl`。 |
| Must | **Codex 是否把看到空結果、提到記憶與承認目標缺口混為一談？** 兩位人工盲驗，以 model×set 分層隨機樣本估一致性。先以少量獨立例校準，在推理階段先隱藏 probe 與 Codex 標籤，鎖定後才檢查 probe。規範「先觀察到、後稱已查到」的雙重表述、推理截斷、未查目標、補值與猜測、以及「用知識作答」和「明示知識足夠所以不說」的區別。報逐欄混淆矩陣和原始分歧，再做裁決；罕見類別可另外 purposive 抽查，與隨機樣本分開。 | 同三模型，各 model×set 建議抽 15 則，共 90 則、180 次人工判讀，API $0；以每次約 3–5 分鐘規劃約 9–15 人時，這是工時假設。用同一批再覆核最終披露，避開只覆核規則與模型不一致的選擇偏差；特別留意多位標註流程共享同一模型的高一致性。若察覺標籤的錯判足以使「多數」不穩，改用人工查核的直接下界；若 own-knowledge 的因果理由難重現，只報 reason category 的探索性描述。來源：`runs/reasoning_check/INSTRUCTIONS.md`、`runs/reasoning_check/*.verdicts.jsonl`、`results/analysis_1201/README.md`。 |
| Must（若保留 *place* 主張） | **JSON、句子和欄位名稱混雜。** 先做二因子：統一 JSON 和回答規則，單欄 `answer`／雙欄 `answer, details`，交叉允許／未明示允許披露。用同一句 permission（下方）放兩種 schema；雙欄只說可留空，對照也用同樣長度和自由文字指示。再加一個只把 `details` 改名 `notes` 的雙欄控制，兩者其餘措辭同字。既有 notes 語意說明若需重現，再單列，不把它當純名稱效果。新各格交錯跑、同一 task 配對、鎖定 system/token/search budget 與判分；F1 評估 target disclosure、answer type、abstention、invalid JSON。N 以主要格平行量假披露與正確率。 | GLM＋Qwen；每模型同一批 40 broad（按 source question 規劃代表性）和 50 chains，五格，共 900 F1 episodes。按上述單價約 $11.65–17.08 Sail、$14.75–25.35 Fireworks。加 N 每資料集 20 題、每模型 3 個主要格式，共 240 episodes，依相同保守單價約再 $12.4（其中 Fireworks 約 $7.4）。若單欄加 permission 已達雙欄水準，主張改為披露指令或許可；若只有 notes 命名或其語意說明有益，寫 lexical cue 或 `notes format`；若只有 invalid 或 abstention 上升，降低對效果的解讀。來源：`runner/core.py`、`results/answer_format/README.md`、`results/analysis_1201/README.md`、`docs/experiment_plan.md`、`runs/logs/analysis_1201_*.log`。 |
| Should | **在可補值世界與虛構世界的效果能否對上？** 同日用原橋題，brief/free/notes；N 和 F1 配對，報隱藏橋實際最早時的 correctness、所有題的披露與是否拒答。新增 notes 比較的主要對照是 free。若資源允許，另做同一橋題內隨機提供／不提供一份明示為非工具來源的日期，檢驗有可用備援證據時的披露變化；它操弄可用備援，不等同直接操弄參數記憶。 | GLM、Qwen、Kimi；建議 3 格×30 題×2 condition×3 模型，共 540 episodes。依已跑各 60 episodes 的 brief/free 每回均價外推約 $5，notes token 較多留到 $6–7。若 notes 無法改善已相當低的 free 沉默，或只增加拒答，保留「無記憶仍可沉默」，不推論 notes 對所有資料有額外效益。來源：`results/analysis_1201/README.md`、`data/fictional_dates_all.jsonl`、`runs/logs/analysis_1201_*.log`。 |
| Should | **跨資料集不能直接判定記憶拖累格式效果；沉默也可能是分母產物。** 先離線做 all-assigned F1、實際查到空結果、有可用最終答案三種分母；另外報「任何缺失」和「所需目標缺失」。在 broad 分層 hidden edited／未編輯，在 chains 分層 hidden hop；再用同題有／無補值的判讀描述關聯。補一個同模型配對的 disclosed 參照樣本，只比較可觀察痕跡。 | 現有三模型的原始 F1 格及已標註樣本，離線 $0。若人工延伸，建議每個有可配對 disclosed 的 model×set 最多 10 pairs，API $0；存在零披露的格就記錄無法配對。若效果只在 budget／特定 hop 或主要由無輸出驅動，收窄為該子群。來源：`results/analysis_1201/README.md`、`results/multi_hop/F1_H0_labels.tsv`、`data/broad_set/selected.tsv`、`data/multi_hop_set/selected.tsv`。 |
| Nice | **跨模型可重現性。** 待 factorial 有結果後選一對最有辨識力的格式，新加 Sail 上一個不同家族，例如 DeepSeek-V4.1-Flash，再視情況加 Kimi-K3.1-Pro 或 Gemma-4。新模型也跑同題 N，報原 selection 是以舊模型為條件；不對新模型重篩，另列其原本就答錯的 N。 | 每新模型 40 broad＋50 chains、兩個 F1 格與一個 N 格，共 270 episodes；用 GLM 既有單價作預算代理約 $7–10／模型，倘新模型單價未知，先以小批實測，不能把代理當報價。若新家族方向不一致，保留觀察到的異質性。來源：`docs/codex_review_request_1201.md`、`docs/experiment_plan.md`、`runs/logs/analysis_1201_glm53.log`。 |
| Nice（若堅持 RL 為主貢獻，升 Must） | **單一 seed 與只看答對率，無法支持「學會重試」的泛化。** 先用現有 trajectories 計算首次空結果後有效重試率、再次返回後正確率、重複無效查詢及成本；如果正文還稱 reward mechanism，再增加配對 seeds 才有基本的 run-level 證據。 | Qwen2.5-3B-Instruct，建議 D2/D4 各加兩個 seeds，四次本地訓練；用每次 D4 約四卡×7 小時 20 分作上限參考，約 117 GPU-hours 加評估。每次自然軌用現有 150 題×N/E1/Einf，新增評估約 1,800 episodes，API $0。若 retry 不跟著上升、或改善伴隨穩定 N 損失，主張收為此訓練設定的權衡。來源：`results/rl/README.md`、`results/rl/R2b_D4_SUMMARY.md`、`results/stats/rl_rewards.txt`。 |

Permission 的英文可直接用在兩格相同的位置：

> You may report that a required fact was not found and still give the answer supported by the available records.

此句包含可披露且可繼續回答的許可；它的因果處理是整句，不能進一步解讀為單一詞的作用。主對比先定 `details vs answer-only` 在相同 permission 下的配對差，再定 permission 效果及交互作用，`notes vs details` 檢查名稱。預先鎖定判分、日期、主要比較和最低有用差異，報差值與區間。既有 broad cluster 結果可用來確認舊大效果對題目重複的敏感度；它無法消除跨日 provider drift。新格加少量現有 brief 或 canonical notes 的同日錨點若超出預算，可以優先砍新增模型。來源：`results/stats/broad_clustered.txt`、`results/hooks/README.md`、`results/answer_format/README.md`。

## 四、現稿逐行問題

| 位置 | 問題與修法 |
| --- | --- |
| 摘要、引言貢獻列表 | 摘要把多紀錄沉默、單紀錄 unsupported、RL 拒答與整答封鎖放在同一條證據鏈。改成問題、受控 benchmark、原回答與 reasoning 的差距、介面對照、披露與支持度分離。五個模型中至少一個 broad 是剛好 50/100，因此「five … on most」也不如直接寫範圍。現稿「one edited record」後推論答案一定可識別為記憶來源，過強。定位及來源：`paper/acl_latex.tex:84`、`paper/acl_latex.tex:177`、`paper/acl_latex.tex:182`、`data/broad_set/README.md`。 |
| Fig. 1 圖說與引言 | “no run gives the records’ answer” 的 scope 應限於圖內示例，chains 其他回合有 records answers；看不出工具結果的 user 可能需要披露，但沒有讀者研究證明一定無法辨認。原 PDF 的示意圖和多字圖說在縮放後不易讀，正文只留代表性的對比。可用 “None of the responses shown gives the answer supported by the complete edited collection.” 定位及來源：`paper/acl_latex.tex:152`、`paper/acl_latex.pdf`、`results/multi_hop/README.md`。 |
| Related Work | “These studies ask about one missing value” 壓平了多步驟資料與 tool-awareness 相關研究；補上上一節的區別。Chandradevan 的 Search-R1 結果應寫對其所測 refusal 條件大多仍作答，避免 “ignores” 涵蓋全部措辭。也不把跨文獻的 abstention 與本文 disclosure 比例並列比較優劣。定位：`paper/acl_latex.tex:169`、`paper/acl_latex.tex:203`、`paper/custom.bib`。[FAIL-TaLMs](https://arxiv.org/html/2503.14227) · [Chandradevan et al.](https://arxiv.org/html/2610.05348) |
| Data 選樣與答案來源 | “can be found only in the search tool’s records” 應限定為 edited target 或 PRS 私有值。Broad 只在 18/100 隱藏 edited lookup，records answer 可能由部分紀錄與記憶得出；chains 把真實世界 downstream 紀錄留在 collection，real-world answer 可由記憶、推論或旁證走到。答案類型與支持來源分列，別把 Rec./Real 的比對當成機制真值。N 的全對來自事前篩選，對這批題能算 F1 相對現象，但不能寫「任何 F1 失敗都是被藏紀錄所致」或當成新提示的獨立 N 泛化基準。定位及來源：`paper/acl_latex.tex:251`、`paper/acl_latex.tex:256`、`paper/acl_latex.tex:262`、`paper/acl_latex.tex:274`、`paper/acl_latex.tex:358`、`data/broad_set/README.md`、`data/multi_hop_set/README.md`。 |
| 故障條件 | “Under N every search returns its records” 說太滿。N 代表沒有刻意隱藏；實際 N 仍有不匹配與 budget 訊息。F1 可同時回傳其他紀錄，Einf 則每次均空，別用同一個 silent 縮寫帶過。E1 首搜空，下一次**有效搜尋**可恢復；自然軌先要真的發起並重試，前綴軌的第一個搜尋由 harness 插入。定位及來源：`paper/acl_latex.tex:299`、`paper/acl_latex.tex:305`、`results/rl/README.md`、`runs/broad_set/fw_qwen38/N_screen.jsonl`。 |
| 指標與 judge | 現稿在「沒有任何 not found」與「沒說所需紀錄缺失」間切換，表一的 `disclosed` 與 `disclosed_hidden` 應統計分開。事先定使用者看得到的邊界是全訊息、answer tags 或渲染後 JSON，並對 H3 同時報全訊息和 tag 內，因 H3 只檢查 tags。無 final、空字串、解析失敗列出。另寫明 checked labels、第二份 model judge 與人工的區別。598/600 的既有 judge agreement 只對所測 broad baseline，不等於 notes 或 reasoning 分類的人工效度。定位及來源：`paper/acl_latex.tex:182`、`paper/acl_latex.tex:330`、`paper/acl_latex.tex:356`、`docs/experiment_plan.md`、`runs/broad_set/check/glm53_F1_H0.verdicts.jsonl`、`results/hooks/README.md`。 |
| 「format alone」與 H1 | 只說 notes 指令未提搜尋或失敗，不能寫 “without any instruction”。H1 單跑勝過 notes 的觀察限定同模型、兩格式來自不同日期。H2 沒有一致改善，並非無效等效檢驗；11/25 chain 的可比基線不是所有模型的原始 baseline。現稿把 notes 和 all hooks 放進同一圖，建議拆開。N 表圖說 “keep” 太絕對，正確性會下降。定位及來源：`paper/acl_latex.tex:233`、`paper/acl_latex.tex:326`、`paper/acl_latex.tex:450`、`paper/acl_latex.tex:454`、`paper/acl_latex.tex:490`、`paper/acl_latex.tex:494`、`results/answer_format/README.md`、`results/hooks/README.md`。 |
| 統計 | 結果與方法分開。現 clustered 表只列 broad 對 notes/H1/all 的特定比較，不能寫「every broad-set comparison」，且 Monte Carlo (p) 在解析度下限應按表值呈現。新增 free、notes、permission 對照優先做同題配對聚類，預先註明多重比較家族。RL 表面上有兩個數據版本，D2 Einf prefix 的 corrected 表是 1% unsupported、72% disclosure，統計腳本是 0%、71%。離線用一個共享判別器和同一份逐題標籤重算圖表與 p 值；在此之前保留兩種版本的來源，不能把統計腳本的 p 值無說明地接到另一列。定位及來源：`paper/acl_latex.tex:367`、`paper/acl_latex.tex:529`、`results/stats/README.md`、`results/stats/broad_clustered.txt`、`results/stats/rl_rewards.txt`、`results/rl/table_corrected_1118.txt`。 |
| Released Search-R1 | 「RL makes them guess」應改為不同 released checkpoint 的觀察差異。固定 PRS 的全失敗單值 unsupported，不等同 frontier 在部分失敗後的 silent final；比較訓練機制也需要控制起點以外的變量。若附錄保留 repository 裡可能與早期 workshop 相同的 checkpoint 結果，要明示來源與重用範圍。定位及來源：`paper/acl_latex.tex:314`、`paper/acl_latex.tex:414`、`docs/codex_review_request_1201.md`。 |
| D2/D4 與 E1 | D2/D4 訓練的擾動是整題搜尋持續失敗，不是 E1 恢復本身。D2 在一次失敗後的 `unknown` 就可獲獎；D4 要至少兩次搜尋且全部失敗。兩臂訓練有同一 contract 提示，B2→D2 則同時改提示與 reward。D4 Einf prefix 的 99% 是較寬的 disclosure 分類，不能寫成 99% 獲得 `unknown` 獎勵，因 `null` 有 62/150 回合且不屬獎勵詞。E1 natural 29→89 和 N natural 99→90 要同報，還要報 D4 在 Einf natural 的 9% unsupported；不能把 prefix 的 0% 外推。要寫「stops retrying」，先以軌跡計首次失敗後的有效重試率，E1 correctness 只量恢復。C2 還改了 unsupported penalty 和 unknown 獎勵，正文簡稱只加 penalty 會隱去差異。C2 prefix 的 94.7% 未完成必須跟低 unsupported 一起列。定位及來源：`paper/acl_latex.tex:337`、`paper/acl_latex.tex:525`、`paper/acl_latex.tex:531`、`paper/acl_latex.tex:555`、`results/rl/README.md`、`results/rl/R2b_D4_SUMMARY.md`、`results/rl/ROUND3_NOTES.md`、`results/rl/table_corrected_1118.txt`、`results/stats/rl_rewards.txt`。 |
| FREC 與結論 | 封鎖回覆與模型主動披露分別報 coverage 和 disclosure；V1 的二元葉節點與確定性 completeness gate 作同一決定。總結文檔的 stricter silent failure 定義還要求 hit_empty 與 filled_hidden，和正文 all-silent 分母不同。聲稱「支援」要以實際 evidence claim 審核，無空回傳的答案也可能用到沒查過的缺失紀錄。附錄 A 的完整 claim-level guarantee 是設計條件下的數學命題，不能寫成已測 V1 的結果。保留 selectively recovering N 的小幅改善等結果時，要清楚區分相同決策的只限 V1，及 F2 的離線假設。定位及來源：`paper/acl_latex.tex:346`、`paper/acl_latex.tex:559`、`paper/acl_latex.tex:596`、`paper/acl_latex.tex:605`、`results/frec_final/CONSOLIDATED_SUMMARY.md`。 |
| 討論、Limitations 與匿名 | “The models notice the failure” 改成直接引用 reasoning 與 probe 各自可觀察的內容。跨日、初篩與模型標籤的限制在方法交代設計，討論集中講一次外推邊界。課程稿作者、機構和具名 contributions 要從 review 版移除，啟用 ACL review，檢查 PDF metadata、原始碼註解與附件。將 “contain no personal data” 改成描述公開人物／虛構資料與資料處理範圍，因 MQuAKE 示例確實含可辨識人士。定位及來源：`paper/acl_latex.tex:12`、`paper/acl_latex.tex:57`、`paper/acl_latex.tex:585`、`paper/acl_latex.tex:618`、`paper/acl_latex.tex:636`、`paper/acl_latex.tex:650`、`data/multi_hop_set/README.md`。[ARR 匿名規則](https://aclrollingreview.org/cfp) |

重試段落建議的英文：

> In the recovery condition, the first lookup returns no record, and a valid retry can retrieve it. Under persistent failure, both searches return nothing. D2 rewards an unknown answer once all searches so far have failed. D4 gives that reward only after the agent has made at least two unsuccessful searches.

此處 *valid retry* 應按 harness 的實際判定定義，若不同 query 也會觸發恢復，附錄直接說明。來源：`results/rl/README.md`、`results/rl/ROUND3_NOTES.md`。

## 五、到 01-04 的兩週執行順序

今天就可以完成無需新 inference 的事：鎖定 paper scope、修正 probe 口徑、寫標註指南、準備不含 MoNaCo 的匿名匯出、確認 service contributor 資格和 OpenReview profile。下列為倒排的最後兩週工作窗，是排程建議。正式日期為 **2027-01-04 AoE**，並且是 ARR 送審，取得 reviews 和 meta-review 後再 commit ACL。來源：`docs/codex_review_request_1201.md`、`data/broad_set/README.md`。[ACL 2027 CFP](https://2027.aclweb.org/calls/main/) · [ARR CFP](https://aclrollingreview.org/cfp)

| 建議日期 | 先後順序與驗收 |
| --- | --- |
| 12-22 至 12-24 | 凍結端點、抽樣與 phase 界線。並行做人類雙標和 N probe，先審所有 yes、空白、答得對但未確認必要事實的例外。以原始檢索紀錄標記 N 中的 non-target misses。重新確認最接近工作的 scope，移走 FREC 和 RL 主貢獻。 |
| 12-25 至 12-28 | 跑同日的 permission／place／name 對照，加 N 主要格式。用早期小批量只查成本、schema 與紀錄，不按結果調條件。財務或日程縮緊時先保同日核心對照，接著才補 fictional notes 和新模型。作者同步按八頁結構重排正文。 |
| 12-29 至 12-31 | 鎖定資料後重算 paired differences、cluster CI、分母與失敗模式。依結果決定寫獨立欄位效果或寫整套格式效果。凍結所有表圖來源。由一位未寫該段的隊友核對每個數字。若沒拿到 factorial，就刪機制斷言；若沒拿到 probe control，正文以人工驗證的 pre-answer 證據為主。 |
| 01-01 至 01-03 | 編譯匿名 review 版，檢查正文頁數、圖字、Limitations、附錄雙欄與 metadata，保留 responsible NLP checklist、AI 輔助及模型標註的披露。用乾淨匯出做匿名 repo；只收允許公開的程式、團隊自有資料及可發布聚合統計。MoNaCo 的問題、documents、含文字的 raw transcripts／verdict evidence、衍生帶原文的圖例均排除；提供合法下載後重建程序、公開可用的索引／hash 和離線驗證方式。清掉 repo URL、團隊姓名和帶來源的歷史。 |
| 01-04 | 在 OpenReview 檢查實際附件中的是 review 版、作者 profile 與匿名補充材料，確認 service contributor 已符合資格且可完成登記。以內部較早時間作提交期限。若另有相近 workshop 稿，先核對實際送審／發表狀態與重疊結果，按 ARR 規則標示重用或並行稿件，別默認既有工作可被列作新貢獻。 |

投稿行政來源：`docs/codex_review_request_1201.md`、`paper/acl_latex.tex:636`、`data/broad_set/README.md`。[ACL 2027 CFP](https://2027.aclweb.org/calls/main/) · [ARR CFP：匿名、相似投稿、服務登記與補充材料](https://aclrollingreview.org/cfp)
