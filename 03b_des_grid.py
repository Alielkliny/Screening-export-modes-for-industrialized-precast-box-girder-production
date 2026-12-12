"""Grid of the ring-line simulation: strength-gain wait against pedestals per line (sensitivity tool)."""
import importlib.util
from pathlib import Path

import pandas as pd

spec = importlib.util.spec_from_file_location("des", Path(__file__).resolve().parent / "03_des_ringline.py")
des = importlib.util.module_from_spec(spec)
spec.loader.exec_module(des)
RES = Path(__file__).resolve().parents[1] / "results"
rows = []
for lo in [2, 3, 4, 5, 6]:
    for peds in [3, 4, 5, 6, 7, 8]:
        r = des.run(f"wait_{lo}_{lo + 1}d_peds_{peds}", reps=20, lines=5, peds=peds, wait=(lo * 24, (lo + 1) * 24))
        r.update(wait_low_d=lo, wait_high_d=lo + 1, peds_per_line=peds)
        rows.append(r)
pd.DataFrame(rows).to_csv(RES / "des_grid.csv", index=False)
