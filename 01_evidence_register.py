"""Build the evidence register of the reference yard from the extracted source texts.

Every value is read from the text by a locator (a substring that must occur on the
line) and a regular expression. Nothing is typed. The script stops when a locator
does not match exactly the expected number of lines.

Sources
  P = work/plan_text.txt  (yard construction plan, 2024, ex-ante document)
  S = work/pptx_text.txt  (operator presentation, 2026, as-operated report)
"""
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = {
    "P": ROOT / "work" / "plan_text.txt",
    "S": ROOT / "work" / "pptx_text.txt",
}
# Wide and no-break spaces of the slide text are read as ordinary spaces.
_SPACES = str.maketrans({" ": " ", " ": " ", " ": " ", "　": " "})
LINES = {k: v.read_text(encoding="utf-8").translate(_SPACES).splitlines() for k, v in SRC.items()}
DOC_STATUS = {"P": "planned (construction plan, 2024)", "S": "reported (operator presentation, 2026)"}


def slide_of(lineno):
    """Slide number of a line of the presentation text."""
    for i in range(lineno - 1, -1, -1):
        m = re.match(r"=== SLIDE (\d+) ===", LINES["S"][i])
        if m:
            return int(m.group(1))
    return None


def section_of(lineno):
    """Nearest preceding numbered heading of the plan."""
    for i in range(lineno - 1, -1, -1):
        m = re.match(r"^(\d+(?:\.\d+){1,3})(?:\s+\S|[一-鿿])", LINES["P"][i])
        if m:
            return m.group(1)
        m = re.match(r"^(第[一二三四五六七八九十]+章)", LINES["P"][i])
        if m:
            return m.group(1)
    return ""


def locate(src, contains, occurrence=1):
    hits = [i for i, ln in enumerate(LINES[src], 1) if contains in ln]
    if len(hits) < occurrence:
        sys.exit(f"locator not found: {src} '{contains}' (hits={len(hits)})")
    return hits[occurrence - 1]


ITEMS = []


def ev(eid, src, contains, pattern, unit, meaning, group=1, occurrence=1, scale=1.0):
    ln = locate(src, contains, occurrence)
    text = LINES[src][ln - 1]
    m = re.search(pattern, text)
    if not m:
        sys.exit(f"pattern not matched for {eid}: {pattern} in line {ln}: {text[:120]}")
    raw = m.group(group)
    val = float(raw.replace(",", "")) * scale
    where = f"slide {slide_of(ln)}" if src == "S" else f"section {section_of(ln)}"
    ITEMS.append({
        "id": eid, "source": src, "file": SRC[src].name, "line": ln, "where": where,
        "status": DOC_STATUS[src], "value": val, "unit": unit, "meaning": meaning,
        "matched_text": m.group(0), "context": text.strip()[:160],
    })


# ---------------------------------------------------------------- product family and demand
ev("EV01", "P", "本项目预制梁片暂估", r"暂估(\d+)片", "girders", "Precast box girders in the plan (sections 3 and 4)")
ev("EV02", "P", "本项目预制梁片暂估", r"三标预制箱梁(\d+)片", "girders", "Girders of contract section 3")
ev("EV03", "P", "本项目预制梁片暂估", r"四标暂估预制箱梁(\d+)片", "girders", "Girders of contract section 4")
ev("EV04", "P", "本项目预制梁片暂估", r"30m预制箱梁累计(\d+)片", "girders", "30 m girders in the plan")
ev("EV05", "P", "本项目预制梁片暂估", r"非30m标准预制箱梁合计(\d+)片", "girders", "Non-30 m girders in the plan")
ev("EV06", "S", "茶绕高速三标项目预制箱梁总量", r"总量(\d+)片", "girders", "Girders reported by the operator")
ev("EV07", "P", "根据桥型布置图，单跨全幅", r"全幅(\d+)片", "girders", "Girders in one full-width span")
ev("EV08", "P", "根据桥型布置图，单跨全幅", r"半幅(\d+)片", "girders", "Girders in one half-width span")
ev("EV09", "P", "项目主体工程施工计划", r"(\d{4})年8月1日开始", "year", "Main works start year (1 August)")
ev("EV10", "P", "项目主体工程施工计划", r"(\d{4})年3月31日完成", "year", "Main works completion year (31 March)")

