"""Data-quality check of a run directory. Usage: qc.py runs/main"""
import csv, json, pathlib, re, sys
from collections import defaultdict
root = pathlib.Path(sys.argv[1]); g = defaultdict(list)
for r in csv.DictReader(open(root / "metrics.csv")): g[r["workload"], r["app"]].append(r)
F = lambda r, k: f"{float(r[k]):.4g}" if r.get(k) else "-"
for k, rs in sorted(g.items()):
    print("\n", *k, "n =", len(rs), "errors =", sum(r["error"] == "True" for r in rs), "same_thread =", {r["same_thread"] for r in rs})
    for c in rs[0]:
        if c in ("run", "app", "workload", "error", "same_thread"): continue
        v = [r[c] if c in ("source", "ui") else F(r, c) for r in rs]
        if any(x not in ("-", "") for x in v): print("  %-18s" % c, *v)
print()
for d in sorted(p for p in root.iterdir() if p.is_dir()):
    m = json.loads((d / "meta.json").read_text()); p = [int(x) for x in (d / "presents.txt").read_text().split()]
    big = [round((y - x) / 1e6) for x, y in zip(p, p[1:]) if y - x > 400e6]
    if big or not m["after"]["awake"]: print("long gaps ms", d.name, big, "awake", m["after"]["awake"])
ms = [json.loads(p.read_text()) for p in root.glob("*/meta.json")]
print("temp", min(m["before"]["temp_c"] for m in ms), max(m["after"]["temp_c"] for m in ms), "battery", min(m["after"]["battery"] for m in ms), max(m["before"]["battery"] for m in ms))
