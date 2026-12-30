"""Figures for the paper: every dot is one run, the bar is the median. Usage: figures.py runs/main figures [runs/memory]"""
import pathlib, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, numpy as np
from stats import load
root, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]); out.mkdir(exist_ok=True)
d = load(root, pathlib.Path(sys.argv[3]) if len(sys.argv) > 3 else None)
C = {"flutter": "#257de0", "compose": "#f47230"}; N = {"flutter": "Flutter", "compose": "Compose"}
MK = {"flutter": "o", "compose": "s"}  # shape repeats the colour for greyscale print
plt.rcParams.update({"font.family": "Arial", "font.size": 8, "text.color": "#191919", "axes.labelcolor": "#191919",
    "xtick.color": "#666666", "ytick.color": "#191919", "axes.edgecolor": "#d9d9d9", "axes.spines.top": False,
    "axes.spines.right": False, "axes.spines.left": False, "axes.grid": True, "axes.grid.axis": "x", "grid.color": "#ececec",
    "grid.linewidth": .6, "axes.axisbelow": True, "pdf.fonttype": 42, "ytick.major.size": 0})
rng = np.random.default_rng(0)
def side(ax, y, text):
    """Medians go in their own column, so they are never read as the value of the nearest dot."""
    ax.text(1.09, y, text, transform=ax.get_yaxis_transform(), ha="right", va="center", fontsize=7.5)
    if not getattr(ax, "headed", 0):
        ax.headed = 1; ax.text(1.09, 1.0, "median", transform=ax.transAxes, ha="right", va="bottom", fontsize=7, color="#666666")
def strip(ax, rows, xlabel, fmt):
    """rows: (label, metric, workload, [(app, colour key)])"""
    ticks = []
    for i, (label, m, w) in enumerate(rows):
        for app, off in (("flutter", -.2), ("compose", .2)):
            v = np.array(d[m, w, app]); y = i + off; med = np.median(v)
            ax.scatter(v, y + rng.uniform(-.09, .09, len(v)), s=20, marker=MK[app], color=C[app], alpha=.75, edgecolor="white", linewidth=.5, zorder=3)
            ax.plot([med, med], [y - .17, y + .17], color="#191919", lw=1.5, zorder=4)
            side(ax, y, fmt % med)
        ticks.append(label)
    ax.set_yticks(range(len(rows)), ticks); ax.set_ylim(len(rows) - .5, -.5); ax.set_xlabel(xlabel)
    ax.set_xlim(left=0); ax.margins(x=.12)
def legend(fig, y=1.0):
    h = [plt.Line2D([], [], ls="", marker=MK[a], color=C[a], ms=5, label=N[a]) for a in C] + [plt.Line2D([], [], color="#191919", lw=1.5, label="median")]
    fig.legend(handles=h, loc="upper center", ncol=3, frameon=False, bbox_to_anchor=(.5, y))
def save(fig, name):
    for e in ("pdf", "png"): fig.savefig(out / f"{name}.{e}", dpi=300, bbox_inches="tight")
W = {"A": "A  List scroll", "B": "B  Graphics", "C": "C  Sensors + CV", "G": "G  Graphics ×8"}
fig, ax = plt.subplots(2, 1, figsize=(3.5, 4.4))
strip(ax[0], [(W[w], "cpu_percent", w) for w in W], "Process CPU, % of one core", "%.0f")
strip(ax[1], [(W[w], "missed_percent", w) for w in W], "Missed display refreshes, %", "%.2g")
legend(fig, 1.02); fig.tight_layout(rect=(0, 0, 1, .97)); save(fig, "fig_cpu_missed")
fig, ax = plt.subplots(figsize=(3.5, 1.5)); strip(ax, [("Cold start", "ttid_ms", "start")], "Time to initial display, ms", "%.0f")
legend(fig, 1.08); save(fig, "fig_startup")
fig, ax = plt.subplots(figsize=(3.5, 1.5))
for i, (w, lab) in enumerate((("E", "Platform channel\n(one message per event)"), ("F", "NDK + FFI\n(drained once per frame)"))):
    v = np.array(d["cpu_percent", w, "flutter"]); med = np.median(v)
    ax.scatter(v, i + rng.uniform(-.12, .12, len(v)), s=20, color=C["flutter"], alpha=.75, edgecolor="white", linewidth=.5, zorder=3)
    ax.plot([med, med], [i - .22, i + .22], color="#191919", lw=1.5, zorder=4)
    side(ax, i, "%.1f" % med)
ax.set_yticks([0, 1], ["Platform channel\n(one message per event)", "NDK + FFI\n(drained once per frame)"]); ax.set_ylim(1.5, -.5)
ax.set_xlim(0, 44); ax.set_xlabel("Flutter process CPU, % of one core"); save(fig, "fig_interop")
if any(k[0] == "pss_mb" for k in d):
    fig, ax = plt.subplots(figsize=(3.5, 2.6)); strip(ax, [(W[w], "pss_mb", w) for w in W], "Memory after 28 s of load (PSS), MB", "%.0f")
    legend(fig, 1.0); save(fig, "fig_memory")
