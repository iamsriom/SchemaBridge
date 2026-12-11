# E4 Domain eligibility investigation

Source counts: `domain_joint_fixed_split.csv`.

| Pool | Inferable gold | Inferable recall | Non-inferable gold | Non-inferable recall |
|---|---:|---:|---:|---:|
| ALL (Enterprise+SchemaBench+RSchema) | 8578 | 0.196433 | 36669 | 0.451117 |
| Enterprise+SchemaBench only | 4799 | 0.349656 | 29966 | 0.471835 |
| SchemaBench only | 1574 | 0.419314 | 17126 | 0.685274 |

RSchema inferable Domain matched count is 7 / 3779 (near-zero), consistent with
synthetic/untyped logical references being poor Domain gold. Manuscript values
near Domain inferable 0.409 / N≈1574 align with **SchemaBench-only** inferable
(0.419, N=1574),
not the pooled ALL policy used by the historical verified branch (0.196 / 8578).

Entity non-inferable: audit recomputed recall 0.447 vs older manuscript 0.635 —
use audit matched/gold (1165/2608); do not silently revert to the stale manuscript cell.

Canonical aggregate reproduction on this branch follows the **pooled ALL** audit
policy (verified_values.py) and labels the result AGGREGATE-ONLY REPRODUCTION.
