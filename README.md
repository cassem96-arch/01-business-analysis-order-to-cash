# Order-to-cash process mining and automation case

**Elliot Cassem**

Synthetic, seeded process data for a methods demonstration. Every figure in this README is written by `python analysis.py` and checked against that run. The numbers describe the generator.

## Recommendation

In this synthetic scenario the automation clears a 9% hurdle, and the partner SLA line needs a much larger cut in stage hours than the 28% cycle-time assumption.

Median automation NPV is $1,192,100 (P10 $572,628, P90 $1,860,159). NPV is positive in 99.5% of 10,000 draws.

Cutting credit-check, invoice, and payment hours by 28% leaves partner breach at 33.1% (event-hour baseline 51.4%). On a 0.1 percentage-point grid, partner breach is at or below 10% when those in-scope hours are cut by 61.3%. The same 10% line, applied to every stage, is reached at a 43.7% cut.

The partner SLA test in the requirements is breach under 10% within two quarters of a pilot.

Payment contributes 53.0% of cycle time and 8.9% of touch cost. Fulfilment contributes 21.9% of cycle time and 31.0% of touch cost.

Credit check, invoice, and payment, including rework, are 45.4% of touch cost. A 34% reduction in total process cost is 74.9% of that in-scope cost.

Happy-path cases breach the SLA at 23.2%. Cases with at least one rework event breach it at 30.6%.

The highest channel-region breach rate is partner in APAC: 243 of 357 cases (68.1%).

The value model's ramp is 73% in year 1 and full adoption in year 2.

For this scenario, the useful pilot design is:

- Automate payment matching first (FR1). Payment is the long wait. Add the credit-check rules engine (FR2) because credit-check rework is the common loop, and keep invoice rework on that same exception path.
- Keep fulfilment on its own cost track. It is the largest touch-cost pool, and the savings formula's in-scope stages are credit check, invoice, and payment.
- Gate the pilot on partner breach and p90 cycle time by region. Partner in APAC is the hotspot cell. Median cycle time sits under the SLA while 25.1% of cases miss it, so the gate is the partner-by-region view.
- Use the event log as the per-case audit trail. Role-based access and the dashboard load target stay open requirements in `requirements.md`.

## Business problem

The process is quote, credit check, order entry, fulfilment, invoice, and payment. `requirements.md` is the scenario specification:

- FR1: auto-match payments to invoices, with an exception queue for unmatched items.
- FR2: a credit-check rules engine with rework reason codes.
- FR3: an SLA view by channel and region, including p90 cycle time.
- NFR: an audit trail per case, role-based access, and a dashboard that loads in under 2 seconds at 50,000 cases a year.
- Acceptance: partner-channel SLA breach under 10% within two quarters of a pilot.

The business-case question is whether automating credit check, invoice, and payment clears a 9% discount rate at the assumed volume, and whether that same scope reaches the partner SLA line.

## Dataset

Seed 42 produces 8,000 cases and 50,767 events.

The 8,000 cases are the process sample. The business case applies their mean cost to a separate annual volume.

The business case uses 14,000 cases a year, a 5-year horizon, a 9% discount rate, and 10,000 Monte Carlo draws.

North America is stored as NAM. A default pandas read of data/cases.csv returns 4 region values and 0 null regions.

The starter bundle coded North America as `NA`. A default pandas read treats that token as null and drops the region. `NAM` keeps the same draw position in the generator and survives pandas and DuckDB.

Case-mix probabilities are direct 0.45, partner 0.30, and ecommerce 0.25; NAM 0.50, EMEA 0.25, APAC 0.15, and LATAM 0.10; complexity 1, 2, and 3 at 0.55, 0.32, and 0.13.

Order value is lognormal with underlying mean 9.2 and standard deviation 0.9, rounded to the cent. Cycle time depends on channel, region, complexity, and rework.

| File | Grain | Columns |
| --- | --- | --- |
| `data/cases.csv` | one row per case | `case_id`, `channel`, `region`, `deal_value`, `complexity`, `cycle_hours`, `touches`, `process_cost`, `sla_breach`, `variant` |
| `data/events.csv` | one row per touch, including rework | `case_id`, `stage`, `hours`, `channel`, `region` |

`sla_breach` is true when the unrounded cycle time is over the SLA. `variant` is the stage trace joined by `>`. The starter name `events_sample.csv` was the full event log; it is `data/events.csv` here.

