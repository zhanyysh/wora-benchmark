# Flutter vs. Jetpack Compose benchmark

Benchmark applications, scripts and raw data for the paper *Write Once, Run Anywhere? A Pragmatic Assessment of Flutter vs. Jetpack Compose on a Budget Android Phone* by Zhanyshbek Tynybekov.

## Contents

| Path | What it is |
|---|---|
| `flutter_app/` | Flutter application (Flutter 3.50.1), including the NDK sensor code in C |
| `compose_app/` | Jetpack Compose application (BOM 2026.06.01) |
| `shared/` | Sensor and simulated vision sources and test images used by both applications |
| `tools/` | Runner, metrics, data checks, statistics and figures |
| `runs/main/` | Main data: 110 workload runs and 40 cold starts |
| `runs/memory_once/` | Memory data used in the paper, one reading per run |
| `runs/memory/` | **Rejected** memory series with six readings per run; kept because the paper describes why it was rejected. Its `gl_mb` column holds the EGL value by mistake |
| `runs/pilot/`, `runs/calib_*/`, `smoke/` | Trial runs, not used in the results. `calib_*` were used to choose the load of workload G |
| `figures/` | Figures of the paper |

In `runs/main`, use `cpu_percent` and the frame metrics. `pss_mb` there was read just after each run ended and is not the memory result of the paper; `cpu_percent` of workload D is not meaningful.

## Workloads

A: list scrolling. B: vector graphics. G: the scene of B drawn eight times per frame. C: sensors and simulated vision. D: cost of one call (Flutter only). E and F: the same sensors through platform channels and through NDK + FFI (Flutter only).

## Reproduce the analysis

Python with `numpy` and `matplotlib`:

```
python tools/metrics.py runs/main
python tools/stats.py runs/main runs/memory_once
python tools/figures.py runs/main figures runs/memory_once
```

## Repeat the measurements

The scripts were written for Windows and a USB phone with Android 10. Build and install both release applications, keep the screen on, then run:

```
python tools/run_bench.py --out runs/new --reps 10 --seconds 30 --cooldown 5 --scale 8 --startup 20
python tools/mem_series.py runs/new_memory 10
```

An interrupted series continues when the same command is run again.
