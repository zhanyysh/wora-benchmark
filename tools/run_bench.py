"""Run the benchmark on a USB phone. Example: run_bench.py --out runs/pilot --reps 1 --seconds 10"""
import argparse, json, os, pathlib, random, re, subprocess, sys, time
ADB = os.path.join(os.environ["LOCALAPPDATA"], "Android", "Sdk", "platform-tools", "adb.exe")
APPS = {"flutter": "kg.wora.wora_flutter", "compose": "kg.wora.wora_compose"}

def sh(cmd, timeout=20):
    return subprocess.run([ADB, "-d", "shell", cmd], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout).stdout

def state():
    b = sh("dumpsys battery")
    return {"battery": int(re.search(r"level: (\d+)", b)[1]),
            "temp_c": int(re.search(r"temperature: (\d+)", b)[1]) / 10,
            "awake": "mWakefulness=Awake" in sh("dumpsys power | grep mWakefulness=")}

def cpu(pid):
    """Process CPU ticks (user + system) and device uptime in seconds."""
    stat, up = sh(f"cat /proc/{pid}/stat; cat /proc/uptime").strip().splitlines()[-2:]
    f = stat.rsplit(")", 1)[1].split()
    return int(f[11]) + int(f[12]), float(up.split()[0])

def run(app, workload, seconds, dest, scale=1):
    pkg = APPS[app]
    result = f"/sdcard/Android/data/{pkg}/files/result.csv"
    prefix = "SurfaceView - " if app == "flutter" else ""
    layer = f"{prefix}{pkg}/{pkg}.MainActivity#0"
    meta = {"app": app, "workload": workload, "seconds": seconds, "scale": scale, "before": state()}
    if not meta["before"]["awake"]:
        sys.exit("The phone screen is off. Unlock it and start again.")
    sh(f"am force-stop {pkg}; rm -f {result}; logcat -c")
    sh(f"am start -n {pkg}/.MainActivity --es workload {workload} --ei seconds {seconds} --ei scale {scale}")
    started, presents, first, last, pid = time.time(), set(), None, None, ""
    while time.time() - started < seconds + 40:
        time.sleep(0.8)
        pid = pid or sh(f"pidof {pkg}").strip()
        if workload != "D":
            for line in sh(f"dumpsys SurfaceFlinger --latency '{layer}'").splitlines()[1:]:
                p = line.split()
                if len(p) == 3 and all(x.isdigit() for x in p) and 0 < int(p[1]) < 2**62:
                    presents.add(int(p[1]))
        elapsed = time.time() - started
        if pid and elapsed > 3 and elapsed < seconds:
            last = cpu(pid)
            first = first or last
        if sh(f"ls {result} 2>/dev/null").strip():
            break
    else:
        meta["error"] = sh("logcat -d -t 400")[-6000:]
    if first and last and last[1] > first[1]:
        meta["cpu_percent"] = (last[0] - first[0]) / (last[1] - first[1])  # 100 ticks per second
    mem = sh(f"dumpsys meminfo {pkg}")
    m = re.search(r"TOTAL\s+(\d+)", mem)
    meta["pss_mb"] = int(m[1]) / 1024 if m else None
    m = re.search(r"Displayed .*?\+(?:(\d+)s)?(\d+)ms", sh("logcat -d | grep 'Displayed kg.wora'"))
    meta["displayed_ms"] = int(m[1] or 0) * 1000 + int(m[2]) if m else None
    meta["after"] = state()
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "app.csv").write_text(sh(f"cat {result}", 60), encoding="utf-8")
    (dest / "presents.txt").write_text("\n".join(map(str, sorted(presents))))
    (dest / "meta.json").write_text(json.dumps(meta, indent=1))
    sh(f"am force-stop {pkg}")
    return meta

def startup(reps, out):
    """Alternating cold starts after identical compilation. The first pair is a discarded warm-up."""
    rows = ["rep,app,displayed_ms,fully_drawn_ms"]
    def ms(kind, pkg):
        m = re.search(kind + r" " + re.escape(pkg) + r"\S*?:? \+(?:(\d+)s)?(?:(\d+)ms)?", sh("logcat -d -s ActivityTaskManager:I"))
        return int(m[1] or 0) * 1000 + int(m[2] or 0) if m else ""
    for rep in range(reps + 1):
        for app in (list(APPS) if rep % 2 else list(APPS)[::-1]):
            pkg = APPS[app]
            sh(f"am force-stop {pkg}; logcat -c"); time.sleep(2)
            sh(f"am start -n {pkg}/.MainActivity --es workload A --ei seconds 30"); time.sleep(4)
            row = f"{rep},{app},{ms('Displayed', pkg)},{ms('Fully drawn', pkg)}"
            sh(f"am force-stop {pkg}"); print("startup", row, flush=True)
            if rep: rows.append(row)
    (out / "startup.csv").write_text("\n".join(rows) + "\n")

if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--out", required=True); a.add_argument("--reps", type=int, default=10)
    a.add_argument("--seconds", type=int, default=30); a.add_argument("--cooldown", type=int, default=5)
    a.add_argument("--workloads", default="ABCDEFG"); a.add_argument("--scale", type=int, default=1)
    a.add_argument("--startup", type=int, default=0); a = a.parse_args()
    out = pathlib.Path(a.out); rng = random.Random(1); out.mkdir(parents=True, exist_ok=True)
    for pkg in APPS.values():
        print(pkg, "compile:", sh(f"cmd package compile -m speed-profile -f {pkg}", 90).strip(), flush=True)
    if a.startup and not (out / "startup.csv").exists():
        startup(a.startup, out)
    for rep in range(1, a.reps + 1):
        jobs = [(app, w) for w in a.workloads for app in (("flutter", "compose") if w in "ABCG" else ("flutter",))]
        rng.shuffle(jobs)
        for app, w in jobs:
            dest = out / f"{w}_{app}_{rep:02d}"
            if (dest / "meta.json").exists():
                continue
            m = run(app, w, a.seconds, dest, a.scale if w == "G" else 1)
            print(rep, w, app, "ERROR" if "error" in m else "ok", f"cpu={m.get('cpu_percent') or 0:.1f}%",
                  f"pss={m['pss_mb'] or 0:.0f}MB temp={m['after']['temp_c']}", flush=True)
            time.sleep(a.cooldown)
