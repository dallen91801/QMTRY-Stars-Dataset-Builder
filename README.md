# Stars Dataset Builder (Part D adherence + SUPD)

[![tests](https://github.com/dallen91801/QMTRY-Stars-Dataset-Builder/actions/workflows/tests.yml/badge.svg)](https://github.com/dallen91801/QMTRY-Stars-Dataset-Builder/actions/workflows/tests.yml)

Builds member-level and contract-level results for two CMS Part D Star Ratings measures from eligibility and pharmacy claims, and writes run evidence for audit traceability. All data is synthetic; no PHI.

| Measure | What it means | Logic in this repo (simplified) |
|---|---|---|
| **PDC adherence** (diabetes meds, statins) | Share of days a member had medication on hand | Members with ≥ 2 fills on different dates. Window = first fill (index date) to period end. Covered days ÷ window days. Adherent if PDC ≥ 80%. |
| **SUPD**: Statin Use in Persons with Diabetes | Members with diabetes who also fill a statin | Denominator: ≥ 2 diabetes-medication fills. Numerator: denominator members with ≥ 1 statin fill. |

Contract rates are calculated over each measure's own denominator, not over all enrolled members.

> **Illustrative only.** Official specifications come from PQA (PDC) and CMS (Star Ratings technical notes); see [CITATIONS.md](CITATIONS.md). Not implemented here: shifting overlapping supply forward, inpatient-stay and hospice/ESRD exclusions, continuous-enrollment rules, and NDC value-set mapping.

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
make build      # writes output_demo/*.csv and evidence/RUN_<date>.json
make test       # 7 unit tests with hand-calculated expected values
make app        # Streamlit dashboard
```

## Flow

```mermaid
flowchart LR
    A["Eligibility CSV"] --> C["Measure calculation<br/>PDC, SUPD"]
    B["Pharmacy claims CSV"] --> C
    C --> D["Member results CSV"]
    C --> E["Contract rollup CSV"]
    C --> F["Evidence JSON<br/>inputs, row counts, window, code hash"]
    D --> G["Streamlit dashboard"]
    E --> G
```

## Demo results (2024 measurement year)

| Contract | Members | Diabetes PDC eligible | Diabetes adherence | Statin PDC eligible | Statin adherence | SUPD denominator | SUPD rate |
|---|---|---|---|---|---|---|---|
| H1234 | 4 | 3 | 33.3% | 1 | 100% | 3 | 100% |
| H5678 | 1 | 1 | 0% | 1 | 0% | 1 | 100% |

## Testing

`tests/test_measures.py` checks the measure rules against small, hand-calculated cases: the PDC window starting at the first fill, the two-fill eligibility rule, overlapping supply, the 80% threshold, SUPD denominator and numerator, and contract rates excluding members outside the denominator. It also confirms the committed demo outputs match a fresh build. Tests run in GitHub Actions on every push.

## Data contracts

- `pharmacy_claims.csv`: `member_id`, `fill_date` (YYYY-MM-DD), `days_supply` (int), `drug_class` (`diabetes` or `statin`)
- `eligibility.csv`: `member_id`, `contract_id`, `dob`, `gender`, `effective_date`, `term_date`

## Repository layout

```
scripts/build_stars_dataset.py   measure logic and CLI
tests/test_measures.py           unit tests
data_demo/                       synthetic inputs
output_demo/                     committed demo outputs
evidence/                        run metadata JSON
value_sets/                      example NDC lists (not yet wired in)
dbt/                             placeholder dbt project (not yet used)
streamlit/app.py                 dashboard
```

## Roadmap

- Map NDC value sets to drug classes instead of a `drug_class` column
- PQA supply shifting, enrollment and exclusion rules
- CBP (Controlling High Blood Pressure) with synthetic vitals
- Move measure logic into dbt models with tests

## License

MIT. See [LICENSE](LICENSE).
