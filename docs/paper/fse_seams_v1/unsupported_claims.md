# Unsupported claims

The following sentences are prohibited in the Phase A paper.

| Prohibited sentence | Why unsupported / current gap | Evidence needed | Allowed downgrade |
| --- | --- | --- | --- |
| A-CHAM is universally safe. | All evidence is finite and assumes dependency/event/verifier correctness. | Machine-checked semantics plus deployment evidence covering omitted causality. | Zero unsafe releases were observed on the frozen scored suites under stated assumptions. |
| The four properties are formally proved. | The repository contains proof sketches, exhaustive finite tests, and differential tests, not a proof assistant artifact. | Checked definitions and proofs with a trusted kernel. | The four properties are supported by scoped proof sketches and finite testing. |
| A-CHAM significantly reduces latency. | Five-replay incremental median was 66.045 ms versus 0.0906 ms full; reduction -727.97 and p=0.0625. | Powered representative latency study showing positive corrected effect. | Partial verification scope was reduced; latency improvement is not supported. |
| A-CHAM achieves at least 40% verification-scope reduction. | Internal/hidden reductions were 18.43%/17.80%. | Frozen independent workload meeting the preregistered 40% target. | It reduced part of the evaluated verification scope. |
| A-CHAM significantly outperforms all baselines. | The formal 12-case comparison contradicts this: all five Universal-score deltas are negative, Holm-adjusted p=0.00244-0.00342, and effects=-0.8974 to -1.0. | Independent-Judge replication on a larger external split with positive corrected effects. | On this formal split, FireAgent scored significantly lower than every compared baseline on Universal score. |
| DAP-Bench reflects expert consensus. | Completed double annotations are 0; agreement is null. | Two independent 120-case annotations and adjudication. | Expert validity is pending. |
| The three domains demonstrate broad real-world generalization. | The data are synthetic/curated-template based with high source overlap and no field deployment. | Independent organizations, incidents, and prospective evaluation. | The benchmark spans three structured synthetic response domains. |
| The system is production ready. | Real-world execution is disabled and deployment/operational assurance was not evaluated. | Production safety case, monitoring, incident response, governance, and field validation. | The offline method implementation is ready for a develop PR. |
| ACTAH completely represents all real-world safety dependencies. | Representation completeness is limited to declared structured inputs. | Domain ontology validation and evidence for latent/unmodeled dependencies. | ACTAH represents dependencies within the frozen structured scope. |
| MARP is globally optimal and scalable for arbitrary planning problems. | Exact evidence is small and scalable search is bounded. | Complexity characterization and large independent optimality studies. | MARP had zero accepted hard violations on evaluated exact/scalable instances. |
| The mode selector generalizes perfectly to unseen real incidents. | Perfect accuracy is from a 35-case frozen finite suite. | Independent expert-labelled incidents and external validation. | It achieved perfect accuracy on the frozen finite suite. |
| Incremental–full equivalence is universally proved. | Agreement is differential/finite and shares contextual assumptions. | Machine-checked equivalence proof and independent verifier validation. | Incremental and full verification agreed on evaluated finite suites. |
