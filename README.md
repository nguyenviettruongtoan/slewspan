# Slewspan

**How far can a missing burst move an output sample after resampling?** This C++20 library and CLI compute exact attainable endpoints for a quantized FIR converter. Given signed PCM16 observations, missing positions and a bound on the change per input sample, request two complete input tracks that attain the minimum and maximum at any selected output.

![Output bounds and two feasible input paths for the selected sample](docs/envelope.png)

The orange band treats tightened input ranges independently. The green band enforces the joint constraint. Both paths below agree at every observed point. They witness output 17 only.

## Run offline

Tested with GNU Make, GCC 11.4 and Python 3.10.12 on x86-64 Linux. The CLI only needs the C++ standard library. Python runs the integration tests. The sanitizer target needs GCC's ASan and UBSan runtimes.

```sh
make
make test
make sanitize
mkdir -p results
build/slewspan bounds 22050 16000 12 2048 examples/burst.txt > results/bounds.csv
build/slewspan witness 22050 16000 12 2048 examples/burst.txt 17 > results/paths.csv
sed -n '1p;22,30p' results/paths.csv
```

![Terminal capture of an audit of a generated two-burst signal](docs/demo.png)

The witness command writes the interval to stderr. The two path columns multiplied by the weight column and summed independently give the numerators below.

```text
output 17 in [-12908939446, 5060393681] / 1048576
```

### Contract

- Arguments are mode, input Hz, output Hz, radius, slew limit, input file and (for witness) a zero-based output index. Input consists of 1 to 10,000,000 whitespace-separated signed PCM16 integers or `?` for erased samples. The bundled example is a generated waveform with two gaps.
- Rates must be integers in 1…384000 with ratio in [1/8, 8]. Radius is 4…64. Slew is an integer from 0 to 65535 in PCM units per input step. Zero forces a constant signal. At 65535 every PCM16 pair is admissible. Invalid arguments or inconsistent observations give a diagnostic and exit code 2.
- There are ceil(N × output rate / input rate) outputs. All CSV endpoints are **signed integer numerators**. Divide by 1,048,576 for PCM units before clipping or rounding. Exactness refers to the quantized weights returned by this build. Sine, cosine and rounding in tap construction can vary across platforms.
- `amplitude` uses independent PCM boxes, `forward` adds past observations, `projected` adds future observations, and `exact` enforces adjacency throughout the support. A single joint input may be unable to attain extrema at multiple outputs. Interior rational values may also be unattainable.

## Architecture

```text
observations + slew ─► forward reachability ─► backward tightening ─┐
                                                                  ▼
rates + radius ─► rational phase ─► normalized Q20 taps ─► signed row DP
                                                             │      │
                                            four envelopes ◄─┘      └─► backtrack + extend
```

The phase uses a Hann-windowed sinc with cutoff 0.92 × min(1, output Hz / input Hz) relative to input Nyquist. Round the normalized taps and assign the DC residual to the floor-center tap before zero extension. The slew constraint applies within the input. Boundary rows may change DC gain. Equal rates still apply this low-pass filter.

Given the previous best score F(u) at each ending value u, the next profile at v is wv + max F(u) for |v − u| ≤ S. First differences of a concave profile are nonincreasing. Sliding the maximum extends the peak by 2S zero differences. Truncating to the next box and adding w to every slope preserves concavity. The solver stores runs of equal differences and one maximizer per prefix for optional backtracking. Run again with negated weights for the minimum.

For K taps this takes O(K²) worst-case time and O(K) scratch per output after O(N) preprocessing and storage. A full witness requires O(N) extension. The public [C++ interface](include/slewspan.hpp) also accepts custom contiguous rows of 1…129 signed 32-bit weights excluding INT_MIN for `Audit::evaluate`. Products accumulate in signed 64 bits. See the [derivation and validation in Word](docs/study.docx).

## Experiment

**Hypothesis.** A signed row can prefer adjacent erased samples at opposite extremes. Joint optimization should narrow bounds for bursts. For isolated erasures the tightened boxes already factorize.

![Reduction in interval width by output rate and burst length, with observed min and max](docs/reduction.png)

Three sources, five disjoint windows per source, two output rates (8 and 16 kHz), three gap lengths. Each 4096-sample window loses 128 samples. Before erasure, a limiter bounds increments by 1024. The target is the resulting processed signal. This changes an average of 3954 of 4096 sweep samples, so we treat the sweep as a synthetic stress case. A separate synthetic frequency grid selected radius 24. The short demo uses radius 12 and slew 2048.

