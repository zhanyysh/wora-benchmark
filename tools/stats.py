"""Per-run statistics: median [IQR], exact two-sided Mann-Whitney, Holm correction, Cliff's delta.
The unit of analysis is one run (never one frame). Usage: stats.py runs/main [runs/memory]"""
import csv, pathlib, sys
from collections import defaultdict
from math import comb
import numpy as np

def mann_whitney(x, y):
    """Exact permutation p (ties handled by enumerating midranks x2 with dynamic programming)."""
    z = sorted([*x, *y]); n = len(x)
    r2 = {v: 2 * z.index(v) + z.count(v) + 1 for v in set(z)}  # doubled midranks, integers
    ways = [defaultdict(int) for _ in range(n + 1)]; ways[0][0] = 1
    for v in z:
        for k in range(n - 1, -1, -1):
            for s, c in list(ways[k].items()): ways[k + 1][s + r2[v]] += c
    obs = sum(r2[v] for v in x); mid = n * (len(z) + 1)
    return sum(c for s, c in ways[n].items() if abs(s - mid) >= abs(obs - mid)) / comb(len(z), n)

def cliff(x, y): return float(np.mean(np.sign(np.subtract.outer(x, y))))
def size(d):  # Romano et al. 2006
    d = abs(d); return "negligible" if d < .147 else "small" if d < .33 else "medium" if d < .474 else "large"
def holm(ps):
    out, top = [0.0] * len(ps), 0
    for i, j in enumerate(sorted(range(len(ps)), key=ps.__getitem__)):
        top = max(top, min(1, ps[j] * (len(ps) - i))); out[j] = top
    return out
def load(root, mem=None):
    """{(metric, workload, app): [one value per run]}"""
    d = defaultdict(list)
    for r in csv.DictReader(open(root / "metrics.csv")):
        for k in ("missed_percent", "worst_gap_ms", "cpu_percent", "rtt_ns", "channel_ns_int", "channel_ns_cv121", "channel_ns_bytes64k", "ffi_ns_getpid"):
            if r[k] and not (r["workload"] == "D" and k == "cpu_percent"): d[k, r["workload"], r["app"]].append(float(r[k]))
    for r in csv.DictReader(open(root / "startup.csv")): d["ttid_ms", "start", r["app"]].append(float(r["displayed_ms"]))
    if mem:
        for r in csv.DictReader(open(mem / "memory.csv")):
            if r["foreground"] == "1" and r["at_s"] == "28": d["pss_mb", r["workload"], r["app"]].append(float(r["pss_mb"]))
    return d
def fmt(v):
    q = np.percentile(v, [50, 25, 75]); return "%.4g [%.4g, %.4g]" % tuple(q)

if __name__ == "__main__":
    # checks: textbook value for complete separation with n=10 is 2/C(20,10); identical samples give 1
    assert abs(mann_whitney(range(10), range(10, 20)) - 2 / comb(20, 10)) < 1e-15
    assert mann_whitney([1, 2, 3], [1, 2, 3]) == 1 and holm([.01, .04, .03]) == [.03, .06, .06]
    root = pathlib.Path(sys.argv[1]); d = load(root, pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else None)
    tests = [(m, w, ("flutter", w), ("compose", w)) for m, w in
             [("ttid_ms", "start")] + [(m, w) for m in ("missed_percent", "cpu_percent", "pss_mb") for w in "ABCG"] if d.get((m, w, "flutter"))]
    tests.append(("cpu_percent", "E vs F", ("flutter", "E"), ("flutter", "F")))
    res = []
    for m, label, (a1, w1), (a2, w2) in tests:
        x, y = d[m, w1, a1], d[m, w2, a2]
        res.append([m, label, f"{len(x)}/{len(y)}", fmt(x), fmt(y), float(np.median(x) - np.median(y)), mann_whitney(x, y), cliff(x, y)])
    adj = holm([r[6] for r in res])
    head = ["metric", "workload", "n", "flutter (or E)", "compose (or F)", "median diff", "p", "p_holm", "cliff_d", "size"]
    rows = [r[:5] + ["%.4g" % r[5], "%.2g" % r[6], "%.2g" % p, "%.2f" % r[7], size(r[7])] for r, p in zip(res, adj)]
    with open(root / "stats.csv", "w", newline="") as f: csv.writer(f).writerows([head, *rows])
    print(" | ".join(head)); [print(" | ".join(r)) for r in rows]
    print("\nFlutter only (median of run medians):")
    for k in ("rtt_ns", "channel_ns_int", "channel_ns_cv121", "channel_ns_bytes64k", "ffi_ns_getpid"):
        for (m, w, a), v in d.items():
            if m == k: print(" ", k, w, fmt(v))
