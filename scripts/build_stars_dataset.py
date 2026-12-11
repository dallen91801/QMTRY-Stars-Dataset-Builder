import argparse, os, hashlib, json
from datetime import datetime, date, timedelta, timezone
import pandas as pd

ADHERENCE_THRESHOLD = 0.80


def compute_pdc(claims, start, end, drug_class):
    """Proportion of Days Covered (PDC) for one drug class, PQA-style.

    Simplified from the PQA specification:
    - Eligible members have >= 2 fills of the class on different dates in the period.
    - The measurement window runs from the member's first fill (index date) to the
      end of the period, not from the start of the year.
    - A day counts as covered if any fill's supply covers it. Overlapping supply is
      counted once (PQA shifts overlapping supply forward; that refinement is not
      implemented here).
    Returns one row per eligible member: pdc_<class> and adherent_<class> (PDC >= 0.80).
    """
    cols = ["member_id", f"pdc_{drug_class}", f"adherent_{drug_class}"]
    df = claims[claims["drug_class"] == drug_class].copy()
    df["fill_date"] = pd.to_datetime(df["fill_date"]).dt.date
    df = df[(df["fill_date"] >= start) & (df["fill_date"] <= end)]
    rows = []
    for member_id, g in df.groupby("member_id"):
        if g["fill_date"].nunique() < 2:
            continue
        index_date = g["fill_date"].min()
        window = (end - index_date).days + 1
        covered = set()
        for fill_date, supply in g[["fill_date", "days_supply"]].itertuples(index=False):
            for i in range(int(supply)):
                d = fill_date + timedelta(days=i)
                if index_date <= d <= end:
                    covered.add(d)
        pdc = round(len(covered) / window, 3)
        rows.append({cols[0]: member_id, cols[1]: pdc, cols[2]: int(pdc >= ADHERENCE_THRESHOLD)})
    return pd.DataFrame(rows, columns=cols)


def compute_supd(claims, start, end):
    """Statin Use in Persons with Diabetes (SUPD), simplified.

    Denominator: >= 2 diabetes medication fills in the period.
    Numerator: denominator members with >= 1 statin fill in the period.
    Members outside the denominator get supd_denominator = 0 and are excluded
    from the contract rate.
    """
    df = claims.copy()
    df["fill_date"] = pd.to_datetime(df["fill_date"]).dt.date
    df = df[(df["fill_date"] >= start) & (df["fill_date"] <= end)]
    counts = df.groupby(["member_id", "drug_class"]).size().unstack(fill_value=0)
    diabetes = counts["diabetes"] if "diabetes" in counts else pd.Series(0, index=counts.index)
    statin = counts["statin"] if "statin" in counts else pd.Series(0, index=counts.index)
    denom = (diabetes >= 2).astype(int)
    numer = ((diabetes >= 2) & (statin >= 1)).astype(int)
    return pd.DataFrame({
        "member_id": counts.index,
        "supd_denominator": denom.values,
        "supd_flag": numer.values,
    })


def _rate(num, den):
    return round(float(num) / den, 3) if den else None


def build(elig, rx, start, end):
    """Return (member_results, contract_rollup) DataFrames."""
    pdc_d = compute_pdc(rx, start, end, "diabetes")
    pdc_s = compute_pdc(rx, start, end, "statin")
    supd = compute_supd(rx, start, end)

    member = elig[["member_id", "contract_id"]].drop_duplicates()
    for part in (pdc_d, pdc_s, supd):
        member = member.merge(part, on="member_id", how="left")
    for c in ["supd_denominator", "supd_flag"]:
        member[c] = member[c].fillna(0).astype(int)
    for c in ["adherent_diabetes", "adherent_statin"]:
        member[c] = member[c].astype("Int64")

    rows = []
    for contract_id, g in member.groupby("contract_id"):
        sd = g[g["supd_denominator"] == 1]
        n_d = int(g["pdc_diabetes"].notna().sum())
        n_s = int(g["pdc_statin"].notna().sum())
        rows.append({
            "contract_id": contract_id,
            "members": g["member_id"].nunique(),
            "pdc_diabetes_eligible": n_d,
            "pdc_diabetes_adherence_rate": _rate(g["adherent_diabetes"].sum(), n_d),
            "pdc_statin_eligible": n_s,
            "pdc_statin_adherence_rate": _rate(g["adherent_statin"].sum(), n_s),
            "supd_denominator": len(sd),
            "supd_rate": _rate(sd["supd_flag"].sum(), len(sd)),
        })
    return member, pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2024-01-01")
    ap.add_argument("--end", default="2024-12-31")
    ap.add_argument("--elig", default="data_demo/eligibility.csv")
    ap.add_argument("--rx", default="data_demo/pharmacy_claims.csv")
    args = ap.parse_args()

    start = datetime.strptime(args.start, "%Y-%m-%d").date()
    end = datetime.strptime(args.end, "%Y-%m-%d").date()

    elig = pd.read_csv(args.elig, dtype={"member_id": str})
    rx = pd.read_csv(args.rx, dtype={"member_id": str})

    member, roll = build(elig, rx, start, end)

    os.makedirs("output_demo", exist_ok=True)
    member.to_csv("output_demo/measure_member_results.csv", index=False)
    roll.to_csv("output_demo/measure_contract_rollup.csv", index=False)

    # Evidence bundle
    run = {
        "start_date": args.start,
        "end_date": args.end,
        "inputs": {
            "eligibility": args.elig,
            "pharmacy_claims": args.rx,
        },
        "rows": {
            "member_results": len(member),
            "contract_rollup": len(roll),
        },
        "code_hash": hashlib.sha256(open(__file__,"rb").read()).hexdigest()[:16],
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    }
    os.makedirs("evidence", exist_ok=True)
    with open(f"evidence/RUN_{date.today().isoformat()}.json","w") as f:
        json.dump(run, f, indent=2)
    print("Wrote output_demo/*.csv and evidence JSON.")

if __name__ == "__main__":
    main()
