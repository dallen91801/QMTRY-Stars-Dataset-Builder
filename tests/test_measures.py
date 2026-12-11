"""Unit tests for the simplified PDC and SUPD measure logic.

Expected values are calculated by hand in the comments so a reviewer can check them.
"""
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_stars_dataset import build, compute_pdc, compute_supd  # noqa: E402

START, END = date(2024, 1, 1), date(2024, 12, 31)


def claims(rows):
    return pd.DataFrame(rows, columns=["member_id", "fill_date", "days_supply", "drug_class"])


def test_pdc_window_starts_at_first_fill():
    # Fills Mar 1 and Sep 1, 90 days each -> 180 covered days.
    # Window Mar 1 .. Dec 31 2024 = 306 days. PDC = 180 / 306 = 0.588
    rx = claims([("A", "2024-03-01", 90, "statin"), ("A", "2024-09-01", 90, "statin")])
    out = compute_pdc(rx, START, END, "statin")
    assert out.loc[0, "pdc_statin"] == pytest.approx(0.588, abs=1e-3)
    assert out.loc[0, "adherent_statin"] == 0


def test_pdc_requires_two_fills_on_different_dates():
    rx = claims([("A", "2024-02-01", 90, "diabetes")])
    assert compute_pdc(rx, START, END, "diabetes").empty


def test_pdc_overlapping_supply_counted_once_and_capped_at_period_end():
    # Two 30-day fills 10 days apart: Dec 1-30 and Dec 11-Jan 9 overlap.
    # Window Dec 1 .. Dec 31 = 31 days, all covered -> 31 / 31 = 1.0
    rx = claims([("A", "2024-12-01", 30, "statin"), ("A", "2024-12-11", 30, "statin")])
    out = compute_pdc(rx, START, END, "statin")
    assert out.loc[0, "pdc_statin"] == 1.0
    assert out.loc[0, "adherent_statin"] == 1


def test_pdc_adherence_threshold_is_80_percent():
    # Index Oct 1; window Oct 1 .. Dec 31 = 92 days. 37 + 37 = 74 covered -> 0.804 (adherent).
    rx = claims([("A", "2024-10-01", 37, "statin"), ("A", "2024-11-07", 37, "statin")])
    out = compute_pdc(rx, START, END, "statin")
    assert out.loc[0, "pdc_statin"] == pytest.approx(0.804, abs=1e-3)
    assert out.loc[0, "adherent_statin"] == 1


def test_supd_denominator_and_numerator():
    rx = claims([
        ("A", "2024-01-10", 30, "diabetes"), ("A", "2024-02-10", 30, "diabetes"), ("A", "2024-03-01", 30, "statin"),
        ("B", "2024-01-10", 30, "diabetes"), ("B", "2024-02-10", 30, "diabetes"),
        ("C", "2024-01-10", 30, "diabetes"), ("C", "2024-03-01", 30, "statin"),
    ])
    out = compute_supd(rx, START, END).set_index("member_id")
    assert out.loc["A"].tolist() == [1, 1]  # in denominator, has a statin fill
    assert out.loc["B"].tolist() == [1, 0]  # in denominator, no statin
    assert out.loc["C"].tolist() == [0, 0]  # one diabetes fill: not in denominator


def test_contract_rate_excludes_members_outside_denominator():
    elig = pd.DataFrame({"member_id": ["A", "B", "C"], "contract_id": ["H1"] * 3})
    rx = claims([
        ("A", "2024-01-10", 30, "diabetes"), ("A", "2024-02-10", 30, "diabetes"), ("A", "2024-03-01", 30, "statin"),
        ("B", "2024-01-10", 30, "diabetes"), ("B", "2024-02-10", 30, "diabetes"),
    ])
    _, roll = build(elig, rx, START, END)
    row = roll.iloc[0]
    assert row["members"] == 3
    assert row["supd_denominator"] == 2
    assert row["supd_rate"] == 0.5


def test_demo_build_matches_committed_outputs():
    base = Path(__file__).resolve().parents[1]
    elig = pd.read_csv(base / "data_demo/eligibility.csv", dtype={"member_id": str})
    rx = pd.read_csv(base / "data_demo/pharmacy_claims.csv", dtype={"member_id": str})
    _, roll = build(elig, rx, START, END)
    expected = pd.read_csv(base / "output_demo/measure_contract_rollup.csv")
    pd.testing.assert_frame_equal(roll.reset_index(drop=True), expected, check_dtype=False)
