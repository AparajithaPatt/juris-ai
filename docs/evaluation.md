# Retrieval evaluation

40 held-out questions in everyday language (`scripts/eval_questions.json`), searched against 340 passages. A hit means a passage from a correct section.

| Method | hit@1 | hit@3 | MRR |
|---|---|---|---|
| keyword | 62% | 82% | 0.74 |
| embedding | 60% | 88% | 0.73 |
| hybrid | 62% | 95% | 0.79 |

Scope check: 40/40 in-scope questions accepted, 5/8 out-of-scope questions declined.

Hybrid misses (expected → top 3 returned):

- A shop sold me fake branded shoes. What's the punishment for selling counterfeit goods? — expected [91] → got [2, 86, 2]
- The commission decided against me without hearing me. Can I get that set aside? — expected [61] → got [58, 81, 73]
