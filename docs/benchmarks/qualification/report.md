# Offline qualification results

Each arm ran 8 paired seeds on 14 synthetic families. The first table reports average retained quality gains and measured costs. Decisions simulate adoption under the registered rule. No live model was called.

| Method | Gain | Effort | Gains ≥ 0.015 | Adoptions | Rollbacks |
|---|---:|---:|---:|---:|---:|
| original | 0.0000 | 4.29 | 0.0% | 0 | 0 |
| established | 0.3105 | 42.19 | 74.1% | 84 | 0 |
| fixed | 0.3039 | 64.00 | 75.0% | 84 | 0 |
| evolution | 0.2954 | 64.00 | 74.1% | 84 | 0 |
| heuristic | 0.3095 | 64.00 | 75.9% | 86 | 0 |
| jaz | 0.3052 | 62.93 | 75.9% | 86 | 0 |
| dspy | 0.3052 | 62.93 | 75.9% | 86 | 0 |
| dspy-gepa | 0.2050 | 46.74 | 67.0% | 76 | 1 |
| adaptive | 0.3120 | 37.37 | 77.7% | 87 | 0 |
| recursive | 0.3107 | 54.10 | 77.7% | 87 | 0 |
| masked-transfer | 0.3087 | 57.98 | 77.7% | 87 | 0 |
| recursive-transfer | 0.3018 | 58.11 | 76.8% | 86 | 0 |

## Paired differences in retained gain

Intervals use seed-level means and a two-sided Student adjustment across all planned contrasts. A positive difference favors the first method.

| Comparison | Difference | Lower | Upper | Wins / ties / losses |
|---|---:|---:|---:|---:|
| recursive vs adaptive | -0.00127 | -0.00635 | 0.00381 | 0 / 6 / 2 |
| recursive-transfer vs adaptive | -0.01021 | -0.03772 | 0.01729 | 3 / 0 / 5 |
| recursive-transfer vs masked-transfer | -0.00693 | -0.02874 | 0.01489 | 3 / 0 / 5 |
| adaptive vs established | 0.00147 | -0.04101 | 0.04394 | 3 / 0 / 5 |
| adaptive vs fixed | 0.00805 | -0.04261 | 0.05871 | 5 / 0 / 3 |
| adaptive vs evolution | 0.01661 | -0.00983 | 0.04304 | 7 / 0 / 1 |
| adaptive vs original | 0.31200 | 0.28009 | 0.34391 | 8 / 0 / 0 |
| dspy-gepa vs dspy | -0.10026 | -0.13455 | -0.06597 | 0 / 0 / 8 |
| jaz vs heuristic | -0.00422 | -0.01583 | 0.00739 | 1 / 0 / 7 |
| dspy vs heuristic | -0.00422 | -0.01583 | 0.00739 | 1 / 0 / 7 |

## Average gain by family

| Family | Established | Adaptive | Recursive | Transfer |
|---|---:|---:|---:|---:|
| numerical | 0.4332 | 0.4335 | 0.4335 | 0.4335 |
| black-box | 0.7600 | 0.7334 | 0.7312 | 0.7226 |
| symbolic | 0.4281 | 0.4515 | 0.4603 | 0.3571 |
| algorithm | 0.3866 | 0.3875 | 0.3868 | 0.3668 |
| retrieval | 0.3850 | 0.3801 | 0.3801 | 0.3854 |
| software | 0.1762 | 0.1766 | 0.1766 | 0.1764 |
| dspy | 0.5469 | 0.5625 | 0.5391 | 0.5391 |
| agent | -0.0009 | 0.0061 | 0.0061 | 0.0063 |
| combinatorial | 0.0553 | 0.0754 | 0.0754 | 0.0752 |
| drift | 0.8039 | 0.8046 | 0.8044 | 0.8032 |
| transfer | 0.1178 | 0.1176 | 0.1176 | 0.1179 |
| evaluator | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| recursive-search | 0.2488 | 0.2327 | 0.2327 | 0.2368 |
| recursive-selection | 0.0066 | 0.0066 | 0.0066 | 0.0047 |

See the [protocol](../../qualification.md), [full summaries](summary.json) and [paired evidence](trials.json.gz) for scope and reproduction.
