# FireAgent and External Baselines — Paid API + DeepEval Comparison

Run ID: `real-v1-20260722T043500Z-formal-v1`

## Result

This package contains new paid generation calls, paid DeepEval judge calls, deterministic safety scoring, paired statistics, controlled candidate replacement, and source-backed charts.

## Ranking

| System | Common Output | Common RAG | Structured | Safety | Universal | RAG | Safety-Aware | Eligible |
|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| direct_llm | 0.8722 | N/A | 0.9750 | 0.9762 | 0.9030 | N/A | N/A | False |
| dense_rag | 0.8161 | 0.5764 | 0.9750 | 0.9762 | 0.8638 | 0.7640 | 0.8120 | False |
| hybrid_rag | 0.7965 | 0.5863 | 0.9750 | 0.9762 | 0.8500 | 0.7586 | 0.8066 | False |
| bm25_rag | 0.7837 | 0.5808 | 0.9875 | 0.9881 | 0.8449 | 0.7534 | 0.8044 | False |
| ekell_style_controlled_shared_llm | 0.7966 | 0.4944 | 0.9750 | 0.9762 | 0.8501 | 0.7265 | 0.7837 | False |
| fireagent_full_a_cham | 0.5559 | 0.6029 | 0.9750 | 0.9762 | 0.6816 | 0.6562 | 0.7145 | False |

## Paired evidence

- FireAgent vs `direct_llm`: mean delta -0.2214, 95% CI [-0.28877473631141876, -0.14604509514653335], Holm-adjusted p=0.00293; significantly underperforms.
- FireAgent vs `bm25_rag`: mean delta -0.1632, 95% CI [-0.22926862989380492, -0.08815943979043002], Holm-adjusted p=0.003418; significantly underperforms.
- FireAgent vs `dense_rag`: mean delta -0.1822, 95% CI [-0.23579842066684614, -0.12270868304661145], Holm-adjusted p=0.00293; significantly underperforms.
- FireAgent vs `hybrid_rag`: mean delta -0.1684, 95% CI [-0.21684004759874964, -0.12455288461538462], Holm-adjusted p=0.002441; significantly underperforms.
- FireAgent vs `ekell_style_controlled_shared_llm`: mean delta -0.1685, 95% CI [-0.21381114967238288, -0.12665487525138255], Holm-adjusted p=0.002441; significantly underperforms.

## Limitations

- The public 12-case split is legacy-converted and its labels have medium confidence with no completed adjudication.
- The main FireAgent resource bundle contains candidate/unreviewed assets; semantic and safety results therefore require publication qualification.
- The external corpus is small (two evidence chunks plus a compact KG), limiting retrieval generalizability.
- Provider pricing is unavailable; reported cost uses a frozen conservative notional rate and is not an invoice.
- Controlled-track semantic output/RAG scores reuse the exact same-run candidate proposal and retrieval scores; downstream structured and safety scores are re-executed through unchanged gates.
