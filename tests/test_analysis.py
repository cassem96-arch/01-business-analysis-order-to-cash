"""Checks that the seeded run, the SQL, and the README stay on the same figures."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import analysis

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def metrics():
    return analysis.main()


def test_starter_kpis_are_unchanged(metrics):
    assert metrics["n_cases"] == 8000
    assert metrics["n_events"] == 50767
    assert metrics["median_cycle_hours"] == 167.4
    assert metrics["p90_cycle_hours"] == 331.0
    assert metrics["sla_breach_rate"] == 0.2514
    assert metrics["rework_event_share"] == 0.0545
    assert metrics["distinct_variants"] == 23
    assert metrics["top_variant_share"] == 0.7369
    assert metrics["bottleneck_stage"] == "payment"
    assert metrics["mean_process_cost"] == 135.49
    assert metrics["annual_process_cost"] == 1896916
    assert metrics["automation_npv_median"] == 1192100
    assert metrics["automation_npv_p10"] == 572628
    assert metrics["automation_npv_p90"] == 1860159
    assert metrics["prob_npv_positive"] == 0.995
    assert metrics["payback_years_run_rate"] == 1.62
    assert metrics["sla_breach_by_channel"] == {
        "direct": 0.19,
        "ecommerce": 0.046,
        "partner": 0.514,
    }


def test_operating_sensitivity_matches_starter(metrics):
    assert metrics["sensitivity_operating_only_pm20pct"] == {
        "tr": [453765, 1205406],
        "ad": [453765, 1205406],
        "ic": [965585, 693585],
        "rc": [903489, 755682],
    }


def test_full_sensitivity_adds_the_same_carrying_cost(metrics):
    full = metrics["sensitivity_npv_pm20pct"]
    operating = metrics["sensitivity_operating_only_pm20pct"]
    shifts = []
    for key in ("tr", "ad", "ic", "rc"):
        for full_value, operating_value in zip(full[key], operating[key]):
            shifts.append(full_value - operating_value)
    assert max(shifts) - min(shifts) <= 1
    assert full["tr"] == full["ad"]
    assert full["tr"][1] > full["tr"][0]
    assert full["cr"][1] > full["cr"][0]
    assert full["ic"][1] < full["ic"][0]
    assert full["rc"][1] < full["rc"][0]
    assert full["discount"][1] < full["discount"][0]


def test_cashflow_payback_crosses_during_year_two():
    payback = analysis.cashflow_payback(np.array([100.0]), np.array([[40.0, 90.0]]))
    assert payback[0] == pytest.approx(1 + 60 / 90)


def test_cashflow_payback_is_nan_when_the_horizon_stays_negative():
    payback = analysis.cashflow_payback(np.array([100.0]), np.array([[10.0, 10.0]]))
    assert np.isnan(payback[0])


def test_region_code_survives_a_default_pandas_read(metrics):
    cases = pd.read_csv(ROOT / "data" / "cases.csv")
    events = pd.read_csv(ROOT / "data" / "events.csv")
    assert int(cases["region"].isna().sum()) == 0
    assert int(events["region"].isna().sum()) == 0
    assert set(cases["region"]) == {"NAM", "EMEA", "APAC", "LATAM"}
    assert "NA" not in set(cases["region"])
    region_counts = cases["region"].value_counts().to_dict()
    assert region_counts["NAM"] > region_counts["EMEA"]


def test_case_event_reconciliation(metrics):
    cases = pd.read_csv(ROOT / "data" / "cases.csv")
    events = pd.read_csv(ROOT / "data" / "events.csv")
    parent = events["stage"].str.replace("_rework", "", regex=False)
    cost = parent.map(analysis.COST_PER_TOUCH).groupby(events["case_id"]).sum()
    assert (cost - cases.set_index("case_id")["process_cost"]).abs().max() == 0
    touches = events.groupby("case_id").size()
    assert (touches - cases.set_index("case_id")["touches"]).abs().max() == 0
    raw_mean = float(cases["process_cost"].mean())
    assert round(raw_mean * analysis.ANNUAL_CASES) == metrics["annual_process_cost"]


def test_partner_sla_gap_and_threshold(metrics):
    inscope = metrics["scenario"]["inscope"]
    assert inscope["at_mean_cycle_reduction"] > analysis.ACCEPTANCE_PARTNER_BREACH
    assert inscope["breach_at_threshold"] <= analysis.ACCEPTANCE_PARTNER_BREACH
    assert metrics["scenario"]["all_stages"]["breach_at_threshold"] <= analysis.ACCEPTANCE_PARTNER_BREACH
    assert metrics["payback_within_5y_share"] > 0.5


def test_sql_matches_the_case_table(metrics):
    sql = json.loads((ROOT / "outputs" / "sql_results.json").read_text())
    assert sql["sla_by_channel"][0]["channel"] == "partner"
    cases = pd.read_csv(ROOT / "data" / "cases.csv")
    pandas_rates = cases.groupby("channel")["sla_breach"].mean().to_dict()
    for row in sql["sla_by_channel"]:
        assert row["breach_rate"] == pytest.approx(pandas_rates[row["channel"]], abs=1e-9)
    sql_cost = sum(row["touch_cost"] for row in sql["parent_stage_cost"])
    assert sql_cost == pytest.approx(float(cases["process_cost"].sum()))


def test_charts_exist_and_are_linked(metrics):
    readme = (ROOT / "README.md").read_text()
    for name in analysis.CHART_FILES:
        path = ROOT / "outputs" / "charts" / name
        assert path.stat().st_size > 5000
        assert f"outputs/charts/{name}" in readme


def test_readme_repeats_the_executed_headlines_and_tables(metrics):
    readme = (ROOT / "README.md").read_text()
    for line in (ROOT / "outputs" / "headlines.txt").read_text().splitlines():
        assert line in readme, line
    for path in sorted((ROOT / "outputs" / "fragments").glob("*.md")):
        if path.name == "headlines.md":
            continue
        assert path.read_text().strip() in readme, path.name


def test_second_run_writes_the_same_metrics(metrics):
    first = json.loads((ROOT / "outputs" / "metrics.json").read_text())
    analysis.main()
    second = json.loads((ROOT / "outputs" / "metrics.json").read_text())
    assert first == second
