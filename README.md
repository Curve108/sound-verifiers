# Sound Verifiers for LLM-Modulo Data Repair under Measurement Uncertainty

Code, rule thresholds, and frozen results for the paper

> Kervin Joshua Lucas and Inhi Kim. *Sound Verifiers for LLM-Modulo Data
> Repair under Measurement Uncertainty.* AAAI-27, Main Technical Track.

When an LLM repairs travel-survey records, it rewrites whatever the rule
checker (the verifier) flags. Survey data are coarse: trip ends are zones,
clock times sit on a five-minute grid, and travel times come in bands. A
verifier that computes speed from one assumed distance and one assumed
duration can therefore flag trips that the data cannot show to be wrong. This
repository holds the interval tests that flag a trip only when every location
and time consistent with the record breaks the rule, the measurements of what
those tests cost in coverage, and the controlled repair experiment that
compares the two kinds of verifier on the same 250 persons.

## Contents

| Path | What it holds |
|---|---|
| `scripts/` | The verifier (`auditor_v2.py`) and its 31 checks, the ablation and sweep scripts, the repair runner, and every analysis script |
| `data/02_intermediate/axioms_literature.yaml` | The rule thresholds used in the experiments |
| `outputs/reports/` | The frozen result reports and metrics tables that the paper quotes |
| `outputs/figures/publication/` | The paper's three figures |
| `design/` | The design records of the controlled repair experiment, written before the runs |
| `evidence_map.md` | Which frozen file backs which claim in the paper |
| `MANIFEST_SHA256.csv` | Path, SHA-256, and size of every other file |

## Reproducing the results

Python 3.12. The reports and tables in `outputs/reports/` are the ones the
paper quotes. Running the scripts yourself needs the survey records, which
are not in this repository (see Data). Run from the repository root.

```text
pip install -r requirements.txt

python scripts/test_auditor_v2.py                    # 31 checks on the verifier
python scripts/01_e3_ablation.py                     # per-source ablation (Figure 2)
python scripts/02_e4_frontier.py                     # sweep of 75 verifier configurations (Section 5.3)
python scripts/03_t9_strict_soundness.py             # fully interval-sound variant
python scripts/08_threshold_sensitivity.py           # walk-ceiling sensitivity
python scripts/10_enclosing_radius_audit.py          # zone radius enlarged to half the perimeter

python scripts/05_e2_analysis.py --model llama-3.3-70b-or     # primary repair comparison
python scripts/05_e2_analysis.py --model gpt-oss-120b-or      # any of the seven model keys
python scripts/06_e2_robustness_table.py             # all seven families side by side
python scripts/09_e2_both_broken_analysis.py         # persons repaired under both verifiers
python scripts/23_walk_share_families.py             # seven-family walk-share differences (Figure 3)
python scripts/14_e2_strict_arm_analysis.py          # the four-month re-run of the same prompts
```

Model keys: `llama-3.3-70b-or` (primary), `mistral-small-or`,
`gemma-3-27b-or`, `phi-4-or`, `granite-8b-or`, `gpt-oss-120b-or`,
`qwen3-235b-or`. Gemma and Granite each need `--allow-missing 1`, because one
person's response could not be recovered and is left out of both conditions.

Each script checks the frozen person and flag counts before it writes
anything, and writes new files stamped with the day it ran.
`test_auditor_v2.py` needs no data, and `06_e2_robustness_table.py` and
`23_walk_share_families.py` read only the tables in `outputs/reports/`, so
these three run as they are. The other repair analyses
(05, 09, 14) also read the model responses, which are not included because
they restate respondents' travel diaries; the runner below recreates them.

### Two checks that need a download

The zone-polygon check (`scripts/15_zone_polygon_audit.py`) reads public
administrative boundaries that are not copied here because of their size.
Download `HangJeongDong_ver20210701.geojson` from
<https://github.com/vuski/admdongkor> (folder `ver20210701`) and place it at
`data/01_raw/admdong_boundaries_20210701/`. The script checks the file's
SHA-256
(`5e4e30ea5e828ae4a10aa5414eeaf0a9f04c1f29287ba1a7ee95c725b887533e`)
before it runs. Its frozen results are in
`outputs/reports/zone_polygon_audit_20261127.md`.