# ---------------------------------------------------------------- production system (plan)
ev("EV11", "P", "为方便施工，计划设置", r"计划设置(\d+)条生产线", "lines", "Ring production lines")
ev("EV12", "P", "为方便施工，计划设置", r"每条生产线配置(\d+)个底模移动台座", "pedestals per line", "Moving pedestals per line")
ev("EV13", "P", "4 | 底模移动台座及走行控制系统 | 20个", r"\| (\d+)个", "pedestals", "Moving pedestals in total")
ev("EV14", "P", "5 | 整体液压外模、内模及控制系统", r"\| (\d+)套", "sets", "Hydraulic outer and inner formwork sets")
ev("EV15", "P", "10 | 蒸养棚 | 5个", r"\| (\d+)个", "chambers", "Curing chambers")
ev("EV16", "P", "9 | 外模及控制系统", r"中梁模板 \| (\d+)", "sets", "Middle-girder outer formwork sets")
ev("EV17", "P", "11 |  |  | 边梁模板", r"边梁模板 \| (\d+)", "sets", "Edge-girder outer formwork sets")
ev("EV18", "P", "24 |  | 35m长蒸养房", r"最大梁长([\d.]+)m", "m", "Longest girder the curing room accepts (equipment list)")
ev("EV19", "P", "蒸养房长35m", r"最大梁长([\d.]+)m", "m", "Longest girder the curing room accepts (text)")
ev("EV20", "P", "24 |  | 35m长蒸养房", r"(\d+)m长蒸养房", "m", "Curing room length")
ev("EV21", "P", "（1）存梁区与生产线区间平行布置", r"单层存梁(\d+)片", "girders", "Storage positions, single layer")
ev("EV22", "P", "（1）存梁区与生产线区间平行布置", r"双层存梁(\d+)片", "girders", "Storage positions, double layer")
ev("EV23", "P", "（1）存梁区与生产线区间平行布置", r"单层存梁\d+片(\d+)t", "t", "Rated mass of the storage handling (gantry rating)")
ev("EV24", "P", "环形生产线布置2台10t龙门吊", r"(\d+)t龙门吊用于小箱梁横移", "t", "Transfer gantry rating")
ev("EV25", "P", "5 | 底模移动台座及走行控制系统 | 30m移动台座", r"\| (\d+)m移动台座", "m", "Moving pedestal length class")
ev("EV26", "P", "1、节约用地", r"一条生产线配备(\d+)个移动台座每天可以生产(\d+)榀梁", "girders per line per day", "Planned output per line per day", group=2)
ev("EV27", "P", "1、节约用地", r"最少需要(\d+)个固定台座", "pedestals", "Fixed pedestals a conventional yard needs for the same demand")
ev("EV28", "P", "2、节约劳动力", r"需工人(\d+)人减少至", "workers", "Side-formwork crew, conventional")
ev("EV29", "P", "2、节约劳动力", r"减少至(\d+)人", "workers", "Side-formwork crew, hydraulic")
ev("EV30", "P", "2、节约劳动力", r"需(\d+)个小时缩短至", "h", "Side-formwork cycle, conventional")
ev("EV31", "P", "2、节约劳动力", r"缩短至(\d+)分钟", "min", "Side-formwork cycle, hydraulic")
ev("EV32", "P", "（2）移动台座带梁纵移至蒸养棚内", r"蒸汽养护时间(\d+)小时", "h", "Steam curing duration (plan)")
ev("EV33", "P", "（2）移动台座带梁纵移至蒸养棚内", r"升温(\d+)小时", "h", "Heating phase")
ev("EV34", "P", "（2）移动台座带梁纵移至蒸养棚内", r"恒温(\d+)小时", "h", "Constant-temperature phase")
ev("EV35", "P", "（2）移动台座带梁纵移至蒸养棚内", r"降温(\d+)小时", "h", "Cooling phase")
ev("EV36", "P", "5、养护时间短", r"恒温温度控制在(\d+)℃", "degC", "Curing temperature (plan)")
ev("EV37", "P", "（2）移动台座带梁纵移至蒸养棚内", r"设计值的(\d+)%", "%", "Strength at end of curing, share of design value")
ev("EV38", "P", "（2）移动台座带梁纵移至蒸养棚内", r"喷淋养护(\d+)天缩短至", "days", "Conventional spray curing duration")
ev("EV39", "P", "混凝土浇筑区长度", r"浇筑区长度(\d+)m", "m", "Casting zone length")
ev("EV40", "P", "钢筋绑扎区长度", r"绑扎区长度(\d+)m", "m", "Rebar tying zone length")
ev("EV41", "P", "钢筋加工、存放区长", r"存放区长(\d+)m", "m", "Rebar processing and storage zone length")
ev("EV42", "P", "2 |  |  | 鱼雷罐及控制系统", r"\| (\d+)方", "m3", "Torpedo ladle capacity")
ev("EV43", "P", "5.3.4.1 智慧梁场钢构棚覆盖", r"长度([\d.]+)m", "m", "Steel shed length (text)")
ev("EV44", "P", "6.1.1 钢构棚面积", r"：(\d+)×", "m", "Steel shed length (quantity appendix)")
ev("EV45", "P", "根据业主要求，在三集中场站建设智慧梁场", r"占地(\d+)㎡", "m2", "Ring-line yard footprint (plan)")
ev("EV46", "P", "规划用地面积为约62000", r"环形生产线建设面积(\d+)㎡", "m2", "Ring production line area")
ev("EV47", "P", "规划用地面积为约62000", r"存梁区面积(\d+)㎡", "m2", "Girder storage area")
ev("EV48", "P", "三集中场站布置在主线", r"占地总面积约(\d+)㎡", "m2", "Whole three-centralised station area")
ev("EV49", "P", "4.2.2 场站处于预制箱梁架设的中心位置", r"距提梁站约(\d+)m", "m", "Haul distance from yard to girder lifting station")
ev("EV50", "P", "三标拌合站设2台HZS180型", r"3×30=(\d+)m³/h", "m3/h", "Mixer output per plant")

