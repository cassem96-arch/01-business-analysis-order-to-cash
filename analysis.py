"""Order-to-cash process mining and automation business case.

Author: Elliot Cassem

Synthetic, seeded data for a methods demonstration. The figures describe this
generator, not a live order-to-cash operation.

Run from any working directory:

    pip install -r requirements.txt
    python analysis.py
    pytest

The random-number sequence inside generate() and simulate_business_case() is
the seeded contract. Do not insert draws into that sequence.
"""

from __future__ import annotations

import json
import platform
from pathlib import Path

import duckdb
import matplotlib
import scipy

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = ROOT / "outputs"
CHARTS = OUT / "charts"
TABLES = OUT / "tables"
FRAGMENTS = OUT / "fragments"
SQL_PATH = ROOT / "sql" / "queries.sql"

SEED = 42
N_CASES = 8000
N_SIMS = 10_000
ANNUAL_CASES = 14_000
NFR_VOLUME = 50_000
SLA_HOURS = 240.0
HORIZON = 5
DISCOUNT = 0.09
CARRYING_COST = 0.08
ACCEPTANCE_PARTNER_BREACH = 0.10

STAGES = ["quote", "credit_check", "order_entry", "fulfilment", "invoice", "payment"]
BASE_HOURS = {
    "quote": 6.0,
    "credit_check": 14.0,
    "order_entry": 4.0,
    "fulfilment": 30.0,
    "invoice": 8.0,
    "payment": 72.0,
}
COST_PER_TOUCH = {
    "quote": 18.0,
    "credit_check": 26.0,
    "order_entry": 14.0,
    "fulfilment": 42.0,
    "invoice": 16.0,
    "payment": 12.0,
}
CHANNEL_LEVELS = ["direct", "partner", "ecommerce"]
CHANNEL_P = [0.45, 0.30, 0.25]
CHANNEL_FACTOR = {"direct": 1.0, "partner": 1.45, "ecommerce": 0.7}
# NAM, not the token NA: pandas (and several other tools) read "NA" as null.
REGION_LEVELS = ["NAM", "EMEA", "APAC", "LATAM"]
REGION_P = [0.50, 0.25, 0.15, 0.10]
REGION_FACTOR = {"NAM": 1.0, "EMEA": 1.15, "APAC": 1.3, "LATAM": 1.25}
COMPLEXITY_LEVELS = [1, 2, 3]
COMPLEXITY_P = [0.55, 0.32, 0.13]
REWORK_P = {"credit_check": 0.16, "invoice": 0.13}
INSCOPE_STAGES = (
    "credit_check",
    "credit_check_rework",
    "invoice",
    "invoice_rework",
    "payment",
)
HAPPY_PATH = ">".join(STAGES)

TOUCH_REDUCTION_MEAN = 0.34
TOUCH_REDUCTION_SD = 0.07
TOUCH_REDUCTION_CLIP = (0.05, 0.60)
CYCLE_REDUCTION_MEAN = 0.28
CYCLE_REDUCTION_SD = 0.06
CYCLE_REDUCTION_CLIP = (0.05, 0.55)
ADOPTION_A = 8
ADOPTION_B = 2
IMPL_MEAN = 680_000.0
IMPL_SD = 90_000.0
RUN_MEAN = 95_000.0
RUN_SD = 12_000.0
RAMP_INTERCEPT = 0.45
RAMP_SLOPE = 0.28

CHANNEL_COLORS = {
    "partner": "#D55E00",
    "direct": "#0072B2",
    "ecommerce": "#009E73",
}
TIME_COLOR = "#0072B2"
COST_COLOR = "#E69F00"
ACCENT = "#D55E00"

CHART_FILES = (
    "time_and_cost_by_stage.png",
    "cycle_time_sla.png",
    "sla_heatmap.png",
    "variant_concentration.png",
    "npv_distribution.png",
    "sensitivity_tornado.png",
    "two_way_touch_adoption.png",
)


def ramp_for(year: int) -> float:
    return min(1.0, RAMP_INTERCEPT + RAMP_SLOPE * year)


def cashflow_payback(impl_cost: np.ndarray, yearly_benefits: np.ndarray) -> np.ndarray:
    """Undiscounted payback in years.

    yearly_benefits has shape (n, years) and column 0 is year 1.
    Draws that are still negative after the last year are NaN.
    """
    impl_cost = np.asarray(impl_cost, dtype=float)
    benefits = np.asarray(yearly_benefits, dtype=float)
    n, years = benefits.shape
    payback = np.full(n, np.nan)
    cum = -impl_cost.copy()
    done = cum >= 0
    payback[done] = 0.0
    for i in range(years):
        benefit = benefits[:, i]
        hit = (~done) & (benefit > 0) & ((cum + benefit) >= 0)
        payback[hit] = i + (-cum[hit] / benefit[hit])
        done = done | hit
        cum = cum + benefit
    return payback