Rounding event hours to 0.01 hours changes the SLA flag on 1 of 8,000 cases. Published breach rates use the case table. Scenario cuts use summed event hours.

## Methodology

Every case walks the six stages in order. A variant is that path plus any credit-check or invoice rework loops. The generator has no skipped stages and no out-of-order traces, so the variant count is the rework-count distribution.

The SLA limit is 240 hours.

Base mean hours by stage, before channel, region, and complexity factors, are quote 6, credit check 14, order entry 4, fulfilment 30, invoice 8, and payment 72. Each draw is Gamma(shape 2, scale base/2), which has mean equal to the base.

Channel time factors are direct 1.00, partner 1.45, and ecommerce 0.70. Region time factors are NAM 1.00, EMEA 1.15, APAC 1.30, and LATAM 1.25. Complexity levels 1, 2, and 3 scale time by 1.05, 1.30, and 1.55.

Credit-check rework probability is 0.16 x complexity / 1.6. Invoice rework probability is 0.13 x complexity / 1.6. Other stages do not rework. A rework wait is Gamma(shape 2, scale base/2) x 0.8, and further rework can repeat at the same probability.

Touch-cost assumptions per activity are quote $18, credit check $26, order entry $14, fulfilment $42, invoice $16, and payment $12.

Touch reduction is normal with mean 0.34 and standard deviation 0.07, clipped to 0.05-0.60. Cycle-time reduction is normal with mean 0.28 and standard deviation 0.06, clipped to 0.05-0.55. Adoption is Beta(8, 2).

Implementation cost is drawn from a normal distribution with mean $680,000 and standard deviation $90,000. Annual run cost is normal with mean $95,000 and standard deviation $12,000.

Each simulated year, operating savings equal annual process cost times touch reduction times adoption times that year's ramp. The carrying-cost term equals annual order value times cycle time in days times the cycle-time reduction times 8% divided by 365, times the same ramp. NPV subtracts implementation cost at year 0 and discounts the year's savings plus carrying cost minus run cost at the 9% rate. The Monte Carlo draw order is touch reduction, cycle-time reduction, adoption, implementation cost, then run cost, on the same seeded generator as the cases.

`sql/queries.sql` runs in DuckDB on the case and event tables. The script checks channel breach rates and total touch cost against the data frames before it writes `outputs/`.

## Cycle time and SLA

Median cycle time is 167.4 hours and the 90th percentile is 331.0 hours.

2,011 of 8,000 cases breach the 240-hour SLA (25.1%).

Partner breach is 1,226 of 2,386 cases (51.4%). Direct is 695 of 3,654 (19.0%) and ecommerce is 90 of 1,960 (4.6%).

The 95% Wilson interval for the partner breach rate is 49.4% to 53.4%.

![Cycle time distribution and channel densities against the 240-hour SLA](outputs/charts/cycle_time_sla.png)

| Channel | Cases | Breaches | Breach rate | 95% Wilson interval | Median hours | P90 hours |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| partner | 2,386 | 1,226 | 51.4% | 49.4% to 53.4% | 244.5 | 425.5 |
| direct | 3,654 | 695 | 19.0% | 17.8% to 20.3% | 163.6 | 287.8 |
| ecommerce | 1,960 | 90 | 4.6% | 3.8% to 5.6% | 115.3 | 201.8 |

| Region | Cases | Breaches | Breach rate | 95% Wilson interval | Median hours | P90 hours |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| APAC | 1,198 | 430 | 35.9% | 33.2% to 38.7% | 196.4 | 373.8 |
| LATAM | 785 | 250 | 31.8% | 28.7% to 35.2% | 187.6 | 365.2 |
| EMEA | 2,084 | 541 | 26.0% | 24.1% to 27.9% | 172.0 | 346.5 |
| NAM | 3,933 | 790 | 20.1% | 18.9% to 21.4% | 153.9 | 307.0 |

![SLA breach rate by channel and region](outputs/charts/sla_heatmap.png)