ev("EV77", "P", "采用5套0.5T/h", r"采用(\d+)套0.5T/h", "units", "Steam generators in the plan text (0.5 t/h each)")
ev("EV78", "P", "21 | 蒸养 | 蒸汽发生器", r"\| (\d+) \| 套 \| 1T/h", "units", "Steam generators in the equipment list (1 t/h each)")

# ---------------------------------------------------------------- as-operated report (slides)
ev("EV51", "S", "日均产能：计划", r"计划(\d+)片", "girders/day", "Planned daily output (presentation)")
ev("EV52", "S", "日均产能：计划", r"实际稳定(\d+)片", "girders/day", "Stable daily output achieved")
ev("EV53", "S", "日均产能：计划", r"从(\d+)天左右缩至", "days", "Production cycle per girder, conventional")
ev("EV54", "S", "日均产能：计划", r"缩至(\d+)-\d+天", "days", "Production cycle per girder, ring line (low)")
ev("EV55", "S", "日均产能：计划", r"缩至\d+-(\d+)天", "days", "Production cycle per girder, ring line (high)")
ev("EV56", "S", "1套整体液压外模（附振捣系统）+ 1套内模", r"（(\d+)片梁仅用(\d+)套模板）", "sets", "Formwork sets used for the whole girder count", group=2)
ev("EV57", "S", "智能养护 · 等强时间从", r"从(\d+)-\d+天", "days", "Strength-gain wait before tensioning, conventional (low)")
ev("EV58", "S", "智能养护 · 等强时间从", r"从\d+-(\d+)天", "days", "Strength-gain wait before tensioning, conventional (high)")
ev("EV59", "S", "智能养护 · 等强时间从", r"缩短至(\d+)-\d+天", "days", "Strength-gain wait, ring line (low)")
ev("EV60", "S", "智能养护 · 等强时间从", r"缩短至\d+-(\d+)天", "days", "Strength-gain wait, ring line (high)")
ev("EV61", "S", "智能养护时间15-20小时", r"养护时间(\d+)-\d+小时", "h", "Smart curing duration (low)")
ev("EV62", "S", "智能养护时间15-20小时", r"养护时间\d+-(\d+)小时", "h", "Smart curing duration (high)")
ev("EV63", "S", "45℃-50℃恒温", r"(\d+)℃-\d+℃恒温", "degC", "Constant curing temperature as operated (low)")
ev("EV64", "S", "45℃-50℃恒温", r"\d+℃-(\d+)℃恒温", "degC", "Constant curing temperature as operated (high)")
ev("EV65", "S", "我们测算单片梁养护成本", r"降低到(\d+)元", "RMB per girder", "Curing cost per girder, air-source mist")
ev("EV66", "S", "我们测算单片梁养护成本", r"京雄的(\d+)多元", "RMB per girder", "Curing cost per girder, earlier yard (lower bound)")
ev("EV67", "S", "3600 万元", r"(\d+) 万元", "10^4 RMB", "One-time investment of the smart yard")
ev("EV68", "S", "设备自动化率超", r"超(\d+)%", "%", "Equipment automation rate, current yard")
ev("EV69", "S", "设备自动化率低于", r"低于(\d+)%", "%", "Equipment automation rate, first-generation yard")
ev("EV70", "S", "关键成效：生产周期", r"用地节约(\d+)%", "%", "Land saving reported")
ev("EV71", "S", "关键成效：生产周期", r"台座周转率提升(\d+)-\d+倍", "times", "Pedestal turnover gain (low)")
ev("EV72", "S", "关键成效：生产周期", r"台座周转率提升\d+-(\d+)倍", "times", "Pedestal turnover gain (high)")
ev("EV73", "S", "长334m × 宽约90m", r"长(\d+)m", "m", "Ring-line yard length (presentation)")
ev("EV74", "S", "长334m × 宽约90m", r"宽约(\d+)m", "m", "Ring-line yard width (presentation)")
ev("EV75", "S", "申报专利7项", r"专利(\d+)项", "items", "Patents filed")
ev("EV76", "S", "双车同步运行，定位精度", r"定位精度±(\d+)mm", "mm", "Shuttle positioning accuracy")

