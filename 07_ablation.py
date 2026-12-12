"""Ablation of the frozen risk-aware screening (second design) on the development tenders 1-1000 (validation
data only). The ablation of the first design (screened rule) is kept in results/ablation_*.csv."""
import csv
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import model  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "attempt2"
OUT.mkdir(parents=True, exist_ok=True)
frozen = json.load(open(ROOT / "study_plan.json"))["description"]["frozen_design"]
LAM, K = frozen["lam"], frozen["K"]
R = model.S["evaluation"]["realisations"]
variants = {"full": dict(lam=LAM),
            "no_failure_penalty": dict(lam=0.0),
            "no_simulation": dict(lam=LAM, nominal_only=True),
            "smallest_capacity": dict(lam=LAM, smallest=True),
            "fewer_draws_50": dict(lam=LAM, K=50)}
rows = []
for s in range(1, 1001):
    p = model.sample_instance(s)
    ch = {name: model.risk_choice(p, **dict({"K": K}, **kw)) for name, kw in variants.items()}
    res = model.score(p, ch, R, seed=s + 7_000_000)
    for name in variants:
        rows.append({"unit": f"T{s}", "variant": name, "regret": res[name]["regret"], "failure": res[name]["failure"],
                     "mode": res[name]["mode"]})
with (OUT / "ablation_validation.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
d = pd.DataFrame(rows)
full = d[d.variant == "full"].set_index("unit")
summ = []
for v in variants:
    x = d[d.variant == v].set_index("unit")
    dr, dfail = x["regret"] - full["regret"], x["failure"] - full["failure"]
    rng = np.random.default_rng(5)
    bs = [rng.choice(len(dr), len(dr)) for _ in range(2000)]
    ci_r = np.percentile([dr.values[b].mean() for b in bs], [2.5, 97.5])
    ci_f = np.percentile([dfail.values[b].mean() for b in bs], [2.5, 97.5])
    summ.append({"variant": v, "regret": x["regret"].mean(), "failure": x["failure"].mean(),
                 "d_regret": dr.mean(), "d_regret_lo": ci_r[0], "d_regret_hi": ci_r[1],
                 "d_failure": dfail.mean(), "d_failure_lo": ci_f[0], "d_failure_hi": ci_f[1],
                 "export_share": float((x["mode"] != "LOC").mean()),
                 "changed_mode_pct": float(100 * (x["mode"] != full["mode"]).mean())})
pd.DataFrame(summ).to_csv(OUT / "ablation_summary.csv", index=False)
print(pd.DataFrame(summ).round(3).to_string(index=False))
