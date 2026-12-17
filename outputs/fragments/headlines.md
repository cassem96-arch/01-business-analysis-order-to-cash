Seed 42 produces 8,000 cases and 50,767 events.

North America is stored as NAM. A default pandas read of data/cases.csv returns 4 region values and 0 null regions.

Median cycle time is 167.4 hours and the 90th percentile is 331.0 hours.

2,011 of 8,000 cases breach the 240-hour SLA (25.1%).

Partner breach is 1,226 of 2,386 cases (51.4%). Direct is 695 of 3,654 (19.0%) and ecommerce is 90 of 1,960 (4.6%).

The 95% Wilson interval for the partner breach rate is 49.4% to 53.4%.

The highest channel-region breach rate is partner in APAC: 243 of 357 cases (68.1%).

Payment has the longest mean duration at 101.8 hours per event.

Payment contributes 53.0% of cycle time and 8.9% of touch cost. Fulfilment contributes 21.9% of cycle time and 31.0% of touch cost.

The event log contains 23 variants. The happy path is 5,895 of 8,000 cases (73.7%).

Happy-path cases breach the SLA at 23.2%. Cases with at least one rework event breach it at 30.6%.

Credit-check rework appears in 16.2% of cases and invoice rework appears in 12.6% of cases.

Rework is 5.45% of events and appears in 26.3% of cases.

Channel and SLA breach are associated in this sample (chi-square 1385.7, 2 degrees of freedom, p < 0.0001, Cramer's V 0.42). With 8,000 synthetic cases, a small rate gap can clear this test, so Cramer's V is the effect size used here.

The sample mean process cost rounds to $135.49 per case. Annual process cost is $1,896,916, equal to the unrounded sample mean times 14,000, rounded to the dollar.

Median automation NPV is $1,192,100 (P10 $572,628, P90 $1,860,159). NPV is positive in 99.5% of 10,000 draws.

Median simulated cash-flow payback is 1.62 years, and 99.9% of draws repay within 5 years.

The starter run-rate formula, using sample-mean implementation and run cost and excluding the ramp and the carrying cost, returns 1.62 years.

At the stated parameter means, holding the sample annual cost fixed, run-rate payback is 1.62 years on operating savings and 1.29 years once the carrying cost is included. With the adoption ramp, those paybacks are 1.95 and 1.61 years.

The median NPV of the operating-savings slice is $811,506. The median NPV of the 8% carrying-cost slice is $382,538. These two medians are medians of slices and are not required to sum to the median NPV.

A 28% shorter cycle releases $1,311,045 of working-capital stock at the 14,000-case volume. The NPV includes the 8% carrying cost on that release and does not add the stock as a second cash inflow.

Deterministic NPV at the stated parameter means is $1,211,566 at 14,000 cases a year. At 50,000 cases a year, the volume named in the dashboard requirement, with implementation cost and run cost unchanged, that NPV is $7,025,777.

Credit check, invoice, and payment, including rework, are 45.4% of touch cost. A 34% reduction in total process cost is 74.9% of that in-scope cost.

Cutting credit-check, invoice, and payment hours by 28% leaves partner breach at 33.1% (event-hour baseline 51.4%). On a 0.1 percentage-point grid, partner breach is at or below 10% when those in-scope hours are cut by 61.3%. The same 10% line, applied to every stage, is reached at a 43.7% cut.

Rounding event hours to 0.01 hours changes the SLA flag on 1 of 8,000 cases. Published breach rates use the case table. Scenario cuts use summed event hours.

One-way shocks move deterministic NPV, at the lower input then the higher input, from $835,745 to $1,587,386 for touch reduction and by the same amounts for adoption.

The business case uses 14,000 cases a year, a 5-year horizon, a 9% discount rate, and 10,000 Monte Carlo draws.

The SLA limit is 240 hours.

Touch-cost assumptions per activity are quote $18, credit check $26, order entry $14, fulfilment $42, invoice $16, and payment $12.

Base mean hours by stage, before channel, region, and complexity factors, are quote 6, credit check 14, order entry 4, fulfilment 30, invoice 8, and payment 72. Each draw is Gamma(shape 2, scale base/2), which has mean equal to the base.

Channel time factors are direct 1.00, partner 1.45, and ecommerce 0.70. Region time factors are NAM 1.00, EMEA 1.15, APAC 1.30, and LATAM 1.25. Complexity levels 1, 2, and 3 scale time by 1.05, 1.30, and 1.55.

Case-mix probabilities are direct 0.45, partner 0.30, and ecommerce 0.25; NAM 0.50, EMEA 0.25, APAC 0.15, and LATAM 0.10; complexity 1, 2, and 3 at 0.55, 0.32, and 0.13.

Order value is lognormal with underlying mean 9.2 and standard deviation 0.9, rounded to the cent. Cycle time depends on channel, region, complexity, and rework.

Credit-check rework probability is 0.16 x complexity / 1.6. Invoice rework probability is 0.13 x complexity / 1.6. Other stages do not rework. A rework wait is Gamma(shape 2, scale base/2) x 0.8, and further rework can repeat at the same probability.

Touch reduction is normal with mean 0.34 and standard deviation 0.07, clipped to 0.05-0.60. Cycle-time reduction is normal with mean 0.28 and standard deviation 0.06, clipped to 0.05-0.55. Adoption is Beta(8, 2).

Implementation cost is drawn from a normal distribution with mean $680,000 and standard deviation $90,000. Annual run cost is normal with mean $95,000 and standard deviation $12,000.

The value model's ramp is 73% in year 1 and full adoption in year 2.

The partner SLA test in the requirements is breach under 10% within two quarters of a pilot.