Channel and SLA breach are associated in this sample (chi-square 1385.7, 2 degrees of freedom, p < 0.0001, Cramer's V 0.42). With 8,000 synthetic cases, a small rate gap can clear this test, so Cramer's V is the effect size used here.

## Where the time and the cost sit

Payment has the longest mean duration at 101.8 hours per event.

Hours per case below include rework on that stage. Mean event duration, the bottleneck definition, treats each rework touch as its own activity (`outputs/tables/activity_hours.csv`).

![Share of cycle time and share of touch cost by stage](outputs/charts/time_and_cost_by_stage.png)

| Stage | Hours per case | Share of cycle time | Cost per case | Share of cost |
| --- | ---: | ---: | ---: | ---: |
| quote | 8.4 | 4.4% | $18.00 | 13.3% |
| credit_check | 21.9 | 11.4% | $31.10 | 23.0% |
| order_entry | 5.6 | 2.9% | $14.00 | 10.3% |
| fulfilment | 42.2 | 21.9% | $42.00 | 31.0% |
| invoice | 12.3 | 6.4% | $18.40 | 13.6% |
| payment | 101.8 | 53.0% | $12.00 | 8.9% |

Payment is a cheap long wait. Fulfilment is the expensive touch. A payment-matching pilot moves the SLA. The cost case moves only if credit-check, invoice, and payment touches actually disappear at the rate implied by the 34% total-cost assumption.

## Variants and rework

The event log contains 23 variants. The happy path is 5,895 of 8,000 cases (73.7%).

Rework is 5.45% of events and appears in 26.3% of cases.

Credit-check rework appears in 16.2% of cases and invoice rework appears in 12.6% of cases.

![Top trace variants by share of cases](outputs/charts/variant_concentration.png)

| Trace | Cases | Share | Median hours | Breach rate |
| --- | ---: | ---: | ---: | ---: |
| Happy path | 5,895 | 73.7% | 161.5 | 23.2% |
| credit rework x1 | 914 | 11.4% | 178.1 | 27.9% |
| invoice rework x1 | 692 | 8.6% | 177.0 | 27.5% |
| credit rework x2 | 146 | 1.8% | 202.8 | 37.0% |
| credit rework x1, invoice rework x1 | 128 | 1.6% | 203.9 | 36.7% |
| invoice rework x2 | 102 | 1.3% | 209.1 | 39.2% |
| credit rework x3 | 31 | 0.4% | 218.6 | 45.2% |
| credit rework x2, invoice rework x1 | 26 | 0.3% | 249.5 | 50.0% |
| All other variants | 66 | 0.8% |  |  |

The happy-path breach rate is already 23.2%. Clearing rework tightens the tail. It leaves the standard path, and the partner channel, over the SLA. Full traces are in `outputs/tables/variants.csv`.

## Partner SLA scenarios

The scenario multiplies stage hours by one minus the cut and recomputes breach from the summed event hours. In-scope stages are credit check, credit-check rework, invoice, invoice rework, and payment. The 28% row is the mean cycle-time assumption. The threshold row is the first 0.1 percentage-point cut at which partner breach is at or below 10%.

| Hour cut | Scope | Partner breach |
| ---: | --- | ---: |
| 0% | In-scope stages | 51.38% |
| 28% | In-scope stages | 33.11% |
| 61.3% | In-scope stages | 9.93% |
| 0% | Every stage | 51.38% |
| 28% | Every stage | 23.76% |
| 43.7% | Every stage | 9.97% |

## Automation business case

The sample mean process cost rounds to $135.49 per case. Annual process cost is $1,896,916, equal to the unrounded sample mean times 14,000, rounded to the dollar.

![Monte Carlo distribution of automation NPV](outputs/charts/npv_distribution.png)

Median simulated cash-flow payback is 1.62 years, and 99.9% of draws repay within 5 years.

The starter run-rate formula, using sample-mean implementation and run cost and excluding the ramp and the carrying cost, returns 1.62 years.

At the stated parameter means, holding the sample annual cost fixed, run-rate payback is 1.62 years on operating savings and 1.29 years once the carrying cost is included. With the adoption ramp, those paybacks are 1.95 and 1.61 years.

On this run the simulated median and the starter run-rate both round to 1.62 years. They are different definitions. The grid shows the ramp lengthening payback and the carrying cost shortening it.

| Definition | Operating savings (years) | With carrying cost (years) |
| --- | ---: | ---: |
| Run-rate at stated means | 1.62 | 1.29 |
| Ramped cash flows at stated means | 1.95 | 1.61 |
| Simulated median |  | 1.62 |
| Starter run-rate (sample means, operating savings only) | 1.62 |  |

The median NPV of the operating-savings slice is $811,506. The median NPV of the 8% carrying-cost slice is $382,538. These two medians are medians of slices and are not required to sum to the median NPV.

A 28% shorter cycle releases $1,311,045 of working-capital stock at the 14,000-case volume. The NPV includes the 8% carrying cost on that release and does not add the stock as a second cash inflow.

Deterministic NPV at the stated parameter means is $1,211,566 at 14,000 cases a year. At 50,000 cases a year, the volume named in the dashboard requirement, with implementation cost and run cost unchanged, that NPV is $7,025,777.

That 50,000-case figure is a volume sensitivity. It is not a timed dashboard test, and it holds implementation cost and run cost at their stated means while volume scales.

### What moves the NPV

One-way shocks move deterministic NPV, at the lower input then the higher input, from $835,745 to $1,587,386 for touch reduction and by the same amounts for adoption.

Touch reduction and adoption enter the savings formula as a product, so a 20% shock to either one, with the other held at its mean, is the same experiment. The two-way table is the view of that pair. Rows are adoption and columns are touch reduction, each at 0.8, 1.0, and 1.2 times the stated mean. Cycle-time reduction moves only the carrying-cost term, which is why its swing is short.

![Deterministic NPV when each input moves 20%](outputs/charts/sensitivity_tornado.png)

| Input shocked by 20% | NPV at the lower input | NPV at the higher input |
| --- | ---: | ---: |
| Touch reduction | $835,745 | $1,587,386 |
| Adoption | $835,745 | $1,587,386 |
| Cycle-time reduction | $1,135,169 | $1,287,962 |
| Implementation cost | $1,347,566 | $1,075,566 |
| Run cost | $1,285,469 | $1,137,662 |
| Discount rate | $1,308,201 | $1,121,997 |

![Deterministic NPV across touch reduction and adoption](outputs/charts/two_way_touch_adoption.png)

| Adoption | 0.272 | 0.340 | 0.408 |
| --- | ---: | ---: | ---: |
| 0.640 | $535,089 | $835,745 | $1,136,401 |
| 0.800 | $835,745 | $1,211,566 | $1,587,386 |
| 0.960 | $1,136,401 | $1,587,386 | $2,038,370 |

The centre cell is the deterministic NPV at the stated means, $1,211,566. The Monte Carlo median is $1,192,100. The gap is the difference between evaluating the formula at the stated means and taking the median of 10,000 clipped draws.

## Reproduce

Python 3.12. Versions for the committed outputs are under `environment` in `outputs/metrics.json`.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python analysis.py
pytest
```

`analysis.py` rewrites `data/`, `outputs/metrics.json`, `outputs/business_case.md`, `outputs/RESULTS.md`, the tables, and the charts. The random-number sequence in `generate()` and `simulate_business_case()` is the seeded contract.

## Layout

| Path | Role |
| --- | --- |
| `analysis.py` | Seeded generator, Monte Carlo, SQL checks, charts, and the sentences in this README |
| `sql/queries.sql` | Channel, region, stage, cost, and variant queries |
| `requirements.md` | Scenario specification from the starter bundle |
| `data/cases.csv`, `data/events.csv` | Synthetic case table and full event log |
| `outputs/metrics.json` | Machine-readable results of the run |
| `outputs/business_case.md` | Generated business-case note |
| `outputs/charts/` | Figures embedded above |
| `outputs/tables/` | CSV extracts, including the SQL result sets |
| `tests/test_analysis.py` | Seeded KPIs, payback definition, SQL reconciliation, README lock |

## Limitations

- The process model is a seeded generator with a fixed stage order. Rework exists only on credit check and invoice.
- Order value and cycle time are separate draws. The SLA result follows channel, region, complexity, and rework.
- The 34% touch reduction scales total process cost. The in-scope cost share is the check on whether that reduction can come from credit check, invoice, and payment.
- The working-capital term inside the NPV is the 8% carrying cost. The stock release is disclosed beside that term in the business-case section.
- 14,000 cases a year is an assumption. 50,000 is the volume named in the dashboard requirement, reused here only as a volume sensitivity.
- Chi-square on 8,000 cases will flag small rate gaps. Cramer's V is the effect size cited above.
- Role-based access and a timed dashboard remain open requirements in `requirements.md`.