The second-dataset check (`scripts/17_taxi_second_dataset.py`) reads one week
of Chicago taxi trips (4 to 10 March 2024) and the community-area boundaries
from the Chicago Data Portal. Neither the trips nor the tables derived from
them are copied here. The script's header names the two datasets and the
date range, and the script checks the SHA-256 of what you download.

### Running the repairs again

`scripts/04_e2_controlled_repair.py` is the runner that calls the models
through OpenRouter. It reads the API key only from the `OPENROUTER_API_KEY`
environment variable and writes its checkpoints to `outputs/e2/`. Hosted
models change over time. A
re-run of the same 203 prompts four months after the first run gave slightly
different repairs (`outputs/reports/e2_strict_arm_20261119.md`, section 1), so
new runs will not match the frozen responses exactly.

## Data

The survey records are not in this repository. The study uses the travel
diaries of Daejeon residents (4,057 persons, 11,933 trips) from the Individual
Travel Survey of Korea's 2021 National Passenger Origin-Destination Survey.
The Korea Transport Database (KTDB) distributes the survey on application:

- Survey description: <https://ktdb.go.kr/www/contents.do?key=1324>
- Data request: <https://ktdb.go.kr/www/contents.do?key=202>

The scripts read five tables under `data/02_intermediate/`, which you build
from the survey files:

| Table | Columns |
|---|---|
| `persons_canonical_v2.csv` | `idx` (person), `SQ2` (gender code), `SQ3_1` (age), `Q3` (income band) |
| `trips_canonical_v2.csv` | `idx`, `fid` (trip), `th_seq` (order in the day), `dep_place_type`, `dest_place_type`, `dep_zone_admin`, `dest_zone_admin`, `dep_zone_legal`, `dest_zone_legal`, `purpose`, `dep_min`, `arr_min`, `window_min`, `n_legs`, `main_mode_code`, `legsum_tt_min`, `any_tt_censored`, `purpose_label`, `main_mode_label` |
| `trip_legs_v2.csv` | `idx`, `fid`, `leg_no`, `mode_code`, `tt_code`, `tt_min`, `tt_censored`, `mode_label` |
| `zones_canonical_v2.csv` | `Code`, `X`, `Y` (centroid), `Length` (boundary length), `Area` |
| `trips_distance_v2.csv` | `fid`, `dep_zone_matched`, `dest_zone_matched`, `dist_basis`, `dist_centroid_m`, `dist_lower_bound_m`, `dist_est_lo_m`, `dist_est_mid_m`, `dist_est_hi_m` |

Travel-time codes decode to minutes as follows: 1 is 2.5; 2 to 13 are
(code - 1) x 5; 14 to 30 are 60 + (code - 13) x 10; 31 is 240 and means four
hours or more. The distance columns follow Section 4 of the paper: the
distance between zone centroids, its lower bound, and the centroid distance
at circuity 1.0, 1.2, and 1.4, with half the equivalent-circle radius for a
trip inside one zone. `scripts/auditor_v2.py` then writes the audit tables
under `data/03_processed/`.

Two survey serial numbers appear in the scripts and reports as the paired
exclusions of two model families. Without the survey they identify no one.

`axioms_literature.yaml` holds the exact rule thresholds used in the
experiments. Source labels that could not be supported were replaced with
neutral descriptions; the analyses use the values only.

## License

Code is under the MIT License (`LICENSE`). Tables, reports, figures, and
documents written by the authors are under CC BY 4.0 (`LICENSE-DATA.md`). The
survey and the boundary and taxi data are not included and stay under their
own terms, set out in `THIRD_PARTY_NOTICE.md`.

## Citation

```bibtex
@inproceedings{lucas2027soundverifiers,
  title     = {Sound Verifiers for {LLM}-Modulo Data Repair under Measurement Uncertainty},
  author    = {Lucas, Kervin Joshua and Kim, Inhi},
  booktitle = {Proceedings of the AAAI Conference on Artificial Intelligence},
  year      = {2027}
}
```
