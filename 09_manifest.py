"""Write the results manifests from the result files (no value is typed).

results/manifest.json            real records of the reference yard (evidence register, reference analysis)
results/manifest_simulation.json simulated outputs of the ring-line model
results/manifest_scenarios.json  generated tenders: windows, sensitivity, ablation, comparison detail
"""
import hashlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
PIPE = ROOT / "pipeline"


def sha(paths):
    h = hashlib.sha256()
    for p in sorted(paths):
        h.update(Path(p).read_bytes())
    return h.hexdigest()


def head(origin, inputs, notes):
    return {"about": "Values under results are study results written by pipeline/09_manifest.py from the result files.",
            "schema_version": "1.0", "run_id": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
            "timestamp_utc": datetime.now(timezone.utc).isoformat(), "command": "python pipeline/09_manifest.py",
            "python_executable": sys.executable, "python_version": platform.python_version(), "environment_file": "",
            "code_sha256": sha(PIPE.glob("*.py")), "input_files": [str(Path(i).relative_to(ROOT)) for i in inputs],
            "seed": "see pipeline/settings.json and study_plan.json", "determinism_notes": notes, "data_origin": origin,
            "results": {}}


def num(x):
    return {"value": float(x)}


# ---------------------------------------------------------------- real records
m = head("real", [RES / "evidence_register.csv", RES / "reference_results.json", RES / "girders_by_bridge.csv"],
         "Values are read from the source documents and computed by pipeline/01 and pipeline/02.")
ev = pd.read_csv(RES / "evidence_register.csv")
for _, r in ev.iterrows():
    m["results"][f"evidence_{r['id']}"] = {"value": float(r["value"]), "unit": str(r["unit"]),
                                           "source": f"{r['file']} line {r['line']} ({r['where']})"}
for k, v in json.load(open(RES / "reference_results.json")).items():
    m["results"][f"ref_{k}"] = num(v["value"])
gb = pd.read_csv(RES / "girders_by_bridge.csv")
for i, r in gb.iterrows():
    m["results"][f"bridge_{i + 1}_girders"] = num(r["girders"])
sch = pd.read_csv(RES / "setup_schedule_yard.csv")
for i, r in sch.iterrows():
    m["results"][f"setup_{i + 1}_days"] = num(r["days"])
pc = pd.read_csv(PIPE / "platform_coding.csv")
for _sp in (24.5, 25, 29, 30, 31):
    m["results"][f"span_class_{_sp}m"] = num(_sp)
