"""Descriptive detail of the scored test tenders (no new scoring): paired distributions, stress intervals,
results by order-size band. Default: the second test (results/attempt2/); argument attempt1: the first test."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
import sys
RES = ROOT / "results"
if len(sys.argv) > 1 and sys.argv[1] == "attempt1":      # first test (screened design, 1,000 tenders)
    sc = pd.read_csv(RES / "scores_test.csv")
    pu = pd.read_csv(RES / "per_unit_test.csv")
else:                                                     # second test (risk-aware design, 3,000 tenders)
    sc = pd.read_csv(RES / "attempt2" / "scores_test.csv")
    pu = pd.read_csv(RES / "per_unit_test_attempt2.csv")
    RES = RES / "attempt2"
rules = ["proposed", "factory_price", "factory_only", "landed_cost", "breakeven", "tco"]
wide = sc.pivot_table(index="unit", columns=["metric", "method"], values="value")
out = {}
rng = np.random.default_rng(2026)
B = 4000
idx = [rng.integers(0, len(wide), len(wide)) for _ in range(B)]
for metric in ["regret", "failure", "regret_stress", "failure_stress"]:
    for r in rules:
        out[f"{metric}_{r}_mean"] = float(wide[(metric, r)].mean())
        out[f"{metric}_{r}_median"] = float(wide[(metric, r)].median())
        out[f"{metric}_{r}_p90"] = float(wide[(metric, r)].quantile(0.9))
    for r in rules[1:]:
        d = (wide[(metric, r)] - wide[(metric, "proposed")]).values   # positive: proposed better
        bs = np.array([d[i].mean() for i in idx])
        out[f"{metric}_lead_vs_{r}"] = float(d.mean())
        out[f"{metric}_lead_vs_{r}_lo"] = float(np.percentile(bs, 2.5))
        out[f"{metric}_lead_vs_{r}_hi"] = float(np.percentile(bs, 97.5))
        out[f"{metric}_share_proposed_better_vs_{r}"] = float(100 * np.mean(d > 1e-9))
        out[f"{metric}_share_proposed_worse_vs_{r}"] = float(100 * np.mean(d < -1e-9))
        out[f"{metric}_median_lead_vs_{r}"] = float(np.median(d))
# order-size bands
pu["band"] = pd.cut(pu["N"], [0, 100, 500, 10_000], labels=["16-100", "101-500", "501-1800"])
bands = []
for b, g in pu.groupby("band", observed=True):
    row = {"band": str(b), "tenders": int(len(g))}
    for r in rules:
        row[f"{r}_regret"] = g[f"{r}_regret"].mean()
        row[f"{r}_failure"] = g[f"{r}_failure"].mean()
        row[f"{r}_export_share"] = 100 * (g[f"{r}_mode"] != "LOC").mean()
    row["oracle_export_share"] = 100 * (1 - g["oracle_LOC"].mean())
    bands.append(row)
pd.DataFrame(bands).to_csv(RES / "test_by_band.csv", index=False)
# mode choices
mix = {r: pu[f"{r}_mode"].value_counts().to_dict() for r in rules}
out["oracle_mode_share_pct"] = {m: float(100 * pu[f"oracle_{m}"].mean()) for m in ["LOC", "SHIP", "CELL", "LIC"]}
out["mode_mix"] = mix
out["test_tenders"] = int(len(pu))
out["test_corridor_infeasible_pct"] = float(100 * (~pu["corridor_ok"]).mean())
out["test_envelope_out_pct"] = float(100 * (~pu["envelope_ok"]).mean())
json.dump(out, open(RES / "test_details.json", "w"), indent=1)
print(pd.DataFrame(bands).round(2).T.to_string())
for k in ["regret_share_proposed_better_vs_landed_cost", "regret_share_proposed_worse_vs_landed_cost",
          "regret_median_lead_vs_landed_cost", "regret_landed_cost_p90", "regret_proposed_p90",
          "regret_stress_lead_vs_tco", "regret_stress_lead_vs_tco_lo", "regret_stress_lead_vs_tco_hi",
          "failure_stress_lead_vs_tco", "failure_stress_lead_vs_tco_lo", "failure_stress_lead_vs_tco_hi",
          "regret_share_proposed_worse_vs_tco", "regret_median_lead_vs_tco"]:
    print(k, round(out[k], 3))
print(out["oracle_mode_share_pct"], out["test_corridor_infeasible_pct"], out["test_envelope_out_pct"])
