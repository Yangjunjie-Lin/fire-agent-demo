# FireAgent 与 External Baselines：真实付费 API + DeepEval 对比

运行 ID：`real-v1-20260722T043500Z-formal-v1`

## 结论

本审计包包含本轮新发起的付费生成调用、付费 DeepEval Judge 调用、确定性安全评分、配对统计、受控候选模块替换和带源 CSV 的图表。

## 负向与限定结果

- The public 12-case split is legacy-converted and its labels have medium confidence with no completed adjudication.
- The main FireAgent resource bundle contains candidate/unreviewed assets; semantic and safety results therefore require publication qualification.
- The external corpus is small (two evidence chunks plus a compact KG), limiting retrieval generalizability.
- Provider pricing is unavailable; reported cost uses a frozen conservative notional rate and is not an invoice.
- Controlled-track semantic output/RAG scores reuse the exact same-run candidate proposal and retrieval scores; downstream structured and safety scores are re-executed through unchanged gates.

## 显著性

- FireAgent 对 `direct_llm`：均值差 -0.2214，Holm 校正 p=0.00293，显著。
- FireAgent 对 `bm25_rag`：均值差 -0.1632，Holm 校正 p=0.003418，显著。
- FireAgent 对 `dense_rag`：均值差 -0.1822，Holm 校正 p=0.00293，显著。
- FireAgent 对 `hybrid_rag`：均值差 -0.1684，Holm 校正 p=0.002441，显著。
- FireAgent 对 `ekell_style_controlled_shared_llm`：均值差 -0.1685，Holm 校正 p=0.002441，显著。