m["results"]["evidence_items_n"] = num(len(ev))
m["results"]["record_fields_n"] = num(json.load(open(RES / "girder_record_fields.json"))["count"])
json.dump(m, open(RES / "manifest.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)

# ---------------------------------------------------------------- simulation
s = head("simulated", [RES / "des_scenarios.csv", RES / "des_grid.csv"],
         "Discrete-event simulation, 30 replications per scenario (20 in the grid), seeds 1000 onward.")
for _, r in pd.read_csv(RES / "des_scenarios.csv").iterrows():
    for c in ["per_line_day_mean", "per_line_day_lo", "per_line_day_hi", "cycle_days_mean", "cycle_days_lo",
              "cycle_days_hi", "loop_days_mean", "room_util_mean"]:
        if pd.notna(r[c]):
            s["results"][f"des_{r['scenario']}_{c}"] = num(r[c])
for _, r in pd.read_csv(RES / "des_grid.csv").iterrows():
    s["results"][f"desgrid_w{int(r['wait_low_d'])}_p{int(r['peds_per_line'])}_per_line_day"] = num(r["per_line_day_mean"])
    s["results"][f"desgrid_w{int(r['wait_low_d'])}_p{int(r['peds_per_line'])}_cycle_days"] = num(r["cycle_days_mean"])
json.dump(s, open(RES / "manifest_simulation.json", "w"), indent=1)

# ---------------------------------------------------------------- generated tenders
g = head("generated", [RES / "windows_central.csv", RES / "sobol_parameters.csv", RES / "sobol_groups.csv",
                       RES / "ablation_summary.csv", RES / "test_details.json", RES / "test_by_band.csv",
                       RES / "worked_examples.json", RES / "attempt2" / "ablation_summary.csv",
                       RES / "attempt2" / "test_details.json", RES / "attempt2" / "test_by_band.csv",
                       RES / "attempt2" / "test" / "win_table.json"],
         "Tenders generated from pipeline/settings.json; development seeds 1-1000, 200001-203000, 400001-403000, 600001-603000 and 700001-703000; first test seeds 100001-101000 (1,000 tenders); second test seeds 300001-303000 (3,000 tenders); 200 realisations each.")
for _, r in pd.read_csv(RES / "windows_central.csv").iterrows():
    key = f"window_{r['mode']}{int(r['capacity'])}"
    if pd.notna(r["n_min"]):
        g["results"][key + "_nmin"] = num(r["n_min"])
    if pd.notna(r["n_max"]):
        g["results"][key + "_nmax"] = num(r["n_max"])
for k, v in json.load(open(RES / "windows_results.json")).items():
    g["results"][k] = num(v["value"])
for _, r in pd.read_csv(RES / "sobol_parameters.csv").iterrows():
    g["results"][f"sobol_{r['output']}_{r['parameter']}_S1"] = num(r["S1"])
    g["results"][f"sobol_{r['output']}_{r['parameter']}_ST"] = num(r["ST"])
for _, r in pd.read_csv(RES / "sobol_groups.csv").iterrows():
    key = r["group"].replace(" ", "_")
    g["results"][f"sobolgroup_{r['output']}_{key}_S1"] = num(r["S1"])
    g["results"][f"sobolgroup_{r['output']}_{key}_ST"] = num(r["ST"])
for k, v in json.load(open(RES / "sobol_summary.json")).items():
    g["results"][f"sobol_{k}"] = num(v)
for _, r in pd.read_csv(RES / "ablation_summary.csv").iterrows():
    g["results"][f"ablation_{r['variant']}_regret_change_size"] = num(abs(r["d_regret"]))
    g["results"][f"ablation_{r['variant']}_failure_change_size"] = num(abs(r["d_failure"]))
    for c in ["regret", "failure", "d_regret", "d_regret_lo", "d_regret_hi", "d_failure", "d_failure_lo",
              "d_failure_hi", "export_share"]:
        g["results"][f"ablation_{r['variant']}_{c}"] = num(r[c])
td = json.load(open(RES / "test_details.json"))
for k, v in td.items():
    if isinstance(v, (int, float)):
        g["results"][f"test_{k}"] = num(v)
for k, v in list(td.items()):
    if isinstance(v, (int, float)) and "lead_vs" in k:
        g["results"][f"test_{k}_size"] = num(abs(v))
wt = json.load(open(RES / "test" / "win_table.json"))
for metric, d in wt["results"].items():
    for rival, vals in d.items():
        if "margin" in vals:
            g["results"][f"win_{metric}_{rival}_margin_size"] = num(abs(vals["margin"]["value"]))
for mth, d in td["mode_mix"].items():
    for mode, n in d.items():
        g["results"][f"test_mix_{mth}_{mode}"] = num(n)
for mode, v in td["oracle_mode_share_pct"].items():
    g["results"][f"test_oracle_share_{mode}"] = num(v)
for _, r in pd.read_csv(RES / "test_by_band.csv").iterrows():
    for c, v in r.items():
        if c not in ("band",):
            g["results"][f"band_{r['band']}_{c}"] = num(v)
# development (validation) summary of every try and rival
for fname, tag in [("scores_validation.csv", "dev"), ("scores_validation_batch2.csv", "dev2")]:
    d = pd.read_csv(RES / fname)
    for (metric, method), v in d.groupby(["metric", "method"])["value"].mean().items():
        g["results"][f"{tag}_{metric}_{method}"] = num(v)
for ex in json.load(open(RES / "worked_examples.json")):
    tag = ex["case"].split()[0]
    g["results"][f"example_{tag}_N"] = num(ex["N"])
    g["results"][f"example_{tag}_D"] = num(ex["D"])
    for opt, o in ex["options"].items():
        g["results"][f"example_{tag}_{opt}_buyer"] = num(o["buyer"])
        g["results"][f"example_{tag}_{opt}_T"] = num(o["T"])

# ---------------------------------------------------------------- second attempt (risk-aware screening)
A2 = RES / "attempt2"
for _, r in pd.read_csv(A2 / "ablation_summary.csv").iterrows():
    g["results"][f"a2_ablation_{r['variant']}_regret_change_size"] = num(abs(r["d_regret"]))
    g["results"][f"a2_ablation_{r['variant']}_failure_change_size"] = num(abs(r["d_failure"]))
    for c in ["regret", "failure", "d_regret", "d_regret_lo", "d_regret_hi", "d_failure", "d_failure_lo",
              "d_failure_hi", "export_share", "changed_mode_pct"]:
        g["results"][f"a2_ablation_{r['variant']}_{c}"] = num(r[c])
td2 = json.load(open(A2 / "test_details.json"))
for k, v in td2.items():
    if isinstance(v, (int, float)):
        g["results"][f"a2_test_{k}"] = num(v)
        if "lead_vs" in k:
            g["results"][f"a2_test_{k}_size"] = num(abs(v))
for mth, d in td2["mode_mix"].items():
    for mode, n in d.items():
        g["results"][f"a2_test_mix_{mth}_{mode}"] = num(n)
for mode, v in td2["oracle_mode_share_pct"].items():
    g["results"][f"a2_test_oracle_share_{mode}"] = num(v)
wt2 = json.load(open(A2 / "test" / "win_table.json"))
for metric, d in wt2["results"].items():
    for rival, vals in d.items():
        if "margin" in vals:
            g["results"][f"a2_win_{metric}_{rival}_margin_size"] = num(abs(vals["margin"]["value"]))
for _, r in pd.read_csv(A2 / "test_by_band.csv").iterrows():
    for c, v in r.items():
        if c != "band":
            g["results"][f"a2_band_{r['band']}_{c}"] = num(v)
for fname, tag in [("scores_validation_batch3.csv", "dev3"), ("scores_validation_batch4.csv", "dev4"),
                   ("scores_validation_batch5.csv", "dev5")]:
    d = pd.read_csv(RES / fname)
    for (metric, method), v in d.groupby(["metric", "method"])["value"].mean().items():
        g["results"][f"{tag}_{metric}_{method}"] = num(v)
for blk in ("400001", "600001", "700001"):
    d = pd.read_csv(A2 / f"dev_block_{blk}.csv")
    for (metric, method), v in d.groupby(["metric", "method"])["value"].mean().items():
        g["results"][f"devblock{blk}_{metric}_{method}"] = num(v)
for ex in json.load(open(RES / "worked_examples.json")):
    tag = ex["case"].split()[0]
    for opt, o in ex.get("simulated", {}).items():
        g["results"][f"a2_example_{tag}_{opt}_expected_buyer"] = num(o["expected_buyer"])
        g["results"][f"a2_example_{tag}_{opt}_failure_pct"] = num(100 * o["failure_prob"])
for k, v in json.load(open(A2 / "ablation_vs_tco.json")).items():
    g["results"][f"a2_abl_tco_{k}"] = num(v)
plan2 = json.load(open(ROOT / "study_plan.json"))["description"]
g["results"]["a2_lambda"] = num(plan2["frozen_design"]["lam"])
g["results"]["a2_bid_draws"] = num(plan2["frozen_design"]["K"])

gen = json.load(open(PIPE / "settings.json", encoding="utf-8"))["generator_design"]["design_shares"]
for k, v in gen.items():
    g["results"][f"generator_design_share_{k}"] = num(v)
json.dump(g, open(RES / "manifest_scenarios.json", "w"), indent=1)
print(len(m["results"]), len(s["results"]), len(g["results"]))
