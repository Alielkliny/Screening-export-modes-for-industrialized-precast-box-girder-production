"""Where the leads of the frozen risk-weighted design over total cost of ownership come from (development tenders
1-1000, validation data only): each ablated variant of 07_ablation.py against total cost of ownership on the same
tenders and scoring draws (results/scores_validation_batch3.csv)."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[1]
A2 = ROOT / "results" / "attempt2"
ab = pd.read_csv(A2 / "ablation_validation.csv")
b3 = pd.read_csv(ROOT / "results" / "scores_validation_batch3.csv")
out = {}
for v in ab["variant"].unique():
    x = ab[ab.variant == v].set_index("unit")
    for m in ("regret", "failure"):
        t = b3[(b3.method == "tco") & (b3.metric == m)].set_index("unit")["value"].reindex(x.index)
        d = t - x[m]                                    # positive: the variant is better than total cost of ownership
        out[f"{v}_{m}_mean"] = float(x[m].mean())
        out[f"{v}_{m}_tco_mean"] = float(t.mean())
        out[f"{v}_{m}_lead_vs_tco"] = float(d.mean())
        out[f"{v}_{m}_better_pct"] = float(100 * np.mean(d > 1e-9))
        out[f"{v}_{m}_worse_pct"] = float(100 * np.mean(d < -1e-9))
        out[f"{v}_{m}_p_vs_tco"] = float(wilcoxon(d, zero_method="pratt").pvalue)
json.dump(out, open(A2 / "ablation_vs_tco.json", "w"), indent=1)
for k in sorted(out):
    if k.startswith(("smallest_capacity", "no_simulation", "full")):
        print(k, round(out[k], 4))
