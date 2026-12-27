"""Plot a converter audit and one pair of feasible extremizers."""
import argparse
from io import BytesIO
from pathlib import Path
import subprocess

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

TEAL = "#007567"
INK = "#15354C"
AMBER = "#AD521F"


def audit_plot(track, dest, index, input_rate=22050, output_rate=16000, radius=12, slew=2048):
    if dest.resolve() == track.resolve():
        raise ValueError("Choose a separate output image")
    args = [str(input_rate), str(output_rate), str(radius), str(slew), str(track)]

    def fetch(mode, *extra):
        result = subprocess.run(["build/slewspan", mode, *args, *extra], capture_output=True)
        if result.returncode:
            raise ValueError(result.stderr.decode().strip())
        return np.loadtxt(BytesIO(result.stdout), skiprows=1, delimiter=",", ndmin=2)

    rows = fetch("bounds")
    data = fetch("witness", str(index))
    samples = np.array([np.nan if s == "?" else int(s) for s in track.read_text().split()])
    fig, axes = plt.subplots(2, 1, figsize=(11, 6.4), layout="constrained")
    top, bottom = axes
    time = rows[:, 0]
    for start, color, label in [(5, "#F4CBAB", "Independent projections"), (7, "#57C5B1", "Joint extrema")]:
        top.fill_between(time, rows[:, start] / 2**20, rows[:, start + 1] / 2**20,
                         color=color, label=label)
    top.plot(time, rows[:, 7:9].mean(axis=1) / 2**20, lw=1.3, color=INK, label="Midpoint")
    top.axvline(index, color=INK, ls="--", lw=1)
    top.set_title(f"Output envelope    /    {input_rate:,} → {output_rate:,} Hz", loc="left",
                  fontsize=14, weight="bold", color=INK)
    top.set_xlabel("Output index")
    top.set_ylabel("PCM units")
    bottom.plot(data[:, 0], data[:, 2], color=AMBER, lw=1.6, label="Minimum path")
    bottom.plot(data[:, 0], data[:, 3], color=TEAL, lw=1.6, label="Maximum path")
    bottom.scatter(data[:, 0], samples, color=INK, s=13, zorder=3, label="Observed")
    bottom.set_title(f"Feasible inputs at output {index}    /    slew ≤ {slew:,}", loc="left",
                     fontsize=14, weight="bold", color=INK)
    bottom.set_xlabel("Input index")
    bottom.set_ylabel("PCM16")
    for axis in axes:
        axis.grid(axis="y", alpha=.22)
        axis.spines[["top", "left", "right"]].set_visible(False)
        axis.legend(loc="upper right", ncol=3, framealpha=.93, fontsize=9)
        axis.margins(y=.24)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(dest, dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("track", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("index", type=int)
    parser.add_argument("--input-rate", type=int, default=22050)
    parser.add_argument("--output-rate", type=int, default=16000)
    parser.add_argument("--radius", type=int, default=12)
    parser.add_argument("--slew", type=int, default=2048)
    args = parser.parse_args()
    try:
        audit_plot(**vars(args))
    except (ValueError, OSError) as error:
        parser.error(str(error))
