#include "slewspan.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>
#include <stdexcept>

namespace slew {
Filter::Filter(int input_rate, int output_rate, int radius)
    : input_rate_(input_rate), output_rate_(output_rate), radius_(radius) {
    if (input_rate < 1 || input_rate > 384000 || output_rate < 1 || output_rate > 384000 ||
        input_rate > 8 * output_rate || output_rate > 8 * input_rate ||
        radius < 4 || radius > 64) {
        throw std::invalid_argument("rates must be 1..384000, ratio 1/8..8, radius 4..64");
    }
}

int Filter::length(int samples) const {
    if (samples < 1 || samples > 10000000) {
        throw std::invalid_argument("expected 1..10000000 samples");
    }
    return static_cast<int>((Value(samples) * output_rate_ + input_rate_ - 1) / input_rate_);
}

Row Filter::row(int output, int samples) const {
    if (output < 0 || output >= length(samples)) {
        throw std::invalid_argument("output index outside track");
    }
    const Value ticks = Value(output) * input_rate_;
    const int center = static_cast<int>(ticks / output_rate_);
    const double phase = double(ticks % output_rate_) / output_rate_;
    const double cutoff = 0.92 * std::min(1.0, double(output_rate_) / input_rate_);
    const double pi = std::numbers::pi;
    std::vector<double> kernel;
    double sum = 0;
    for (int k = -radius_; k <= radius_; ++k) {
        double distance = k - phase;
        double z = pi * cutoff * distance;
        double window = 0.5 + 0.5 * std::cos(pi * distance / (radius_ + 1));
        double tap = window * (z == 0.0 ? 1.0 : std::sin(z) / z);
        kernel.push_back(tap);
        sum += tap;
    }
    // Quantize the full phase, repair the DC residual, then apply zero padding.
    Row result{std::max(0, center - radius_), {}};
    int residual = scale;
    for (int k = -radius_; k <= radius_; ++k) {
        int w = static_cast<int>(std::lround(scale * kernel[k + radius_] / sum));
        residual -= w;
        if (center + k >= 0 && center + k < samples) result.weights.push_back(w);
    }
    result.weights[center - result.first] += residual;
    return result;
}
} // namespace slew
