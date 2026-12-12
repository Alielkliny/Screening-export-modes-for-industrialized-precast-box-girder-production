"""Reference-system analysis: platform decomposition, set-up schedule, site-bound works and the
reconciliation of planned and reported capacity figures.

All inputs come from results/evidence_register.csv (by ID), results/setup_schedule.csv,
results/girders_by_bridge.csv, the plan text tables and pipeline/platform_coding.csv.
Outputs: results/reference_results.json and CSV tables in results/.
"""
import csv
import json
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
ev = pd.read_csv(RES / "evidence_register.csv").set_index("id")["value"].to_dict()
out = {}


def put(key, value, note=""):
    out[key] = {"value": round(float(value), 6), "note": note}


def d(s):
    y, m, dd = (int(x) for x in s.split("."))
    return date(y, m, dd)


# ------------------------------------------------------------------ 1. platform decomposition
pc = pd.read_csv(ROOT / "pipeline" / "platform_coding.csv")
put("platform_elements", len(pc), "coded elements of the reference system")
for cls, name in [("C", "common"), ("V", "variable"), ("R", "review")]:
    n = int((pc["class"] == cls).sum())
    put(f"platform_{name}_n", n)
    put(f"platform_{name}_pct", 100 * n / len(pc))
for form in ["asset", "knowledge", "site", "product"]:
    put(f"form_{form}_n", int((pc["transfer_form"] == form).sum()))
layer_tab = pd.crosstab(pc["layer"], pc["class"]).reindex(columns=["C", "V", "R"], fill_value=0)
layer_tab.to_csv(RES / "platform_layer_by_class.csv")
form_tab = pd.crosstab(pc["transfer_form"], pc["class"]).reindex(columns=["C", "V", "R"], fill_value=0)
form_tab.to_csv(RES / "platform_form_by_class.csv")

# What has to cross the border, by mode
moves = {
    "ship": pc["ship"].isin(["girder", "moves", "mapped", "design"]),
    "cell": pc["cell"].isin(["moves", "tooling", "trained", "mapped", "design"]),
    "licence": pc["licence"].isin(["moves", "tooling", "procedure", "trained", "mapped", "design"]),
}
rebuilt = {
    "ship": pd.Series(False, index=pc.index),
    "cell": pc["cell"].isin(["rebuilt", "local supply"]),
    "licence": pc["licence"].isin(["host plant"]),
}
for m in moves:
    put(f"cross_border_{m}_n", int(moves[m].sum()), "elements that cross the border in this mode")
    put(f"rebuilt_{m}_n", int(rebuilt[m].sum()), "elements rebuilt or supplied at the destination")
    put(f"cross_border_{m}_review_n", int((moves[m] & (pc["class"] == "R")).sum()))
mode_matrix = pc[["element_id", "layer", "element", "class", "transfer_form", "ship", "cell", "licence"]]
mode_matrix.to_csv(RES / "platform_mode_matrix.csv", index=False)

# ------------------------------------------------------------------ 2. set-up schedule of the ring-line yard
sch = pd.read_csv(RES / "setup_schedule.csv")
yard = sch[sch["area"] == "智慧梁场"].copy()
asset_acts = {"钢构棚安装": "relocatable steel shed erection", "设备安装与调试": "equipment installation and commissioning"}
yard["class"] = yard["activity"].map(lambda a: "relocatable asset" if a in asset_acts else "site-bound")
yard["start_d"] = yard["start"].map(d)
yard["finish_d"] = yard["finish"].map(d)
english = {
    "基础处理": "Ground treatment", "钢构棚基础开挖及浇筑": "Shed foundations", "钢构棚安装": "Steel shed erection",
    "生产线轨道基础开挖机浇筑": "Line track foundations", "预埋管道": "Embedded services", "场地硬化": "Slabs and hardstanding",
    "地坪刷漆": "Floor coating", "设备安装与调试": "Equipment installation and commissioning",
    "场站水、电、网布设": "Water, power and network", "大门、围栏、绿化施工": "Gates, fences and planting",
    "标识标牌施工": "Signage",
}
yard["activity_en"] = yard["activity"].map(english)
yard[["activity", "activity_en", "class", "days", "start", "finish"]].to_csv(RES / "setup_schedule_yard.csv", index=False)
tot_days = yard["days"].sum()
site_days = yard.loc[yard["class"] == "site-bound", "days"].sum()
put("setup_activity_days_total", tot_days, "sum of activity durations, ring-line yard")
put("setup_activity_days_site", site_days)
put("setup_activity_days_asset", tot_days - site_days)
put("setup_site_share_pct", 100 * site_days / tot_days)
span = (yard["finish_d"].max() - yard["start_d"].min()).days
put("setup_span_days", span, "ground treatment start to services finish")
commission = (yard.loc[yard["activity"] == "设备安装与调试", "finish_d"].iloc[0] - yard["start_d"].min()).days
put("setup_to_commissioning_days", commission, "ground treatment start to end of commissioning")
level = sch[sch["area"] == "场平"]
full = (yard["finish_d"].max() - d(level["start"].iloc[0])).days
put("setup_span_with_levelling_days", full, "site levelling start to services finish")
put("equipment_install_days", yard.loc[yard["activity"] == "设备安装与调试", "days"].iloc[0])
put("shed_erection_days", yard.loc[yard["activity"] == "钢构棚安装", "days"].iloc[0])
# when the asset-only path is shifted to start at once on a prepared site: shed erection then equipment work overlap
asset = yard[yard["class"] == "relocatable asset"]
put("asset_window_days", (asset["finish_d"].max() - asset["start_d"].min()).days,
    "first asset activity start to last asset activity finish in the reference schedule")
