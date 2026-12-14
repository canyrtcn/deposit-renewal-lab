# Single-tenor renewal method · single-term-try/1

At one value date, compare the same set of gross annual simple TRY offers for
every eligible group. Replacement funding is drawable after renewal at a fixed
scenario rate for exactly the same dates. The operator confirms those assumptions.
No probability distribution is assigned to the stress scenarios.

For total principal P, group principal P_g, assumed retained fraction q_g,
offer rate r, replacement rate f, usable capacity K and actual day count d,

```text
R = sum(P_g × q_g)                   retained principal
N = P − R                           replacement need
K = min(policy capacity, available)  use policy capacity if availability is absent
U = max(0, N − K)                    uncovered amount
C = (R × r + N × f) × d / 365       defined only when U = 0
```

Eligibility requires R ≥ max(P × retention floor, P − K), an allowed rate
and an exact step from the profile minimum. Missing shares block a required
comparison. An uncovered balance has no fully funded cost. Among offers
eligible in the base and every required stress, minimize **base** interest.
Break ties by higher base retention, lower rate and then ascending ID.
Informational stresses remain visible. The protection premium is the selected
base cost less the unrestricted base winner's cost. Use Decimal and keep full
precision for rankings. Display TRY amounts to two decimals, half up.

## Worked case

[Profile A](../deposit_renewal/examples.py) has TRY 100 million principal,
a 75% retention floor, TRY 25 million capacity and 32 actual days.

| Offer | Retained in base | Base cost (TRY) | Required joint stress |
|---|---:|---:|---|
| s1 at 35% | 60% | Unfunded | Fails |
| s2 at 38% | 80% | 3,454,246.58 | 70% retained, TRY 10m uncovered |
| s3 at 40% | 90% | 3,550,684.93 | 80% retained, fully funded |

With 45% base replacement funding, s3 needs 112% retention to match
s2's base cost. The threshold is unattainable. Holding the shares fixed,
the crossover funding rate solves R₂(r₂ − f) = R₃(r₃ − f), giving 56%.
The joint stress reduces capacity to TRY 20 million. Only s3 survives,
so the protection premium is TRY 96,438.36. A mandatory TRY 15 million
capacity stress leaves all offers ineligible. See the [record](../examples/decision-a.json)
and [threshold implementation](../deposit_renewal/thresholds.py).

The independent [market comparison](data.md) converts simple ACT/365F to
an annual compound equivalent before computing basis points. The [research
study](research.md) keeps latest-only diagnostics separate from vintage-aware
forecasts. Neither changes eligibility. The local explanations and review
records are described in [the audit flow](architecture.md). This scenario analysis excludes
taxes, fees, balance-sheet optimization and accounting recognition.
