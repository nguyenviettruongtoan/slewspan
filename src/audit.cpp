#include "slewspan.hpp"
#include <algorithm>
#include <limits>
#include <stdexcept>

namespace slew {
namespace {
Range restrict_to(Range box, Range previous, int step) {
    box.lo = std::max(box.lo, previous.lo - step);
    box.hi = std::min(box.hi, previous.hi + step);
    if (box.lo > box.hi) throw std::invalid_argument("observations violate slew constraint");
    return box;
}

Envelope independent(const std::vector<Range>& boxes, const Row& row) {
    Envelope result{};
    for (std::size_t j = 0; j < row.weights.size(); ++j) {
        Range box = boxes[row.first + j];
        Value a = Value(box.lo) * row.weights[j];
        Value b = Value(box.hi) * row.weights[j];
        result.low += std::min(a, b);
        result.high += std::max(a, b);
    }
    return result;
}
} // namespace

Audit::Audit(const Samples& input, int step) : step_(step) {
    if (input.empty() || input.size() > 10000000 || step < 0 || step > 65535) {
        throw std::invalid_argument("expected 1..10000000 samples and slew 0..65535");
    }
    raw_.reserve(input.size());
    for (auto value : input) {
        if (value && (*value < -32768 || *value > 32767)) {
            throw std::invalid_argument("sample outside signed PCM16");
        }
        raw_.push_back(value ? Range{*value, *value} : Range{});
    }
    forward_ = raw_;
    for (int i = 1; i < static_cast<int>(input.size()); ++i) {
        forward_[i] = restrict_to(forward_[i], forward_[i - 1], step);
    }
    tight_ = forward_;
    for (int i = size() - 2; i >= 0; --i) {
        tight_[i] = restrict_to(tight_[i], tight_[i + 1], step);
    }
}

void Audit::extend(std::vector<int>& local, int first) const {
    std::vector<int> track(size());
    std::copy(local.begin(), local.end(), track.begin() + first);
    for (int i = first - 1; i >= 0; --i) {
        track[i] = std::clamp(track[i + 1], tight_[i].lo, tight_[i].hi);
    }
    for (int i = first + static_cast<int>(local.size()); i < size(); ++i) {
        track[i] = std::clamp(track[i - 1], tight_[i].lo, tight_[i].hi);
    }
    local = std::move(track);
}

Bounds Audit::evaluate(const Row& row, bool witness) const {
    if (row.first < 0 || row.first >= size() || row.weights.empty() ||
        row.weights.size() > 129 || row.weights.size() > std::size_t(size() - row.first)) {
        throw std::invalid_argument("filter support outside input");
    }
    std::vector<int> negative;
    negative.reserve(row.weights.size());
    for (int w : row.weights) {
        if (w == std::numeric_limits<int>::min()) {
            throw std::invalid_argument("weight cannot be negated");
        }
        negative.push_back(-w);
    }
    Bounds result{};
    result.amplitude = independent(raw_, row);
    result.forward = independent(forward_, row);
    result.projected = independent(tight_, row);
    if (!witness && result.projected.low == result.projected.high) {
        result.exact = result.projected;
        return result;
    }
    auto boxes = std::span(tight_).subspan(row.first, row.weights.size());
    auto low = maximize(boxes, negative, step_, witness);
    auto high = maximize(boxes, row.weights, step_, witness);
    result.exact = {-low.score, high.score};
    if (witness) {
        extend(low.path, row.first);
        extend(high.path, row.first);
        result.minimizer = std::move(low.path);
        result.maximizer = std::move(high.path);
    }
    return result;
}
} // namespace slew
