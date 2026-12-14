# Walk-Speed Ceiling Sensitivity — corrected point vs sound K1
# Generated 2026-07-18 09:24 by scripts/08_threshold_sensitivity.py
# Data: the source pipeline's canonical v2 layer read in place; denominator = the
# 3,358 single-leg internal walking trips (p1b freeze).
# Anchors at 1.8 m/s hard-asserted vs the frozen E3 corner (929 / 55).

 ceiling_ms  cp_flags  cp_pct  sound_flags  sound_pct  nested
        1.8       929    27.7           55        1.6    True
        2.0       843    25.1           51        1.5    True
        2.2       719    21.4           48        1.4    True

Reading: the point-versus-sound collapse is not specific to the
1.8 m/s operational ceiling; the sound flag set stays nested inside
the corrected-point set at every ceiling (nested column), and the
gap between the two verifiers persists at 2.0 and 2.2 m/s.

## Outputs
- threshold_sensitivity_20260718.csv (source of truth)