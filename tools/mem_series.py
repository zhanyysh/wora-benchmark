"""Memory while a workload is running, ONE dumpsys meminfo reading per run.
Repeated readings in one run gave results that disagree with single readings, so they are not used.
Usage: mem_series.py runs/memory_once [reps]. Resumable."""
import pathlib, random, re, sys, time
from run_bench import APPS, sh, state
out = pathlib.Path(sys.argv[1]); reps = int(sys.argv[2]) if len(sys.argv) > 2 else 10
out.mkdir(parents=True, exist_ok=True); f = out / "memory.csv"
if not f.exists(): f.write_text("rep,app,workload,at_s,t_s,pss_mb,gl_mb,native_mb,foreground\n")
done = {tuple(l.split(",")[:4]) for l in f.read_text().splitlines()}
rng = random.Random(2)
# first a short time profile of the two scenes that disagreed, then the main series at 28 s
plan = [[(a, w, t) for a in ["compose"] for w in "BG" for t in (10, 18)] for _ in range(2)]
plan += [[(a, w, 28) for w in "ABCG" for a in APPS] for _ in range(reps)]
for rep, jobs in enumerate(plan, -1):
    rng.shuffle(jobs)
    for app, w, at in jobs:
        if (str(rep), app, w, str(at)) in done: continue
        if not state()["awake"]: sys.exit("The phone screen is off. Unlock it and start again.")
        pkg = APPS[app]
        sh(f"am force-stop {pkg}; am start -n {pkg}/.MainActivity --es workload {w} --ei seconds 30 --ei scale {8 if w == 'G' else 1}")
        t0 = time.time(); time.sleep(at); t = time.time() - t0
        m = sh(f"dumpsys meminfo {pkg}; dumpsys activity activities | grep mResumedActivity")
        v = lambda k: (int(x[1]) / 1024 if (x := re.search(rf"^\s*{k}\s+(\d+)", m, re.M)) else 0)
        row = f"{rep},{app},{w},{at},{t:.1f},{v('TOTAL'):.1f},{v('GL mtrack'):.1f},{v('Native Heap'):.1f},{int(pkg in m.split('mResumedActivity')[-1])}"
        sh(f"am force-stop {pkg}")
        with open(f, "a") as h: h.write(row + "\n")
        print(row, flush=True); time.sleep(3)