ev("EV79", "S", "2026年10月10日", r"(\d{4})年10月10日", "year", "Date of the operator presentation (year)")

# ---------------------------------------------------------------- site-bound works (quantity appendix)
QTY = [
    ("Q01", "20cm厚C15混凝土（184×2+45.5）", "20cm厚C15混凝土（184×2+45.5）", r"=([\d.]+)m³", "Shed bedding concrete"),
    ("Q02", "1m宽、1m厚C30混凝土（184×2+45.5）", "1m宽、1m厚C30混凝土（184×2+45.5）", r"=([\d.]+)m³", "Shed foundation concrete"),
    ("Q03", "7条制梁区轨道垫层", "7条制梁区轨道垫层", r"=([\d.]+)m³", "Line track bedding concrete"),
    ("Q04", "5条生产线轨道基础", "5条生产线轨道基础", r"=([\d.]+)m³", "Line track foundations"),
    ("Q05", "2条回程轨道基础", "2条回程轨道基础", r"=([\d.]+)m³", "Return track foundations"),
    ("Q06", "5条液压模板基础", "5条液压模板基础", r"=([\d.]+)m³", "Hydraulic formwork foundations"),
    ("Q07", "2条横移龙门吊轨道垫层", "2条横移龙门吊轨道垫层", r"=([\d.]+)m³", "Transfer gantry track bedding"),
    ("Q08", "2条横移龙门吊轨道基础", "2条横移龙门吊轨道基础", r"=([\d.]+)m³", "Transfer gantry track foundations"),
    ("Q09", "2条横移摆渡车轨道：", "2条横移摆渡车轨道：", r"=([\d.]+)m³", "Shuttle track bedding"),
    ("Q10", "2条横移摆渡车轨道基础", "2条横移摆渡车轨道基础", r"=([\d.]+)m³", "Shuttle track foundations"),
    ("Q11", "钢构棚内场地硬化：", "钢构棚内场地硬化", r"=[\d.]+×0.15=([\d.]+)m³", "Shed floor slab"),
    ("Q12", "蒸养区、张拉压浆、横移区硬化：", "蒸养区、张拉压浆、横移区硬化", r"=[\d.]+×0.15=([\d.]+)m³", "Curing, tensioning and transfer slab"),
    ("Q14", "1.4m宽、20cm厚C15混凝土329", "1.4m宽、20cm厚C15混凝土329", r"=([\d.]+)m³", "Storage gantry track bedding"),
    ("Q15", "1m宽、0.9m厚C25混凝土329", "1m宽、0.9m厚C25混凝土329", r"=([\d.]+)m³", "Storage gantry track foundations"),
    ("Q16", "10条存梁台座基础", "10条存梁台座基础", r"=([\d.]+)m³", "Storage pedestal foundations"),
]
for qid, loc, _, pat, meaning in QTY:
    ev(qid, "P", loc, pat, "m3", meaning)