main_start = date(int(ev["EV09"]), 8, 1)
main_end = date(int(ev["EV10"]), 3, 31)
put("main_works_days", (main_end - main_start).days)
services_end = yard["finish_d"].max()
put("production_window_days", (main_end - services_end).days, "services finish to main-works completion")
put("levelling_to_main_end_days", (main_end - d(level["start"].iloc[0])).days)

# ------------------------------------------------------------------ 3. site-bound works quantities (ring-line yard)
qids = ["Q01", "Q02", "Q03", "Q04", "Q05", "Q06", "Q07", "Q08", "Q09", "Q10", "Q11", "Q12", "Q14", "Q15", "Q16"]
groups = {"foundations": ["Q02", "Q04", "Q05", "Q06", "Q08", "Q10", "Q15", "Q16"],
          "bedding": ["Q01", "Q03", "Q07", "Q09", "Q14"], "slabs": ["Q11", "Q12"]}
vol = sum(ev[q] for q in qids)
put("site_concrete_m3", vol, "cast-in-place concrete of the ring-line yard (appendix items)")
for g, ids in groups.items():
    put(f"site_concrete_{g}_m3", sum(ev[q] for q in ids))
put("site_concrete_per_line_m3", vol / ev["EV11"])
put("site_concrete_per_girder_plan_m3", vol / ev["EV01"])
put("site_concrete_per_girder_reported_m3", vol / ev["EV06"])

plan_lines = (ROOT / "work" / "plan_text.txt").read_text(encoding="utf-8").splitlines()


def table_rows(tno):
    start = plan_lines.index(f"[[TABLE {tno}]]")
    rows = []
    for ln in plan_lines[start + 1:]:
        if ln.startswith("[[/TABLE]]"):
            break
        rows.append([c.strip() for c in ln.split(" | ")])
    return rows


sddc = [r for r in table_rows(19)[1:] if r[0].isdigit()]
yard_sddc_targets = ("存梁区轨道", "五条生产线轨道", "预制场钢构棚基础", "鱼雷罐轨道基础")
sddc_yard = sum(float(r[5]) for r in sddc if r[2] in yard_sddc_targets)
sddc_all = sum(float(r[5]) for r in sddc)
put("sddc_yard_m", sddc_yard, "deep compaction piles under ring-line yard items")
put("sddc_station_m", sddc_all)
dc = [r for r in table_rows(20)[1:] if r[0].isdigit()]
dc_yard = sum(float(r[3]) for r in dc if r[2] in ("存梁区台座", "箱梁横移区", "环形生产线"))
put("dyncomp_yard_m2", dc_yard, "dynamic compaction under ring-line yard items")
put("dyncomp_station_m2", sum(float(r[3]) for r in dc))

# ------------------------------------------------------------------ 4. capacity reconciliation
L, ppl, ped = ev["EV11"], ev["EV12"], ev["EV13"]
r_plan = ev["EV26"]
put("planned_output_per_day", L * r_plan, "lines x planned girders per line per day")
put("reported_planned_output", ev["EV51"])
put("achieved_output_per_day", ev["EV52"])
put("achieved_to_planned", ev["EV52"] / ev["EV51"])
put("achieved_per_line_per_day", ev["EV52"] / L)
put("pedestal_check", L * ppl, "lines x pedestals per line; equals the equipment list count")
W_plan = ped / ev["EV51"]
W_op = ped / ev["EV52"]
put("pedestal_residence_planned_days", W_plan, "Little's law: pedestals / planned output")
put("pedestal_residence_operated_days", W_op, "Little's law: pedestals / achieved output")
W_conv = ev["EV27"] / ev["EV51"]
put("fixed_bed_residence_days", W_conv, "fixed pedestals / planned output")
put("turnover_gain_operated", W_conv / W_op)
put("turnover_gain_planned", W_conv / W_plan)
put("formwork_casts_per_set_reported", ev["EV06"] / ev["EV56"])
put("pedestal_cycles_reported", ev["EV06"] / ped)
put("campaign_days_plan_count_operated_rate", ev["EV01"] / ev["EV52"])
put("campaign_days_reported_count_operated_rate", ev["EV06"] / ev["EV52"])
put("campaign_days_reported_count_planned_rate", ev["EV06"] / ev["EV51"])
put("campaign_share_of_window_pct", 100 * (ev["EV06"] / ev["EV52"]) / out["production_window_days"]["value"])
put("storage_cover_single_days", ev["EV21"] / ev["EV52"])
put("storage_cover_double_days", ev["EV22"] / ev["EV52"])
put("chamber_utilisation_low", ev["EV61"] / 24 * r_plan)
put("chamber_utilisation_high", ev["EV62"] / 24 * r_plan)
put("girder_count_change", ev["EV06"] - ev["EV01"])
put("girder_count_change_pct", 100 * (ev["EV06"] - ev["EV01"]) / ev["EV01"])
put("shed_length_change_m", ev["EV43"] - ev["EV44"])
put("investment_per_line_10k_rmb", ev["EV67"] / L)
put("investment_per_girder_rmb", ev["EV67"] * 1e4 / ev["EV06"])
put("curing_cost_reduction_pct", 100 * (ev["EV66"] - ev["EV65"]) / ev["EV66"])
put("thirty_m_share_pct", 100 * ev["EV04"] / ev["EV01"])

# ------------------------------------------------------------------ 5. package sizes of the reference project
gb = pd.read_csv(RES / "girders_by_bridge.csv")
put("bridge_packages_n", len(gb))
put("bridge_package_min", gb["girders"].min())
put("bridge_package_max", gb["girders"].max())
put("bridge_package_median", gb["girders"].median())
put("bridge_package_sum", gb["girders"].sum())

json.dump(out, open(RES / "reference_results.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
for k, v in out.items():
    print(f"{k:48s} {v['value']}")
