"""Paired, deterministic erasure study. Run with python -m study.experiment."""
import csv
import io
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import numpy as np

from .fixtures import TRACKS, load

SCALE = 1 << 20
STEP = 1024
N = 4096
RADIUS = 24
SEEDS = (113, 271, 389, 503, 619)


def limited(values):
    result = values.copy()
    for i in range(1, len(result)):
        delta = result[i] - result[i - 1]
        result[i] = result[i - 1] + max(-STEP, min(STEP, delta))
    return result


def mask_for(seed, gap):
    """One interior burst per block. Always erase 128 samples."""
    rng = np.random.default_rng(seed)
    mask = np.zeros(N, dtype=bool)
    block = 32 * gap
    for start in range(0, N, block):
        a = start + rng.integers(1, block - gap)
        mask[a:a + gap] = True
    return mask


def scan(path, data, rate, step, missing=None):
    if missing is None:
        missing = np.zeros(len(data), dtype=bool)
    path.write_text("\n".join("?" if lost else str(x) for x, lost in zip(data, missing)))
    start = perf_counter_ns()
    proc = subprocess.run(["build/slewspan", "bounds", "22050", str(rate), str(RADIUS),
                           str(step), str(path)], capture_output=True, check=True)
    ms = (perf_counter_ns() - start) / 1e6
    rows = np.loadtxt(io.BytesIO(proc.stdout), delimiter=",", skiprows=1, dtype=np.int64)
    return rows[:, 1:].reshape(-1, 4, 2), ms


def reference(path, data, rate):
    result, _ = scan(path, data, rate, 65535)
    if not np.all(result[:, 3, 0] == result[:, 3, 1]):
        raise AssertionError("fully observed signal has nonzero width")
    return result[:, 3, 0]


def miss_count(truth, bounds):
    return int(((truth < bounds[:, 0]) | (truth > bounds[:, 1])).sum())


def evaluate(path, raw, seed, rate, gap):
    signal = limited(raw)
    missing = mask_for(seed, gap)
    bounds, ms = scan(path, signal, rate, STEP, missing)
    truth = reference(path, signal, rate)
    active = bounds[:, 0, 1] > bounds[:, 0, 0]
    widths = bounds[active, :, 1] - bounds[active, :, 0]
    if np.any(widths[:, 1:] > widths[:, :-1]) or miss_count(truth, bounds[:, 3]):
        raise AssertionError("invalid interval hierarchy or coverage")

    # Neither predictor reads the hidden entries.
    known = np.flatnonzero(~missing)
    linear = np.rint(np.interp(np.arange(N), known, signal[known])).astype(np.int64)
    zero = np.where(missing, 0, signal)
    predictions = {
        "midpoint": bounds[:, 3].mean(axis=1),
        "linear": reference(path, linear, rate),
        "zero": reference(path, zero, rate),
    }
    metrics = {
        "seed": seed, "rate": rate, "gap": gap, "outputs": len(truth),
        "affected": int(active.sum()), "limited_samples": int((signal != raw).sum()),
        "missed": miss_count(truth, bounds[:, 3]), "elapsed_ms": ms,
        "strict": int((widths[:, 3] < widths[:, 2]).sum()),
        "shrink_pct": 100 * (1 - widths[:, 3].sum() / widths[:, 2].sum()),
    }
    for i, method in enumerate(("amp", "past", "marginal", "joint")):
        metrics[method + "_width"] = widths[:, i].mean() / SCALE
    for method, predicted in predictions.items():
        errors = (predicted[active] - truth[active]) / SCALE
        metrics[method + "_rmse"] = np.sqrt(np.mean(errors ** 2))
    return metrics


def counterexample(path):
    # Same observed zeros for a flat track and one hidden impulse. A feasible
    # declaration can still exclude the true signal when the slew bound is wrong.
    raw = np.zeros(N, dtype=np.int64)
    raw[N // 2] = 30000
    bounds, _ = scan(path, raw, 16000, STEP, raw != 0)
    truth = reference(path, raw, 16000)
    count = miss_count(truth, bounds[:, 3])
    if not count:
        raise AssertionError("expected off-model misses")
    return count, len(truth)


def sensitivity(path, recordings):
    """Stress a fixed grid of assumptions on disjoint, unmodified recordings."""
    for name in TRACKS:
        for run, seed in enumerate(SEEDS):
            offset = 85000 + run * 5500
            raw = recordings[name][offset:offset + N]
            mask = mask_for(seed, 16)
            truth = reference(path, raw, 16000)
            for step in (1024, 4096, 16384, 65535):
                metrics = dict(track=name, seed=seed, offset=offset, slew=step)
                try:
                    result, _ = scan(path, raw, 16000, step, mask)
                except subprocess.CalledProcessError as error:
                    if error.returncode != 2 or b"observations violate slew" not in error.stderr:
                        raise
                    metrics.update(feasible=0, missed=None, width=None)
                else:
                    active = result[:, 0, 1] > result[:, 0, 0]
                    widths = result[active, 3, 1] - result[active, 3, 0]
                    metrics.update(feasible=1, missed=miss_count(truth, result[:, 3]),
                                   width=widths.mean() / SCALE)
                # Use hidden values only to diagnose the assumption after inference.
                metrics["in_model"] = int(np.abs(np.diff(raw)).max() <= step)
                yield metrics


def save_rows(target, rows):
    with target.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def main():
    folder = Path("results")
    folder.mkdir(exist_ok=True)
    recordings = {name: load(name) for name in TRACKS}
    t = np.arange(82000) / 22050
    recordings["sweep"] = np.rint(16000 * np.sin(2 * np.pi * (180 * t + 320 * t**2))).astype(np.int64)
    rows = []
    with TemporaryDirectory() as work:
        path = Path(work) / "samples.txt"
        for name, track in recordings.items():
            for run, seed in enumerate(SEEDS):
                offset = 12000 + 14500 * run
                raw = track[offset:offset + N]
                for rate in (8000, 16000):
                    for gap in (1, 4, 16):
                        metrics = evaluate(path, raw, seed, rate, gap)
                        rows.append(dict(track=name, offset=offset, **metrics))
            print(name, "complete")
        missed, total = counterexample(path)
        save_rows(folder / "sensitivity.csv", list(sensitivity(path, recordings)))
    save_rows(folder / "measurements.csv", rows)
    (folder / "violation.csv").write_text(f"missed,outputs\n{missed},{total}\n")
    print("Off-model impulse:", missed, "misses among", total, "outputs")


if __name__ == "__main__":
    main()