| Burst | PCM only | Forward | Two-way projections | Joint | Mean narrowing vs two-way |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 3819.7 | 119.4 | 68.2 | 68.2 | 0.00% |
| 4 | 9426.0 | 736.3 | 322.7 | 257.2 | 19.57% |
| 16 | 30222.3 | 8024.4 | 4062.2 | 2473.6 | 38.63% |

Widths in PCM units average over outputs with positive amplitude-only width, then over 30 cases per row. Percentage reductions are averaged **after** division within cases. Whiskers show the observed range across 15 cases at each rate. The masks and windows are paired across methods. All 200,700 controlled reference outputs were inside the bounds, including unaffected outputs. The reference uses the same FIR on the full track. The solver also passed 6,000 small brute-force comparisons, 1,200 pairs of witness checks and a separate dense sliding-maximum DP comparison.

**When a point estimate matters.** With length-16 bursts, mean per-case RMSE on affected outputs was 800.86 for linear interpolation, 823.43 for the midpoint and 2645.05 for zero fill. The midpoint minimizes worst-case absolute error separately for each output. Linear interpolation won on mean RMSE here.

**When the model fails.** On 10 disjoint unmodified windows of the two recordings, a limit of 1024 rejected three windows due to observable contradictions. At 4096 all ten passed. A synthetic hidden impulse violating the declared limit produced 36 misses among 2,973 outputs despite consistent observations. A physical or processing guarantee on the hidden signal is necessary. The study uses short, dependent windows from two recordings. It measures offline uncertainty, with no perceptual quality or streaming latency claim.

**Cost.** The median CLI call across 90 controlled runs took 6.26 ms including startup, input and CSV capture on a virtual Intel Xeon. In a separate 49-tap constant-box stress test over the full PCM16 domain, median time per maximum was 0.876 µs for slope runs and 8963.13 µs for our dense deque reference. Five batches per setting, five phases per batch, repeated more often for fast methods. The dense implementation visits all values and allocates a deque per tap. Observed samples can greatly reduce the effective domain. The microbenchmark excludes preprocessing, row construction, witnesses and I/O.

[Filter grid](docs/pilot.csv) · [Controlled runs](docs/measurements.csv) · [Raw sensitivity](docs/sensitivity.csv) · [Impulse](docs/violation.csv) · [Solver scaling](docs/scaling.csv)

## Plot your own audit and reproduce the study

Run after the offline commands with Python 3.10 on Linux. The plot accepts `--input-rate`, `--output-rate`, `--radius` and `--slew`. The experiment downloads two SHA-256-checked Ogg files from raw.githubusercontent.com into the ignored results directory. The final command builds a new chart and Word study from the fresh results. The checked-in measurements remain in `docs/`.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m study.plot examples/burst.txt results/envelope.png 17
make build/pilot build/scaling
build/pilot > results/pilot.csv
build/scaling > results/scaling.csv
python -m study.experiment
python -m study.report results
```

## Related implementations

[GStreamer](https://github.com/GStreamer/gstreamer/blob/main/subprojects/gst-plugins-base/gst/audioresample/gstaudioresample.c) handles gap buffers and zero injection. [libsoxr](https://github.com/chirlu/soxr/blob/master/examples/2-stream.C) demonstrates streaming conversion. [PyDynamic](https://github.com/PTB-M4D/PyDynamic/blob/main/src/PyDynamic/uncertainty/propagate_filter.py) propagates FIR covariance. [Interval DFT](https://github.com/interval-fourier-transform/application-to-missing-data) studies missing-data uncertainty in Fourier coefficients. [LibLip](https://github.com/gbeliako/LibLip) addresses Lipschitz interpolation. Slewspan combines integer-path optimization, signed resampling rows and complete extremal inputs for a selected sample. Comparisons above use local implementations of the interval and point baselines. [Candidate evaluation](docs/selection.md)

## Credits

- Code and generated example under [MIT](LICENSE). The study uses [NumPy](https://numpy.org/), [SoundFile](https://python-soundfile.readthedocs.io/), [Matplotlib](https://matplotlib.org/) and [python-docx](https://python-docx.readthedocs.io/).
- [Jazz Trumpet Loops Pack in F 90 bpm](https://freesound.org/s/77711/) by Mihai Sorohan, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). [librosa source record](https://github.com/librosa/data/blob/main/audio/sorohanro_-_solo-trumpet-06.txt)
- [Glacier Bay humpback song](https://www.nps.gov/glba/learn/nature/soundclips.htm), Chris Gabriele, National Park Service, public domain. [librosa source record](https://github.com/librosa/data/blob/main/audio/glacier-bay-humpback.txt)
- The study decodes the mono 22.05 kHz [librosa fixtures](https://github.com/librosa/data/tree/main/audio), extracts windows, applies the stated limiter in the controlled arm and simulates erasures. This repository distributes summary statistics.