def wilson_interval(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    phat = k / n
    z2 = z * z
    den = 1 + z2 / n
    centre = (phat + z2 / (2 * n)) / den
    margin = z * np.sqrt(phat * (1 - phat) / n + z2 / (4 * n * n)) / den
    return float(centre - margin), float(centre + margin)


def to_builtin(obj):
    if isinstance(obj, dict):
        return {str(k): to_builtin(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_builtin(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return to_builtin(obj.tolist())
    if isinstance(obj, np.floating):
        value = float(obj)
        return value if np.isfinite(value) else None
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, float):
        return obj if np.isfinite(obj) else None
    return obj


def pct(x: float, digits: int = 1) -> str:
    return f"{x * 100:.{digits}f}%"


def money(x: float) -> str:
    return f"${x:,.0f}"


def money_cents(x: float) -> str:
    return f"${x:,.2f}"


def num(x: float, digits: int = 1) -> str:
    return f"{x:.{digits}f}"


def count(x: float) -> str:
    return f"{int(x):,}"


def md_table(headers: list[str], rows: list[list[str]], aligns: list[str] | None = None) -> str:
    if aligns is None:
        aligns = ["---"] * len(headers)
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(aligns) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines) + "\n"


def generate(rng: np.random.Generator) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Seeded case and event population.

    RNG order matches the starter script: channel, region, deal size,
    complexity, then per-stage gamma waits and rework loops.
    """
    channel = rng.choice(CHANNEL_LEVELS, N_CASES, p=CHANNEL_P)
    region = rng.choice(REGION_LEVELS, N_CASES, p=REGION_P)
    deal = rng.lognormal(9.2, 0.9, N_CASES).round(2)
    complexity = rng.choice(COMPLEXITY_LEVELS, N_CASES, p=COMPLEXITY_P)
    chan_factor = np.array([CHANNEL_FACTOR[c] for c in channel])
    region_factor = np.array([REGION_FACTOR[r] for r in region])

    rows: list[tuple] = []
    case_rows: list[dict] = []
    for i in range(N_CASES):
        t = 0.0
        touches = 0
        cost = 0.0
        variant: list[str] = []
        scale = chan_factor[i] * region_factor[i] * (0.8 + 0.25 * complexity[i])
        for stage in STAGES:
            base = BASE_HOURS[stage]
            wait = rng.gamma(2.0, base / 2) * scale
            t += wait
            touches += 1
            cost += COST_PER_TOUCH[stage]
            variant.append(stage)
            rows.append((i, stage, round(wait, 2), channel[i], region[i]))
            p_rework = REWORK_P.get(stage, 0.0) * complexity[i] / 1.6
            while rng.random() < p_rework:
                rw = rng.gamma(2.0, base / 2) * 0.8
                t += rw
                touches += 1
                cost += COST_PER_TOUCH[stage]
                variant.append(stage + "_rework")
                rows.append((i, stage + "_rework", round(rw, 2), channel[i], region[i]))
        case_rows.append(
            dict(
                case_id=i,
                channel=channel[i],
                region=region[i],
                deal_value=deal[i],
                complexity=int(complexity[i]),
                cycle_hours=round(t, 2),
                touches=touches,
                process_cost=round(cost, 2),
                sla_breach=bool(t > SLA_HOURS),
                variant=">".join(variant),
            )
        )

    events = pd.DataFrame(rows, columns=["case_id", "stage", "hours", "channel", "region"])
    cases = pd.DataFrame(case_rows)
    return cases, events


def simulate_business_case(rng: np.random.Generator, cases: pd.DataFrame) -> dict[str, np.ndarray | float]:
    """10,000-draw NPV. Draw order matches the starter script."""
    annual_cost = float(cases["process_cost"].mean() * ANNUAL_CASES)
    mean_deal = float(cases["deal_value"].mean())
    mean_cycle_hours = cases["cycle_hours"].mean()

    touch_reduction = rng.normal(TOUCH_REDUCTION_MEAN, TOUCH_REDUCTION_SD, N_SIMS).clip(*TOUCH_REDUCTION_CLIP)
    cycle_reduction = rng.normal(CYCLE_REDUCTION_MEAN, CYCLE_REDUCTION_SD, N_SIMS).clip(*CYCLE_REDUCTION_CLIP)
    adoption = rng.beta(ADOPTION_A, ADOPTION_B, N_SIMS)
    impl_cost = rng.normal(IMPL_MEAN, IMPL_SD, N_SIMS)
    run_cost = rng.normal(RUN_MEAN, RUN_SD, N_SIMS)
    discount = DISCOUNT

    npv = -impl_cost.copy()
    wc_npv = np.zeros(N_SIMS)
    ops_npv = -impl_cost.copy()
    yearly: list[np.ndarray] = []
    for yr in range(1, HORIZON + 1):
        ramp = min(1.0, 0.45 + 0.28 * yr)
        saving = annual_cost * touch_reduction * adoption * ramp
        wc = (
            mean_deal
            * ANNUAL_CASES
            * (mean_cycle_hours / 24)
            * cycle_reduction
            * 0.08
            / 365
            * ramp
        )
        benefit = saving + wc - run_cost
        yearly.append(benefit)
        npv += benefit / (1 + discount) ** yr
        wc_npv += wc / (1 + discount) ** yr
        ops_npv += (saving - run_cost) / (1 + discount) ** yr

    yearly_benefits = np.column_stack(yearly)
    payback = cashflow_payback(impl_cost, yearly_benefits)
    finite = np.isfinite(payback)
    if float((~finite).mean()) >= 0.5:
        raise RuntimeError("Half or more of the draws do not repay within 5 years; median payback would be censored.")

    # Starter run-rate: sample-mean implementation and run cost, nominal 34% x 80%, no ramp, no carrying cost.
    run_rate = float(impl_cost.mean() / max(annual_cost * 0.34 * 0.8 - run_cost.mean(), 1))

    wc_unit = mean_deal * ANNUAL_CASES * (mean_cycle_hours / 24) * 0.08 / 365
    return {
        "annual_cost": annual_cost,
        "mean_deal": mean_deal,
        "mean_cycle_hours": float(mean_cycle_hours),
        "wc_unit": float(wc_unit),
        "npv": npv,
        "wc_npv": wc_npv,
        "ops_npv": ops_npv,
        "payback": payback,
        "payback_years_run_rate": run_rate,
        "impl_cost": impl_cost,
        "run_cost": run_cost,
    }


def operating_npv(annual_cost: float, tr: float = 0.34, ad: float = 0.8, ic: float = 680_000, rc: float = 95_000) -> float:
    """Starter sensitivity NPV: operating savings only, discount literal 1.09."""
    value = -ic
    for yr in range(1, HORIZON + 1):
        ramp = min(1.0, 0.45 + 0.28 * yr)
        value += (annual_cost * tr * ad * ramp - rc) / 1.09 ** yr
    return value


def full_npv(
    annual_cost: float,
    wc_unit: float,
    tr: float = TOUCH_REDUCTION_MEAN,
    ad: float = 0.8,
    ic: float = IMPL_MEAN,
    rc: float = RUN_MEAN,
    cr: float = CYCLE_REDUCTION_MEAN,
    discount: float = DISCOUNT,
) -> float:
    """Same cash-flow definition as the Monte Carlo, at fixed inputs."""
    value = -ic
    for yr in range(1, HORIZON + 1):
        ramp = ramp_for(yr)
        saving = annual_cost * tr * ad * ramp
        wc = wc_unit * cr * ramp
        value += (saving + wc - rc) / (1 + discount) ** yr
    return value


def definition_paybacks(annual_cost: float, wc_unit: float) -> dict[str, float]:
    """Payback at the stated parameter means, so the four definitions can be compared."""
    ic = IMPL_MEAN
    rc = RUN_MEAN
    tr = TOUCH_REDUCTION_MEAN
    ad = ADOPTION_A / (ADOPTION_A + ADOPTION_B)
    cr = CYCLE_REDUCTION_MEAN
    ops_net = annual_cost * tr * ad - rc
    full_net = annual_cost * tr * ad + wc_unit * cr - rc

    def ramped(include_wc: bool) -> float:
        flows = []
        for yr in range(1, HORIZON + 1):
            ramp = ramp_for(yr)
            saving = annual_cost * tr * ad * ramp
            wc = (wc_unit * cr * ramp) if include_wc else 0.0
            flows.append(saving + wc - rc)
        return float(cashflow_payback(np.array([ic]), np.array([flows]))[0])

    return {
        "run_rate_operating_only": ic / ops_net,
        "run_rate_with_carrying_cost": ic / full_net,
        "ramped_operating_only": ramped(False),
        "ramped_with_carrying_cost": ramped(True),
    }


def parent_of(stage: pd.Series) -> pd.Series:
    return stage.str.replace("_rework", "", regex=False)


def activity_summary(events: pd.DataFrame) -> pd.DataFrame:
    summary = (
        events.groupby("stage", sort=False)["hours"]
        .agg(events="count", mean_hours="mean", median_hours="median", total_hours="sum")
        .reset_index()
    )
    summary["mean_hours"] = summary["mean_hours"].astype(float)
    return summary.sort_values("mean_hours", ascending=False)


def parent_summary(cases: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    frame = events.copy()
    frame["parent"] = parent_of(frame["stage"])
    frame["touch_cost"] = frame["parent"].map(COST_PER_TOUCH)
    grouped = frame.groupby("parent", sort=False).agg(
        events=("hours", "count"),
        total_hours=("hours", "sum"),
        touch_cost=("touch_cost", "sum"),
    )
    n = len(cases)
    grouped["hours_per_case"] = grouped["total_hours"] / n
    grouped["cost_per_case"] = grouped["touch_cost"] / n
    grouped["time_share"] = grouped["total_hours"] / grouped["total_hours"].sum()
    grouped["cost_share"] = grouped["touch_cost"] / grouped["touch_cost"].sum()
    grouped = grouped.reindex(STAGES)
    return grouped.reset_index().rename(columns={"parent": "stage"})


def sla_frame(cases: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    rows = []
    for values, group in cases.groupby(keys, sort=False):
        if not isinstance(values, tuple):
            values = (values,)
        k = int(group["sla_breach"].sum())
        n = int(len(group))
        lo, hi = wilson_interval(k, n)
        record = dict(zip(keys, values))
        record.update(
            cases=n,
            breaches=k,
            breach_rate=k / n,
            wilson_low=lo,
            wilson_high=hi,
            median_hours=float(group["cycle_hours"].median()),
            p90_hours=float(group["cycle_hours"].quantile(0.9)),
        )
        rows.append(record)
    frame = pd.DataFrame(rows).sort_values("breach_rate", ascending=False)
    return frame


def variant_table(cases: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        cases.groupby("variant", sort=False)
        .agg(
            cases=("case_id", "count"),
            median_hours=("cycle_hours", "median"),
            breaches=("sla_breach", "sum"),
            mean_cost=("process_cost", "mean"),
        )
        .reset_index()
    )
    grouped["share"] = grouped["cases"] / grouped["cases"].sum()
    grouped["breach_rate"] = grouped["breaches"] / grouped["cases"]
    grouped["label"] = grouped["variant"].map(variant_label)
    grouped = grouped.sort_values(["cases", "variant"], ascending=[False, True]).reset_index(drop=True)
    # Disambiguate identical short labels, which happen once two traces share a rework count.
    counts = grouped["label"].value_counts()
    seen: dict[str, int] = {}
    labels = []
    for label in grouped["label"]:
        if counts[label] == 1:
            labels.append(label)
            continue
        seen[label] = seen.get(label, 0) + 1
        labels.append(f"{label} #{seen[label]}")
    grouped["label"] = labels
    return grouped


def variant_label(variant: str) -> str:
    parts = variant.split(">")
    credit = sum(part == "credit_check_rework" for part in parts)
    invoice = sum(part == "invoice_rework" for part in parts)
    if credit == 0 and invoice == 0:
        return "Happy path"
    bits = []
    if credit:
        bits.append(f"credit rework x{credit}")
    if invoice:
        bits.append(f"invoice rework x{invoice}")
    return ", ".join(bits)


def scenario_grid(cases: pd.DataFrame, events: pd.DataFrame) -> dict:
    case_id = events["case_id"].to_numpy()
    hours = events["hours"].to_numpy(dtype=float)
    n = int(cases["case_id"].max()) + 1
    total = np.bincount(case_id, weights=hours, minlength=n)
    inscope_mask = events["stage"].isin(INSCOPE_STAGES).to_numpy()
    inscope = np.bincount(case_id, weights=np.where(inscope_mask, hours, 0.0), minlength=n)
    partner = np.zeros(n, dtype=bool)
    partner[cases.loc[cases["channel"] == "partner", "case_id"].to_numpy()] = True
    official = np.zeros(n, dtype=bool)
    official[cases.loc[cases["sla_breach"], "case_id"].to_numpy()] = True
    mismatches = int(np.sum((total > SLA_HOURS) != official))

    def rates(scope_hours: np.ndarray, reductions: np.ndarray) -> np.ndarray:
        red = np.asarray(reductions, dtype=float)[:, None]
        cycle = total[None, :] - red * scope_hours[None, :]
        return (cycle[:, partner] > SLA_HOURS).mean(axis=1)

    grid = np.round(np.arange(0.0, 1.0 + 1e-9, 0.001), 3)

    def summarize(scope_hours: np.ndarray) -> dict:
        baseline = float(rates(scope_hours, np.array([0.0]))[0])
        at_mean = float(rates(scope_hours, np.array([CYCLE_REDUCTION_MEAN]))[0])
        curve = rates(scope_hours, grid)
        hits = np.where(curve <= ACCEPTANCE_PARTNER_BREACH)[0]
        threshold = None if len(hits) == 0 else float(grid[hits[0]])
        return {
            "event_hour_baseline": baseline,
            "at_mean_cycle_reduction": at_mean,
            "reduction_for_breach_at_or_below_10pct": threshold,
            "breach_at_threshold": None if threshold is None else float(rates(scope_hours, np.array([threshold]))[0]),
        }

    return {
        "sla_flag_mismatches_from_rounded_event_hours": mismatches,
        "inscope": summarize(inscope),
        "all_stages": summarize(total),
    }


def associations(cases: pd.DataFrame) -> dict:
    table = pd.crosstab(cases["channel"], cases["sla_breach"])
    chi2, p_value, dof, _expected = stats.chi2_contingency(table)
    n = int(table.to_numpy().sum())
    v = float(np.sqrt(chi2 / (n * (min(table.shape) - 1))))
    return {
        "chi_square": float(chi2),
        "dof": int(dof),
        "p_value": float(p_value),
        "cramers_v": v,
    }


def short_stage(name: str) -> str:
    return name.replace("_", " ").capitalize()


def headline_sentences(m: dict) -> list[str]:
    """Every sentence here is copied into the README and checked by pytest."""
    assumptions = m["assumptions"]
    counts = m["sla_counts_by_channel"]
    partner = counts["partner"]
    direct = counts["direct"]
    ecommerce = counts["ecommerce"]
    hot = m["hotspot"]
    parent = {row["stage"]: row for row in m["parent_stages"]}
    pay = parent["payment"]
    ful = parent["fulfilment"]
    grid = m["payback_definition_grid"]
    sens = m["sensitivity_npv_pm20pct"]
    rework = m["rework"]
    scen = m["scenario"]
    assoc = m["association"]
    ramps = assumptions["ramp_by_year"]
    first_full = next(year for year, ramp in enumerate(ramps, start=1) if ramp >= 1.0 - 1e-12)
    p_txt = "p < 0.0001" if assoc["p_value"] < 1e-4 else f"p = {assoc['p_value']:.4f}"
    censored = 1.0 - m["payback_within_5y_share"]
    if censored == 0:
        payback_sentence = (
            f"Every draw repays within 5 years. Median simulated cash-flow payback is "
            f"{m['payback_years_median']:.2f} years."
        )
    else:
        payback_sentence = (
            f"Median simulated cash-flow payback is {m['payback_years_median']:.2f} years, "
            f"and {pct(m['payback_within_5y_share'])} of draws repay within 5 years."
        )
    inscope_need = scen["inscope"]["reduction_for_breach_at_or_below_10pct"]
    all_need = scen["all_stages"]["reduction_for_breach_at_or_below_10pct"]
    inscope_clause = (
        "no cut of those hours brings partner breach to 10% or below"
        if inscope_need is None
        else (
            f"on a 0.1 percentage-point grid, partner breach is at or below 10% when those "
            f"in-scope hours are cut by {pct(inscope_need)}"
        )
    )
    all_clause = (
        "no uniform cut of every stage brings partner breach to 10% or below"
        if all_need is None
        else f"the same 10% line, applied to every stage, is reached at a {pct(all_need)} cut"
    )
    cost_factors = assumptions["touch_cost"]
    base_hours = assumptions["base_hours"]
    return [
        f"Seed {m['seed']} produces {m['n_cases']:,} cases and {m['n_events']:,} events.",
        (
            f"North America is stored as NAM. A default pandas read of data/cases.csv returns "
            f"{m['region_levels_on_default_pandas_read']} region values and "
            f"{m['region_nulls_on_default_pandas_read']} null regions."
        ),
        (
            f"Median cycle time is {m['median_cycle_hours']:.1f} hours and the 90th percentile is "
            f"{m['p90_cycle_hours']:.1f} hours."
        ),
        (
            f"{m['sla_breach_cases']:,} of {m['n_cases']:,} cases breach the {m['sla_hours']:.0f}-hour SLA "
            f"({pct(m['sla_breach_cases'] / m['n_cases'])})."
        ),
        (
            f"Partner breach is {partner['breaches']:,} of {partner['cases']:,} cases "
            f"({pct(partner['breaches'] / partner['cases'])}). Direct is {direct['breaches']:,} of "
            f"{direct['cases']:,} ({pct(direct['breaches'] / direct['cases'])}) and ecommerce is "
            f"{ecommerce['breaches']:,} of {ecommerce['cases']:,} "
            f"({pct(ecommerce['breaches'] / ecommerce['cases'])})."
        ),
        (
            f"The 95% Wilson interval for the partner breach rate is "
            f"{pct(m['wilson95_by_channel']['partner'][0])} to {pct(m['wilson95_by_channel']['partner'][1])}."
        ),
        (
            f"The highest channel-region breach rate is {hot['channel']} in {hot['region']}: "
            f"{hot['breaches']:,} of {hot['cases']:,} cases ({pct(hot['breaches'] / hot['cases'])})."
        ),
        (
            f"{short_stage(m['bottleneck_stage'])} has the longest mean duration at "
            f"{m['bottleneck_mean_hours']:.1f} hours per event."
        ),
        (
            f"Payment contributes {pct(pay['time_share'])} of cycle time and {pct(pay['cost_share'])} of touch cost. "
            f"Fulfilment contributes {pct(ful['time_share'])} of cycle time and {pct(ful['cost_share'])} of touch cost."
        ),
        (
            f"The event log contains {m['distinct_variants']} variants. The happy path is "
            f"{m['happy_path_cases']:,} of {m['n_cases']:,} cases ({pct(m['happy_path_cases'] / m['n_cases'])})."
        ),
        (
            f"Happy-path cases breach the SLA at {pct(rework['happy_path_breach_rate'])}. "
            f"Cases with at least one rework event breach it at {pct(rework['rework_case_breach_rate'])}."
        ),
        (
            f"Credit-check rework appears in {pct(rework['credit_rework_case_share'])} of cases and "
            f"invoice rework appears in {pct(rework['invoice_rework_case_share'])} of cases."
        ),
        (
            f"Rework is {pct(m['rework_event_share'], 2)} of events and appears in "
            f"{pct(rework['rework_case_share'])} of cases."
        ),
        (
            f"Channel and SLA breach are associated in this sample (chi-square {assoc['chi_square']:.1f}, "
            f"{assoc['dof']} degrees of freedom, {p_txt}, Cramer's V {assoc['cramers_v']:.2f}). "
            f"With {m['n_cases']:,} synthetic cases, a small rate gap can clear this test, so Cramer's V is the effect size used here."
        ),
        (
            f"The sample mean process cost rounds to {money_cents(m['mean_process_cost'])} per case. "
            f"Annual process cost is {money(m['annual_process_cost'])}, equal to the unrounded sample mean "
            f"times {m['annual_cases_assumed']:,}, rounded to the dollar."
        ),
        (
            f"Median automation NPV is {money(m['automation_npv_median'])} "
            f"(P10 {money(m['automation_npv_p10'])}, P90 {money(m['automation_npv_p90'])}). "
            f"NPV is positive in {pct(m['prob_npv_positive'])} of {m['n_sims']:,} draws."
        ),
        payback_sentence,
        (
            f"The starter run-rate formula, using sample-mean implementation and run cost and excluding "
            f"the ramp and the carrying cost, returns {m['payback_years_run_rate']:.2f} years."
        ),
        (
            f"At the stated parameter means, holding the sample annual cost fixed, run-rate payback is "
            f"{grid['run_rate_operating_only']:.2f} years on operating savings and "
            f"{grid['run_rate_with_carrying_cost']:.2f} years once the carrying cost is included. "
            f"With the adoption ramp, those paybacks are {grid['ramped_operating_only']:.2f} and "
            f"{grid['ramped_with_carrying_cost']:.2f} years."
        ),
        (
            f"The median NPV of the operating-savings slice is {money(m['npv_operating_slice_median'])}. "
            f"The median NPV of the 8% carrying-cost slice is {money(m['npv_wc_slice_median'])}. "
            f"These two medians are medians of slices and are not required to sum to the median NPV."
        ),
        (
            f"A 28% shorter cycle releases {money(m['wc_stock_at_28pct_cycle_cut'])} of working-capital stock "
            f"at the {m['annual_cases_assumed']:,}-case volume. The NPV includes the 8% carrying cost on that "
            f"release and does not add the stock as a second cash inflow."
        ),
        (
            f"Deterministic NPV at the stated parameter means is {money(m['deterministic_npv_at_means'])} "
            f"at {m['annual_cases_assumed']:,} cases a year. At {m['nfr_volume_cases']:,} cases a year, the volume "
            f"named in the dashboard requirement, with implementation cost and run cost unchanged, that NPV is "
            f"{money(m['deterministic_npv_at_nfr_volume'])}."
        ),
        (
            f"Credit check, invoice, and payment, including rework, are {pct(m['inscope_cost_share'])} of touch cost. "
            f"A 34% reduction in total process cost is {pct(m['implied_inscope_elimination'])} of that in-scope cost."
        ),
        (
            f"Cutting credit-check, invoice, and payment hours by 28% leaves partner breach at "
            f"{pct(scen['inscope']['at_mean_cycle_reduction'])} "
            f"(event-hour baseline {pct(scen['inscope']['event_hour_baseline'])}). "
            f"{inscope_clause[0].upper() + inscope_clause[1:]}. {all_clause[0].upper() + all_clause[1:]}."
        ),
        (
            f"Rounding event hours to 0.01 hours changes the SLA flag on "
            f"{scen['sla_flag_mismatches_from_rounded_event_hours']} of {m['n_cases']:,} cases. "
            f"Published breach rates use the case table. Scenario cuts use summed event hours."
        ),
        (
            f"One-way shocks move deterministic NPV, at the lower input then the higher input, from "
            f"{money(sens['tr'][0])} to {money(sens['tr'][1])} for touch reduction and by the same amounts for adoption."
        ),
        (
            f"The business case uses {m['annual_cases_assumed']:,} cases a year, a {m['horizon_years']}-year horizon, "
            f"a {pct(m['discount_rate'], 0)} discount rate, and {m['n_sims']:,} Monte Carlo draws."
        ),
        f"The SLA limit is {m['sla_hours']:.0f} hours.",
        (
            "Touch-cost assumptions per activity are "
            f"quote {money(cost_factors['quote'])}, credit check {money(cost_factors['credit_check'])}, "
            f"order entry {money(cost_factors['order_entry'])}, fulfilment {money(cost_factors['fulfilment'])}, "
            f"invoice {money(cost_factors['invoice'])}, and payment {money(cost_factors['payment'])}."
        ),
        (
            "Base mean hours by stage, before channel, region, and complexity factors, are "
            f"quote {base_hours['quote']:.0f}, credit check {base_hours['credit_check']:.0f}, "
            f"order entry {base_hours['order_entry']:.0f}, fulfilment {base_hours['fulfilment']:.0f}, "
            f"invoice {base_hours['invoice']:.0f}, and payment {base_hours['payment']:.0f}. "
            "Each draw is Gamma(shape 2, scale base/2), which has mean equal to the base."
        ),
        (
            "Channel time factors are direct 1.00, partner 1.45, and ecommerce 0.70. "
            "Region time factors are NAM 1.00, EMEA 1.15, APAC 1.30, and LATAM 1.25. "
            "Complexity levels 1, 2, and 3 scale time by 1.05, 1.30, and 1.55."
        ),
        (
            "Case-mix probabilities are direct 0.45, partner 0.30, and ecommerce 0.25; "
            "NAM 0.50, EMEA 0.25, APAC 0.15, and LATAM 0.10; "
            "complexity 1, 2, and 3 at 0.55, 0.32, and 0.13."
        ),
        (
            "Order value is lognormal with underlying mean 9.2 and standard deviation 0.9, rounded to the cent. "
            "Cycle time depends on channel, region, complexity, and rework."
        ),
        (
            "Credit-check rework probability is 0.16 x complexity / 1.6. "
            "Invoice rework probability is 0.13 x complexity / 1.6. "
            "Other stages do not rework. A rework wait is Gamma(shape 2, scale base/2) x 0.8, "
            "and further rework can repeat at the same probability."
        ),
        (
            "Touch reduction is normal with mean 0.34 and standard deviation 0.07, clipped to 0.05-0.60. "
            "Cycle-time reduction is normal with mean 0.28 and standard deviation 0.06, clipped to 0.05-0.55. "
            "Adoption is Beta(8, 2)."
        ),
        (
            "Implementation cost is drawn from a normal distribution with mean $680,000 and standard deviation $90,000. "
            "Annual run cost is normal with mean $95,000 and standard deviation $12,000."
        ),
        (
            f"The value model's ramp is {pct(ramps[0], 0)} in year 1 and full adoption in year {first_full}."
        ),
        (
            "The partner SLA test in the requirements is breach under 10% within two quarters of a pilot."
        ),
    ]


def channel_table_md(frame: pd.DataFrame) -> str:
    rows = []
    for record in frame.to_dict(orient="records"):
        rows.append(
            [
                str(record["channel"]),
                count(record["cases"]),
                count(record["breaches"]),
                pct(record["breach_rate"]),
                f"{pct(record['wilson_low'])} to {pct(record['wilson_high'])}",
                num(record["median_hours"]),
                num(record["p90_hours"]),
            ]
        )
    return md_table(
        ["Channel", "Cases", "Breaches", "Breach rate", "95% Wilson interval", "Median hours", "P90 hours"],
        rows,
        ["---", "---:", "---:", "---:", "---", "---:", "---:"],
    )


def region_table_md(frame: pd.DataFrame) -> str:
    rows = []
    for record in frame.to_dict(orient="records"):
        rows.append(
            [
                str(record["region"]),
                count(record["cases"]),
                count(record["breaches"]),
                pct(record["breach_rate"]),
                f"{pct(record['wilson_low'])} to {pct(record['wilson_high'])}",
                num(record["median_hours"]),
                num(record["p90_hours"]),
            ]
        )
    return md_table(
        ["Region", "Cases", "Breaches", "Breach rate", "95% Wilson interval", "Median hours", "P90 hours"],
        rows,
        ["---", "---:", "---:", "---:", "---", "---:", "---:"],
    )


def stage_table_md(frame: pd.DataFrame) -> str:
    rows = []
    ordered = frame.set_index("stage").loc[STAGES].reset_index()
    for record in ordered.to_dict(orient="records"):
        rows.append(
            [
                str(record["stage"]),
                num(record["hours_per_case"]),
                pct(record["time_share"]),
                money_cents(record["cost_per_case"]),
                pct(record["cost_share"]),
            ]
        )
    return md_table(
        ["Stage", "Hours per case", "Share of cycle time", "Cost per case", "Share of cost"],
        rows,
        ["---", "---:", "---:", "---:", "---:"],
    )


def variant_table_md(frame: pd.DataFrame) -> str:
    top = frame.head(8)
    rows = []
    for record in top.to_dict(orient="records"):
        rows.append(
            [
                str(record["label"]),
                count(record["cases"]),
                pct(record["share"]),
                num(record["median_hours"]),
                pct(record["breach_rate"]),
            ]
        )
    other = frame.iloc[8:]
    if len(other):
        rows.append(
            [
                "All other variants",
                count(other["cases"].sum()),
                pct(other["share"].sum()),
                "",
                "",
            ]
        )
    return md_table(
        ["Trace", "Cases", "Share", "Median hours", "Breach rate"],
        rows,
        ["---", "---:", "---:", "---:", "---:"],
    )


def payback_table_md(m: dict) -> str:
    grid = m["payback_definition_grid"]
    rows = [
        [
            "Run-rate at stated means",
            f"{grid['run_rate_operating_only']:.2f}",
            f"{grid['run_rate_with_carrying_cost']:.2f}",
        ],
        [
            "Ramped cash flows at stated means",
            f"{grid['ramped_operating_only']:.2f}",
            f"{grid['ramped_with_carrying_cost']:.2f}",
        ],
        [
            "Simulated median",
            "",
            f"{m['payback_years_median']:.2f}",
        ],
        [
            "Starter run-rate (sample means, operating savings only)",
            f"{m['payback_years_run_rate']:.2f}",
            "",
        ],
    ]
    return md_table(
        ["Definition", "Operating savings (years)", "With carrying cost (years)"],
        rows,
        ["---", "---:", "---:"],
    )


def sensitivity_table_md(m: dict) -> str:
    labels = {
        "tr": "Touch reduction",
        "ad": "Adoption",
        "cr": "Cycle-time reduction",
        "ic": "Implementation cost",
        "rc": "Run cost",
        "discount": "Discount rate",
    }
    rows = []
    for key, label in labels.items():
        low, high = m["sensitivity_npv_pm20pct"][key]
        rows.append([label, money(low), money(high)])
    return md_table(
        ["Input shocked by 20%", "NPV at the lower input", "NPV at the higher input"],
        rows,
        ["---", "---:", "---:"],
    )


def twoway_table_md(grid: dict) -> str:
    touch = grid["touch_reduction"]
    adoption = grid["adoption"]
    values = grid["npv"]
    headers = ["Adoption"] + [f"{value:.3f}" for value in touch]
    rows = []
    for i, ad in enumerate(adoption):
        rows.append([f"{ad:.3f}"] + [money(values[i][j]) for j in range(len(touch))])
    return md_table(headers, rows, ["---"] + ["---:"] * len(touch))


def scenario_table_md(m: dict) -> str:
    scen = m["scenario"]
    rows = [
        ["0%", "In-scope stages", pct(scen["inscope"]["event_hour_baseline"], 2)],
        ["28%", "In-scope stages", pct(scen["inscope"]["at_mean_cycle_reduction"], 2)],
    ]
    need = scen["inscope"]["reduction_for_breach_at_or_below_10pct"]
    if need is not None:
        rows.append([pct(need), "In-scope stages", pct(scen["inscope"]["breach_at_threshold"], 2)])
    rows.append(["0%", "Every stage", pct(scen["all_stages"]["event_hour_baseline"], 2)])
    rows.append(["28%", "Every stage", pct(scen["all_stages"]["at_mean_cycle_reduction"], 2)])
    all_need = scen["all_stages"]["reduction_for_breach_at_or_below_10pct"]
    if all_need is not None:
        rows.append([pct(all_need), "Every stage", pct(scen["all_stages"]["breach_at_threshold"], 2)])
    return md_table(
        ["Hour cut", "Scope", "Partner breach"],
        rows,
        ["---:", "---", "---:"],
    )


def write_fragments(m: dict, frames: dict) -> None:
    FRAGMENTS.mkdir(parents=True, exist_ok=True)
    parts = {
        "headlines.md": "\n\n".join(m["headlines"]) + "\n",
        "channel_table.md": channel_table_md(frames["by_channel"]),
        "region_table.md": region_table_md(frames["by_region"]),
        "stage_table.md": stage_table_md(frames["parent"]),
        "variant_table.md": variant_table_md(frames["variants"]),
        "payback_table.md": payback_table_md(m),
        "sensitivity_table.md": sensitivity_table_md(m),
        "twoway_table.md": twoway_table_md(m["two_way"]),
        "scenario_table.md": scenario_table_md(m),
    }
    for name, text in parts.items():
        (FRAGMENTS / name).write_text(text)


def write_tables(frames: dict) -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    frames["by_channel"].to_csv(TABLES / "sla_by_channel.csv", index=False)
    frames["by_region"].to_csv(TABLES / "sla_by_region.csv", index=False)
    frames["by_channel_region"].to_csv(TABLES / "sla_by_channel_region.csv", index=False)
    frames["activity"].to_csv(TABLES / "activity_hours.csv", index=False)
    frames["parent"].to_csv(TABLES / "stage_time_and_cost.csv", index=False)
    frames["variants"].to_csv(TABLES / "variants.csv", index=False)


def apply_style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "font.size": 11,
            "axes.titlesize": 13,
            "axes.labelsize": 11,
        }
    )


def save_fig(fig: plt.Figure, name: str) -> None:
    fig.savefig(CHARTS / name, dpi=140, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def write_charts(cases: pd.DataFrame, frames: dict, sim: dict, m: dict) -> None:
    CHARTS.mkdir(parents=True, exist_ok=True)
    apply_style()
    parent = frames["parent"].set_index("stage").loc[STAGES]
    pay = parent.loc["payment"]
    ful = parent.loc["fulfilment"]

    fig, axes = plt.subplots(1, 2, figsize=(10.2, 4.6), sharey=True)
    y = np.arange(len(STAGES))
    time_colors = [ACCENT if stage == "payment" else TIME_COLOR for stage in STAGES]
    cost_colors = [ACCENT if stage == "fulfilment" else COST_COLOR for stage in STAGES]
    axes[0].barh(y, parent["time_share"] * 100, color=time_colors)
    axes[1].barh(y, parent["cost_share"] * 100, color=cost_colors)
    axes[0].set_xlabel("Share of cycle time (%)")
    axes[1].set_xlabel("Share of touch cost (%)")
    axes[0].set_yticks(y, STAGES)
    axes[0].invert_yaxis()
    for ax, series in ((axes[0], parent["time_share"]), (axes[1], parent["cost_share"])):
        for i, value in enumerate(series):
            ax.text(value * 100 + 0.6, i, f"{value * 100:.1f}", va="center", fontsize=9)
        ax.set_xlim(0, max(series) * 100 * 1.18)
    fig.suptitle(
        f"Payment is {pay['time_share'] * 100:.1f}% of cycle time; "
        f"fulfilment is {ful['cost_share'] * 100:.1f}% of touch cost",
        y=1.02,
    )
    save_fig(fig, "time_and_cost_by_stage.png")

    fig, axes = plt.subplots(1, 2, figsize=(10.4, 4.4))
    axes[0].hist(cases["cycle_hours"], bins=40, color=TIME_COLOR, edgecolor="white")
    axes[0].axvline(SLA_HOURS, color=ACCENT, ls="--", label="240-hour SLA")
    axes[0].axvline(cases["cycle_hours"].median(), color="#009E73", ls="-", label="Median")
    axes[0].set_xlabel("Cycle time (hours)")
    axes[0].set_ylabel("Cases")
    axes[0].legend(frameon=False)
    axes[0].set_title("Cycle time against the SLA")
    bins = np.linspace(0, cases["cycle_hours"].quantile(0.99), 40)
    for channel in ["ecommerce", "direct", "partner"]:
        subset = cases.loc[cases["channel"] == channel, "cycle_hours"]
        axes[1].hist(
            subset,
            bins=bins,
            histtype="step",
            density=True,
            linewidth=1.8,
            color=CHANNEL_COLORS[channel],
            label=channel,
        )
    axes[1].axvline(SLA_HOURS, color=ACCENT, ls="--")
    axes[1].set_xlabel("Cycle time (hours)")
    axes[1].set_ylabel("Density")
    axes[1].legend(frameon=False, title="Channel")
    axes[1].set_title("Partner cases sit further past the SLA")
    save_fig(fig, "cycle_time_sla.png")

    heat = frames["by_channel_region"].pivot(index="channel", columns="region", values="breach_rate")
    counts = frames["by_channel_region"].pivot(index="channel", columns="region", values="cases")
    row_order = [c for c in ["partner", "direct", "ecommerce"] if c in heat.index]
    col_order = [r for r in ["APAC", "LATAM", "EMEA", "NAM"] if r in heat.columns]
    heat = heat.loc[row_order, col_order]
    counts = counts.loc[row_order, col_order]
    fig, ax = plt.subplots(figsize=(8.2, 4.2))
    image = ax.imshow(heat.to_numpy(), cmap="YlOrRd", vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(len(col_order)), col_order)
    ax.set_yticks(range(len(row_order)), row_order)
    for i in range(heat.shape[0]):
        for j in range(heat.shape[1]):
            rate = float(heat.iloc[i, j])
            n = int(counts.iloc[i, j])
            color = "white" if rate >= 0.45 else "black"
            ax.text(j, i, f"{rate * 100:.1f}%\nn={n:,}", ha="center", va="center", color=color, fontsize=9)
    ax.set_title(
        f"Highest SLA breach: {m['hotspot']['channel']} in {m['hotspot']['region']} "
        f"({m['hotspot']['breaches'] / m['hotspot']['cases'] * 100:.1f}%)"
    )
    fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04, label="Breach rate")
    save_fig(fig, "sla_heatmap.png")

    top = frames["variants"].head(8).iloc[::-1]
    fig, ax = plt.subplots(figsize=(9.2, 4.8))
    colors = [ACCENT if label.startswith("Happy") else TIME_COLOR for label in top["label"]]
    ax.barh(top["label"], top["share"] * 100, color=colors)
    for share, label in zip(top["share"], top["label"]):
        ax.text(share * 100 + 0.5, label, f"{share * 100:.1f}%", va="center", fontsize=9)
    ax.set_xlabel("Share of cases (%)")
    ax.set_xlim(0, top["share"].max() * 100 * 1.18)
    ax.set_title(f"{m['distinct_variants']} variants; the happy path is {m['happy_path_cases'] / m['n_cases'] * 100:.1f}% of cases")
    save_fig(fig, "variant_concentration.png")

    npv = np.asarray(sim["npv"], dtype=float)
    fig, ax = plt.subplots(figsize=(8.4, 4.4))
    ax.hist(npv / 1e6, bins=40, color=TIME_COLOR, edgecolor="white")
    ax.axvline(0, color=ACCENT, ls="--", label="NPV = 0")
    ax.axvline(np.median(npv) / 1e6, color="#009E73", label="Median")
    ax.axvline(np.quantile(npv, 0.1) / 1e6, color="#666666", ls=":", label="P10 and P90")
    ax.axvline(np.quantile(npv, 0.9) / 1e6, color="#666666", ls=":")
    ax.set_xlabel("NPV ($ millions)")
    ax.set_ylabel("Draws")
    ax.legend(frameon=False)
    ax.set_title(f"Automation NPV, {N_SIMS:,} draws (synthetic)")
    save_fig(fig, "npv_distribution.png")

    labels = {
        "tr": "Touch reduction",
        "ad": "Adoption",
        "cr": "Cycle-time reduction",
        "ic": "Implementation cost",
        "rc": "Run cost",
        "discount": "Discount rate",
    }
    swings = []
    for key, label in labels.items():
        low, high = m["sensitivity_npv_pm20pct"][key]
        swings.append((abs(high - low), label, low / 1e6, high / 1e6))
    swings.sort(reverse=True)
    fig, ax = plt.subplots(figsize=(9.0, 4.8))
    for i, (_swing, label, low, high) in enumerate(swings):
        ax.plot([low, high], [i, i], color=TIME_COLOR, lw=2)
        ax.scatter([low], [i], color=ACCENT, zorder=3, label="Input 20% lower" if i == 0 else None)
        ax.scatter([high], [i], color="#009E73", marker="s", zorder=3, label="Input 20% higher" if i == 0 else None)
    base = m["deterministic_npv_at_means"] / 1e6
    ax.axvline(base, color="#666666", ls="--", label="Base case")
    ax.set_yticks(range(len(swings)), [row[1] for row in swings])
    ax.invert_yaxis()
    ax.set_xlabel("Deterministic NPV ($ millions)")
    ax.set_title("NPV when each input moves 20%")
    ax.legend(frameon=False, loc="lower right")
    save_fig(fig, "sensitivity_tornado.png")

    touch = m["two_way"]["touch_reduction"]
    adoption = m["two_way"]["adoption"]
    values = np.array(m["two_way"]["npv"], dtype=float) / 1e6
    fig, ax = plt.subplots(figsize=(6.6, 4.4))
    image = ax.imshow(values, cmap="Blues", aspect="auto")
    ax.set_xticks(range(len(touch)), [f"{value:.3f}" for value in touch])
    ax.set_yticks(range(len(adoption)), [f"{value:.3f}" for value in adoption])
    ax.set_xlabel("Touch reduction")
    ax.set_ylabel("Adoption")
    for i in range(values.shape[0]):
        for j in range(values.shape[1]):
            ax.text(j, i, f"{values[i, j]:.2f}", ha="center", va="center", color="black", fontsize=10)
    ax.set_title("Deterministic NPV ($ millions)")
    fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
    save_fig(fig, "two_way_touch_adoption.png")


def split_sql(sql: str) -> list[tuple[str, str]]:
    named: list[tuple[str, str]] = []
    current_name = None
    buf: list[str] = []
    for line in sql.splitlines():
        stripped = line.strip()
        if stripped.startswith("-- name:"):
            current_name = stripped.split(":", 1)[1].strip()
            continue
        if stripped.startswith("--"):
            continue
        buf.append(line)
        if stripped.endswith(";"):
            statement = "\n".join(buf).strip().rstrip(";").strip()
            if statement:
                named.append((current_name or f"q{len(named) + 1}", statement))
            buf = []
            current_name = None
    return named


def run_sql(cases: pd.DataFrame, events: pd.DataFrame) -> dict[str, list[dict]]:
    statements = split_sql(SQL_PATH.read_text())
    connection = duckdb.connect()
    connection.register("cases", cases)
    connection.register("events", events)
    results: dict[str, list[dict]] = {}
    for name, statement in statements:
        frame = connection.execute(statement).fetchdf()
        frame.to_csv(TABLES / f"sql_{name}.csv", index=False)
        results[name] = to_builtin(frame.to_dict(orient="records"))
    connection.close()
    return results


def quality_checks(cases: pd.DataFrame, events: pd.DataFrame, sql_results: dict) -> None:
    reloaded = pd.read_csv(DATA / "cases.csv")
    if int(reloaded["region"].isna().sum()) != 0:
        raise RuntimeError("Default pandas read turned a region code into null. NAM must stay a region.")
    if set(reloaded["region"].dropna().unique()) != set(REGION_LEVELS):
        raise RuntimeError(f"Unexpected region levels after a default pandas read: {set(reloaded['region'].dropna().unique())}")

    csv_regions = duckdb.sql(
        f"SELECT region, COUNT(*) AS n FROM read_csv_auto('{DATA / 'cases.csv'}') GROUP BY 1"
    ).fetchdf()
    if int(csv_regions["region"].isna().sum()) != 0:
        raise RuntimeError("DuckDB read of data/cases.csv produced a null region.")

    cost = parent_of(events["stage"]).map(COST_PER_TOUCH)
    cost_by_case = cost.groupby(events["case_id"]).sum()
    if int((cost_by_case - cases.set_index("case_id")["process_cost"]).abs().max() != 0):
        raise RuntimeError("Event touch cost does not reconcile to case process cost.")
    touches = events.groupby("case_id").size()
    if int((touches - cases.set_index("case_id")["touches"]).abs().max() != 0):
        raise RuntimeError("Event counts do not reconcile to case touches.")
    hours = events.groupby("case_id")["hours"].sum()
    gap = float((hours - cases.set_index("case_id")["cycle_hours"]).abs().max())
    if gap > 0.05:
        raise RuntimeError(f"Summed event hours differ from case cycle time by up to {gap} hours.")

    sql_channel = {row["channel"]: float(row["breach_rate"]) for row in sql_results["sla_by_channel"]}
    pandas_channel = cases.groupby("channel")["sla_breach"].mean().to_dict()
    for channel, rate in pandas_channel.items():
        if abs(sql_channel[channel] - float(rate)) > 1e-9:
            raise RuntimeError(f"SQL breach rate for {channel} does not match the case table.")

    sql_cost = sum(float(row["touch_cost"]) for row in sql_results["parent_stage_cost"])
    if abs(sql_cost - float(cases["process_cost"].sum())) > 1e-6:
        raise RuntimeError("SQL touch cost does not match the case-table total.")


def write_reports(m: dict) -> None:
    metrics_path = OUT / "metrics.json"
    metrics_path.write_text(json.dumps(m, indent=2) + "\n")
    (OUT / "sql_results.json").write_text(json.dumps(m["sql_results"], indent=2) + "\n")
    headline_block = "\n\n".join(m["headlines"])
    fragments = "\n\n".join((FRAGMENTS / name).read_text().strip() for name in (
        "channel_table.md",
        "region_table.md",
        "stage_table.md",
        "variant_table.md",
        "scenario_table.md",
        "payback_table.md",
        "sensitivity_table.md",
        "twoway_table.md",
    ))
    results = (
        "# Results (synthetic)\n\n"
        "Generated by `analysis.py`. These figures describe the seeded synthetic process.\n\n"
        "## Headlines\n\n"
        + headline_block
        + "\n\n## Tables\n\n"
        + fragments
        + "\n\n## Metrics\n\n```json\n"
        + json.dumps({k: v for k, v in m.items() if k != "sql_results"}, indent=2)
        + "\n```\n"
    )
    (OUT / "RESULTS.md").write_text(results)
    business = (
        "# Automation business case (synthetic)\n\n"
        "Author: Elliot Cassem\n\n"
        "Generated by `analysis.py`. This is a methods demonstration on seeded synthetic data.\n\n"
        "## Findings\n\n"
        + headline_block
        + "\n\n## Tables\n\n"
        + fragments
        + "\n"
    )
    (OUT / "business_case.md").write_text(business)
    (OUT / "headlines.txt").write_text("\n".join(m["headlines"]) + "\n")


def build_metrics(cases: pd.DataFrame, events: pd.DataFrame, sim: dict, frames: dict, sql_results: dict) -> dict:
    activity = frames["activity"]
    bottleneck_row = activity.iloc[0]
    parent_rows = frames["parent"].to_dict(orient="records")
    parent_index = {row["stage"]: row for row in parent_rows}
    inscope_cost = sum(parent_index[stage]["touch_cost"] for stage in ("credit_check", "invoice", "payment"))
    total_cost = sum(row["touch_cost"] for row in parent_rows)
    inscope_share = inscope_cost / total_cost

    by_channel = frames["by_channel"]
    counts = {
        row["channel"]: {"cases": int(row["cases"]), "breaches": int(row["breaches"])}
        for row in by_channel.to_dict(orient="records")
    }
    wilson = {
        row["channel"]: [float(row["wilson_low"]), float(row["wilson_high"])]
        for row in by_channel.to_dict(orient="records")
    }
    rounded_channel = cases.groupby("channel")["sla_breach"].mean().round(3).to_dict()

    hot_row = frames["by_channel_region"].iloc[0]
    rework_events = events["stage"].str.contains("rework")
    case_rework = rework_events.groupby(events["case_id"]).any()
    credit_cases = events["stage"].eq("credit_check_rework").groupby(events["case_id"]).any()
    invoice_cases = events["stage"].eq("invoice_rework").groupby(events["case_id"]).any()
    happy = cases["variant"].eq(HAPPY_PATH)
    rework_case_ids = set(events.loc[rework_events, "case_id"])
    rework_cases = cases["case_id"].isin(rework_case_ids)

    annual_cost = float(sim["annual_cost"])
    wc_unit = float(sim["wc_unit"])
    ops_sens = {
        key: [round(operating_npv(annual_cost, **{key: base * 0.8})), round(operating_npv(annual_cost, **{key: base * 1.2}))]
        for key, base in (("tr", 0.34), ("ad", 0.8), ("ic", 680_000), ("rc", 95_000))
    }
    full_inputs = {
        "tr": TOUCH_REDUCTION_MEAN,
        "ad": ADOPTION_A / (ADOPTION_A + ADOPTION_B),
        "cr": CYCLE_REDUCTION_MEAN,
        "ic": IMPL_MEAN,
        "rc": RUN_MEAN,
        "discount": DISCOUNT,
    }
    full_sens = {}
    for key, base in full_inputs.items():
        low = full_npv(annual_cost, wc_unit, **{**full_inputs, key: base * 0.8})
        high = full_npv(annual_cost, wc_unit, **{**full_inputs, key: base * 1.2})
        full_sens[key] = [round(low), round(high)]

    touch_grid = [TOUCH_REDUCTION_MEAN * factor for factor in (0.8, 1.0, 1.2)]
    adoption_grid = [full_inputs["ad"] * factor for factor in (0.8, 1.0, 1.2)]
    two_way = [
        [round(full_npv(annual_cost, wc_unit, **{**full_inputs, "tr": tr, "ad": ad})) for tr in touch_grid]
        for ad in adoption_grid
    ]
    grid = definition_paybacks(annual_cost, wc_unit)
    det = round(full_npv(annual_cost, wc_unit))
    scale = NFR_VOLUME / ANNUAL_CASES
    det_nfr = round(full_npv(annual_cost * scale, wc_unit * scale))
    wc_stock = round(wc_unit * CYCLE_REDUCTION_MEAN / CARRYING_COST)

    npv = np.asarray(sim["npv"])
    payback = np.asarray(sim["payback"])
    top_share = float(cases["variant"].value_counts(normalize=True).iloc[0])
    scenario = scenario_grid(cases, events)
    assoc = associations(cases)

    # Adoption mean of Beta(8, 2) is 0.8. Store the exact fraction used as the stated mean.
    metrics = {
        "synthetic": True,
        "author": "Elliot Cassem",
        "seed": SEED,
        "n_cases": int(len(cases)),
        "n_events": int(len(events)),
        "annual_cases_assumed": ANNUAL_CASES,
        "nfr_volume_cases": NFR_VOLUME,
        "sla_hours": SLA_HOURS,
        "horizon_years": HORIZON,
        "discount_rate": DISCOUNT,
        "n_sims": N_SIMS,
        "median_cycle_hours": round(float(cases["cycle_hours"].median()), 1),
        "p90_cycle_hours": round(float(cases["cycle_hours"].quantile(0.9)), 1),
        "mean_cycle_hours": float(cases["cycle_hours"].mean()),
        "sla_breach_rate": round(float(cases["sla_breach"].mean()), 4),
        "sla_breach_cases": int(cases["sla_breach"].sum()),
        "rework_event_share": round(float(rework_events.mean()), 4),
        "distinct_variants": int(cases["variant"].nunique()),
        "top_variant_share": round(top_share, 4),
        "top_variant": HAPPY_PATH,
        "happy_path_cases": int(happy.sum()),
        "bottleneck_stage": str(bottleneck_row["stage"]),
        "bottleneck_definition": "highest mean event duration",
        "bottleneck_mean_hours": float(bottleneck_row["mean_hours"]),
        "mean_process_cost": round(float(cases["process_cost"].mean()), 2),
        "annual_process_cost": round(annual_cost),
        "automation_npv_median": round(float(np.median(npv))),
        "automation_npv_p10": round(float(np.quantile(npv, 0.1))),
        "automation_npv_p90": round(float(np.quantile(npv, 0.9))),
        "prob_npv_positive": round(float((npv > 0).mean()), 3),
        "payback_years_median": round(float(np.nanmedian(payback)), 2),
        "payback_within_5y_share": float(np.isfinite(payback).mean()),
        "payback_years_run_rate": round(float(sim["payback_years_run_rate"]), 2),
        "payback_definition_grid": {key: round(float(value), 2) for key, value in grid.items()},
        "npv_operating_slice_median": round(float(np.median(sim["ops_npv"]))),
        "npv_wc_slice_median": round(float(np.median(sim["wc_npv"]))),
        "wc_stock_at_28pct_cycle_cut": int(wc_stock),
        "deterministic_npv_at_means": int(det),
        "deterministic_npv_at_nfr_volume": int(det_nfr),
        "sensitivity_npv_pm20pct": full_sens,
        "sensitivity_operating_only_pm20pct": {key: [int(a), int(b)] for key, (a, b) in ops_sens.items()},
        "sensitivity_value_order": "Each pair is [NPV at a 20% lower input, NPV at a 20% higher input].",
        "two_way": {
            "touch_reduction": touch_grid,
            "adoption": adoption_grid,
            "npv": two_way,
            "note": "Rows are adoption, columns are touch reduction, both at 0.8x, 1.0x, and 1.2x the stated mean. Other inputs stay at their stated means.",
        },
        "sla_breach_by_channel": {str(k): float(v) for k, v in rounded_channel.items()},
        "sla_counts_by_channel": counts,
        "wilson95_by_channel": wilson,
        "hotspot": {
            "channel": str(hot_row["channel"]),
            "region": str(hot_row["region"]),
            "cases": int(hot_row["cases"]),
            "breaches": int(hot_row["breaches"]),
            "breach_rate": float(hot_row["breach_rate"]),
        },
        "inscope_cost_share": float(inscope_share),
        "implied_inscope_elimination": float(TOUCH_REDUCTION_MEAN / inscope_share),
        "parent_stages": [
            {
                "stage": str(row["stage"]),
                "hours_per_case": float(row["hours_per_case"]),
                "time_share": float(row["time_share"]),
                "cost_per_case": float(row["cost_per_case"]),
                "cost_share": float(row["cost_share"]),
                "touch_cost": float(row["touch_cost"]),
            }
            for row in parent_rows
        ],
        "rework": {
            "rework_case_share": float(case_rework.mean()),
            "rework_case_breach_rate": float(cases.loc[rework_cases, "sla_breach"].mean()),
            "happy_path_breach_rate": float(cases.loc[happy, "sla_breach"].mean()),
            "credit_rework_case_share": float(credit_cases.mean()),
            "invoice_rework_case_share": float(invoice_cases.mean()),
        },
        "scenario": scenario,
        "association": assoc,
        "region_nulls_on_default_pandas_read": int(pd.read_csv(DATA / "cases.csv")["region"].isna().sum()),
        "region_levels_on_default_pandas_read": int(pd.read_csv(DATA / "cases.csv")["region"].nunique(dropna=True)),
        "assumptions": {
            "touch_cost": COST_PER_TOUCH,
            "base_hours": BASE_HOURS,
            "channel_factor": CHANNEL_FACTOR,
            "region_factor": REGION_FACTOR,
            "ramp_by_year": [ramp_for(year) for year in range(1, HORIZON + 1)],
            "carrying_cost": CARRYING_COST,
            "acceptance_partner_breach": ACCEPTANCE_PARTNER_BREACH,
        },
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "matplotlib": matplotlib.__version__,
            "scipy": scipy.__version__,
            "duckdb": duckdb.__version__,
        },
        "sql_results": sql_results,
    }
    return to_builtin(metrics)


def main() -> dict:
    DATA.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(SEED)
    cases, events = generate(rng)
    sim = simulate_business_case(rng, cases)

    cases.to_csv(DATA / "cases.csv", index=False)
    events.to_csv(DATA / "events.csv", index=False)

    frames = {
        "activity": activity_summary(events),
        "parent": parent_summary(cases, events),
        "by_channel": sla_frame(cases, ["channel"]),
        "by_region": sla_frame(cases, ["region"]),
        "by_channel_region": sla_frame(cases, ["channel", "region"]),
        "variants": variant_table(cases),
    }
    write_tables(frames)
    sql_results = run_sql(cases, events)
    quality_checks(cases, events, sql_results)

    metrics = build_metrics(cases, events, sim, frames, sql_results)
    metrics["headlines"] = headline_sentences(metrics)
    # sql_results is large and already stored beside metrics. Keep it in the returned
    # object and in sql_results.json; drop it from metrics.json so the KPI file stays readable.
    write_charts(cases, frames, sim, metrics)
    write_fragments(metrics, frames)
    sql_payload = metrics.pop("sql_results")
    metrics_for_disk = dict(metrics)
    metrics["sql_results"] = sql_payload
    (OUT / "sql_results.json").write_text(json.dumps(sql_payload, indent=2) + "\n")
    # write_reports expects sql_results on the object and also writes metrics.json.
    # Write metrics.json without the SQL dump, then let write_reports rewrite reports.
    (OUT / "metrics.json").write_text(json.dumps(metrics_for_disk, indent=2) + "\n")
    write_reports(metrics)
    # write_reports rewrites metrics.json including sql_results. Put the readable file back.
    (OUT / "metrics.json").write_text(json.dumps(metrics_for_disk, indent=2) + "\n")

    print("\n".join(metrics["headlines"]))
    print(f"\nWrote {OUT / 'metrics.json'}")
    return metrics_for_disk


if __name__ == "__main__":
    main()