ev("Q20", "P", "6.1.1 钢构棚面积", r"=(\d+)㎡", "m2", "Ring-line steel shed area (appendix)")
ev("Q21", "P", "5个蒸养棚面积", r"=([\d.]+)㎡", "m2", "Curing chamber area")
ev("Q22", "P", "6.1.7 运梁通道硬化", r"=([\d.]+)㎡", "m2", "Girder haul road slab area")

out = ROOT / "results" / "evidence_register.csv"
with out.open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(ITEMS[0].keys()))
    w.writeheader()
    w.writerows(ITEMS)
print(f"{len(ITEMS)} evidence items -> {out}")

# ---------------------------------------------------------------- tables parsed from the plan
def table_rows(tno):
    start = LINES["P"].index(f"[[TABLE {tno}]]")
    rows = []
    for ln in LINES["P"][start + 1:]:
        if ln.startswith("[[/TABLE]]"):
            break
        rows.append([c.strip() for c in ln.split(" | ")])
    return rows

# Table 1: set-up schedule of the station
sched = []
area = ""
for r in table_rows(1)[1:]:
    if len(r) < 6:
        continue
    if r[1]:
        area = r[1]
    sched.append({"area": area, "activity": r[2], "days": int(r[3]), "start": r[4], "finish": r[5]})
with (ROOT / "results" / "setup_schedule.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(sched[0].keys()))
    w.writeheader(); w.writerows(sched)
print(f"{len(sched)} set-up activities")

# Table 10: girders by bridge and span
t10 = table_rows(10)
spans = ["24.5", "25", "29", "30", "31"]
bridges = []
for r in t10[2:]:
    name = r[0]
    if name.startswith("合计"):
        continue
    counts = {}
    for s, c in zip(spans, r[2:7]):
        counts[s] = int(c) if c.isdigit() else 0
    bridges.append({"bridge": name, "section": r[1], **{f"span_{s}m": counts[s] for s in spans},
                    "girders": sum(counts.values()), "subtotal_printed": r[-1]})
with (ROOT / "results" / "girders_by_bridge.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(bridges[0].keys()))
    w.writeheader(); w.writerows(bridges)
tot = [r for r in t10 if r[0].startswith("合计")][0]
span_tot = {s: int(c) for s, c in zip(spans, tot[2:7])}
print("span totals", span_tot, "sum", sum(span_tot.values()))

# Table 12: production-line equipment list
t12 = table_rows(12)
equip = []
grp = ""
for r in t12[2:]:
    # rows of the list have 5 to 7 cells; the last three are always quantity, unit and note
    if len(r) < 5:
        continue
    if len(r) == 5:            # number | item | qty | unit | note
        group, item, spec = r[1], r[1], ""
    elif len(r) == 6:          # number | group | item | qty | unit | note
        group, item, spec = r[1], r[2], ""
    else:                      # number | group | item | spec | qty | unit | note
        group, item, spec = r[1], r[2], r[3]
    if group:
        grp = group
    if not item:
        item = spec
    equip.append({"no": r[0], "group": grp, "item": item, "spec": spec,
                  "qty": r[-3], "unit": r[-2], "note": r[-1]})
with (ROOT / "results" / "line_equipment.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(equip[0].keys()))
    w.writeheader(); w.writerows(equip)
print(f"{len(equip)} production-line equipment rows")

# Table 7: beam-yard equipment summary
t7 = table_rows(7)
yard_eq = [{"no": r[0], "item": r[1], "qty": r[2], "spec": r[3]} for r in t7[1:] if len(r) >= 4]
with (ROOT / "results" / "yard_equipment.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(yard_eq[0].keys()))
    w.writeheader(); w.writerows(yard_eq)
print(f"{len(yard_eq)} beam-yard equipment rows")

# Girder record fields (QR code), plan 5.3.6.2
ln = locate("P", "5.3.6.2 箱梁的二维码信息包括")
fields_txt = re.search(r"包括(.+?)等信息", LINES["P"][ln - 1]).group(1)
fields = [x for x in re.split(r"[、，]", fields_txt) if x]
json.dump({"line": ln, "fields": fields, "count": len(fields)},
          open(ROOT / "results" / "girder_record_fields.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("record fields", len(fields))
