# P1b Distance Layer Report
# Generated 2026-07-03 09:57 by scripts/build_distance_layer.py

Model: inter-zonal = centroid Euclidean x circuity {1.0, 1.2, 1.4};
intra-zonal = 0.5*sqrt(Area/pi) of shared zone (no circuity);
external endpoints -> NaN + basis flag (axioms waive).
Approved P0.2(a) 2026-07-03. K1 preview is diagnostic only —
the authoritative audit is P2's auditor v2.

## Checks
- Basis counts: {'interzonal': np.int64(6850), 'intrazonal': np.int64(3154), 'external': np.int64(1929)} (n=11933)
- Unhandled rows (basis set but mid-estimate NaN): 0
- Intra-zonal estimate (m): median 483, p10 250, p90 1358
- Inter-zonal estimate mid (m): median 4772, p90 12043
- K1 preview, single-leg walk (n=3358), circuity lo: >1.8 m/s via clock window 24.6% | via reported leg time 30.3%
- K1 preview, single-leg walk (n=3358), circuity mid: >1.8 m/s via clock window 27.7% | via reported leg time 33.3%
- K1 preview, single-leg walk (n=3358), circuity hi: >1.8 m/s via clock window 30.8% | via reported leg time 36.1%
- K1 preview, PROVABLE LOWER BOUND (edge-corrected): >1.8 m/s via clock window 2.5% | via reported leg time 3.6%

## Output
- data/02_intermediate/trips_distance_v2.csv (keyed by fid)