#include "slewspan.hpp"
#include <algorithm>
#include <cstdlib>
#include <stdexcept>

namespace slew {
namespace {
struct Run {
    int length;
    Value slope;
};

// A finite concave function on integers. Each run stores a first difference
// repeated 'length' times. The leftmost value anchors the entire function.
class Profile {
    int lo_, hi_;
    Value base_;
    std::vector<Run> slopes_;

public:
    Profile(Range initial, Value weight)
        : lo_(initial.lo), hi_(initial.hi), base_(weight * lo_) {
        if (hi_ > lo_) slopes_.push_back({hi_ - lo_, weight});
    }

    void advance(int step, Range box, Value weight) {
        // Max over a sliding window: keep rising and falling arms, insert
        // 2*step flat differences at the peak, then restrict the domain.
        if (step) {
            auto peak = std::find_if(slopes_.begin(), slopes_.end(),
                                     [](Run r) { return r.slope <= 0; });
            if (peak != slopes_.end() && peak->slope == 0) {
                peak->length += 2 * step;
            } else {
                slopes_.insert(peak, {2 * step, 0});
            }
            lo_ -= step;
            hi_ += step;
        }
        if (box.hi < lo_ || box.lo > hi_) {
            throw std::invalid_argument("no feasible sample path");
        }
        std::size_t discarded = 0;
        while (lo_ < box.lo) {
            Run& run = slopes_[discarded];
            int n = std::min(box.lo - lo_, run.length);
            base_ += n * run.slope;
            lo_ += n;
            run.length -= n;
            if (!run.length) ++discarded;
        }
        slopes_.erase(slopes_.begin(), slopes_.begin() + discarded);
        while (hi_ > box.hi) {
            Run& run = slopes_.back();
            int n = std::min(hi_ - box.hi, run.length);
            hi_ -= n;
            run.length -= n;
            if (!run.length) slopes_.pop_back();
        }
        base_ += weight * lo_;
        for (Run& r : slopes_) r.slope += weight;
    }

    std::pair<int, Value> best() const {
        int x = lo_;
        Value score = base_;
        for (Run r : slopes_) {
            if (r.slope <= 0) break;
            x += r.length;
            score += r.length * r.slope;
        }
        return {x, score};
    }
};
} // namespace

Extremum maximize(std::span<const Range> boxes, std::span<const int> weights,
                  int step, bool witness) {
    if (boxes.empty() || boxes.size() != weights.size() || boxes.size() > 129 ||
        step < 0 || step > 65535) {
        throw std::invalid_argument("invalid solver dimensions or slew");
    }
    for (auto b : boxes) {
        if (b.lo > b.hi || b.lo < -32768 || b.hi > 32767) {
            throw std::invalid_argument("invalid PCM domain");
        }
    }
    Profile profile(boxes.front(), weights.front());
    std::vector<int> path;
    if (witness) path.push_back(profile.best().first);
    for (std::size_t i = 1; i < boxes.size(); ++i) {
        profile.advance(step, boxes[i], weights[i]);
        if (witness) path.push_back(profile.best().first);
    }
    for (int i = static_cast<int>(path.size()) - 2; i >= 0; --i) {
        path[i] = std::clamp(path[i], path[i + 1] - step, path[i + 1] + step);
    }
    return {profile.best().second, std::move(path)};
}
} // namespace slew
