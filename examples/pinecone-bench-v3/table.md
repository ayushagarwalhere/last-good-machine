| Arm | cutoff | R@1 | R@3 | R@5 | MRR | decoys rejected | p50 ms | p95 ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| keyword | None | 63/89 | 72/89 | 77/89 | 0.766 | 9/30 | 0 | 1 |
| dense | 0.25 | 80/89 | 84/89 | 84/89 | 0.919 | 23/30 | 1313 | 4368 |
| dense_calibrated | 0.275 | 79/89 | 82/89 | 82/89 | 0.904 | 29/30 | 1313 | 4368 |
| dense+rerank | 0.015 | 71/89 | 74/89 | 74/89 | 0.815 | 30/30 | 1505 | 4961 |

Semantic guard (24 cases, never blocks):
- at search cutoff 0.015: caught 12/12 (right incident 8), false review 10/12
- at guard cutoff 0.085: caught 8/12 (right incident 7), false review 3/12
- held-out odd half: caught 3/6 (right incident 2), false review 3/6
