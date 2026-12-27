"""Download verified mono recordings to the ignored results directory."""
import hashlib
from pathlib import Path
import urllib.request

import numpy as np
import soundfile as sf

TRACKS = {
    "trumpet": ("sorohanro_-_solo-trumpet-06", "8374466fd3951d24509da6e799b132a0db0bdeda69d99c69d989a6888d3d727d"),
    "glacier": ("glacier-bay-humpback", "64395c617b28b5e31a03032b99b4617bc96b926f3bc5c141862cd13fb79ccd8e"),
}


def load(name):
    stem, expected = TRACKS[name]
    target = Path("results") / (name + ".ogg")
    target.parent.mkdir(exist_ok=True)
    if target.exists():
        raw = target.read_bytes()
    else:
        url = f"https://raw.githubusercontent.com/librosa/data/main/audio/{stem}.ogg"
        with urllib.request.urlopen(url, timeout=40) as response:
            raw = response.read()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"Unexpected download digest for {name}")
    target.write_bytes(raw)
    samples, rate = sf.read(target, dtype="int16")
    if rate != 22050 or samples.ndim != 1 or len(samples) < 112000:
        raise ValueError("Expected a mono 22.05 kHz recording of at least 112000 samples")
    return samples.astype(np.int64)


if __name__ == "__main__":
    for name in TRACKS:
        samples = load(name)
        print(name, len(samples), "samples")
