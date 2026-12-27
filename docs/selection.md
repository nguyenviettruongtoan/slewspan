# Design decision

Subjective scores out of five, equal weights, 27 December 2026.

| Question | Gap | Practical use | Difficulty | Public validation | Sum |
|---|---:|---:|---:|---:|---:|
| Reset or pad a resampler on a missing block | 1 | 4 | 3 | 5 | 13 |
| Predict a single continuation by linear prediction | 1 | 4 | 4 | 5 | 14 |
| Compute attainable extrema of each signed FIR output with missing integer samples | 4 | 5 | 5 | 5 | 19 |

[GStreamer](https://github.com/GStreamer/gstreamer/blob/main/subprojects/gst-plugins-base/gst/audioresample/gstaudioresample.c)
has explicit gap accounting and zero injection. [SoX Resampler](https://github.com/chirlu/soxr/blob/master/examples/2-stream.C)
demonstrates streaming rate conversion. [Poikosoft](https://github.com/jukkapoiko/Poikosoft-SoX-Resampler)
documents LPC boundary extrapolation. [PyDynamic](https://github.com/PTB-M4D/PyDynamic/blob/main/src/PyDynamic/uncertainty/propagate_filter.py)
propagates FIR covariance. [Interval DFT](https://github.com/interval-fourier-transform/application-to-missing-data)
studies gap patterns via uncertainty in frequency components.
[LibLip](https://github.com/gbeliako/LibLip) targets interpolation and smoothing of Lipschitz functions.

We target an offline audit of a particular integer polyphase converter. The requested output
is a pair of feasible input tracks per selected output sample, plus exact projected extrema
under a specified adjacent-sample bound. The comparison is scoped to the cited implementations.
The method applies discrete concave dynamic programming to this use case.

Hypothesis: optimizing jointly should shrink signed-filter intervals relative to treating
tight per-coordinate projections as independent. Isolated losses should leave little room for
improvement. Compare widths and point errors separately on controlled bursts in public
[librosa fixtures](https://github.com/librosa/data/tree/main/audio) and generated signals.
