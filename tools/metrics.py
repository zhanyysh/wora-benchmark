"""Compute per-run metrics from a run directory. Usage: metrics.py runs/pilot"""
import csv, json, pathlib, statistics as st, sys
VSYNC = 16680566

def analyse(d):
    meta = json.loads((d / "meta.json").read_text())
    rows = [l.split(",") for l in (d / "app.csv").read_text(encoding="utf-8").splitlines()]
    marks = [(r[1], int(r[2]) * 1000) for r in rows if r[0] == "MARK"]
    info = {r[1]: r[2] for r in rows if r[0] == "INFO"}
    m = {"run": d.name, "app": meta["app"], "workload": meta["workload"], "error": "error" in meta,
         "cpu_percent": meta.get("cpu_percent"), "pss_mb": meta["pss_mb"],
         "displayed_ms": meta["displayed_ms"], "fully_drawn_ms": info.get("fullyDrawnMs"),
         "same_thread": info.get("dartTid") == info.get("mainTid") if "dartTid" in info else None}
    t = dict(marks)
    if "start" not in t or "end" not in t:
        return m
    lo, hi = t["start"] + 2_000_000_000, t["end"]
    if meta["workload"] == "A":  # only time inside a scroll counts, never the pauses
        windows, begin = [], None
        for name, at in marks:
            if name == "scroll_start": begin = at
            if name == "scroll_end" and begin and begin >= lo and at <= hi:
                windows.append((begin + 3 * VSYNC, at))  # skip pipeline latency at the start
    else:
        windows = [(lo, hi)]
    presents = [int(x) for x in (d / "presents.txt").read_text().split()]
    gaps, shown = [], 0
    for a, b in windows:
        p = [x for x in presents if a <= x <= b]
        shown += len(p)
        gaps += [y - x for x, y in zip(p, p[1:])]
    if gaps:
        steps = [max(1, round(g / VSYNC)) for g in gaps]
        gaps.sort()
        m |= {"missed_percent": 100 * sum(s - 1 for s in steps) / sum(steps),
              "interval_p99_ms": gaps[int(len(gaps) * .99)] / 1e6, "worst_gap_ms": gaps[-1] / 1e6,
              "frames_shown": shown}
    counts = {r[1]: list(map(int, r[2:])) for r in rows if r[0] == "COUNT"}
    if counts:
        m |= {"source": "/".join(map(str, counts["source"])), "ui": "/".join(map(str, counts["ui"]))}
    for r in rows:
        if r[0] in ("RTT_NS", "CHANNEL_NS", "FFI_NS"):
            v = [float(x) for x in r[1 if r[0] == "RTT_NS" else 2:] if x]
            if v: m[r[0].lower() + ("" if r[0] == "RTT_NS" else "_" + r[1])] = round(st.median(v), 1)
    return m

if __name__ == "__main__":
    root = pathlib.Path(sys.argv[1])
    data = [analyse(d) for d in sorted(root.iterdir()) if (d / "meta.json").exists()]
    keys = list(dict.fromkeys(k for r in data for k in r))
    with open(root / "metrics.csv", "w", newline="") as f:
        w = csv.DictWriter(f, keys); w.writeheader(); w.writerows(data)
    for r in data:
        print({k: round(v, 2) if isinstance(v, float) else v for k, v in r.items() if v is not None})
