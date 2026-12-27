#include "slewspan.hpp"
#include <algorithm>
#include <cassert>
#include <cmath>
#include <iostream>
#include <limits>
#include <numeric>
#include <random>
#include <stdexcept>

using namespace slew;

template<class F>
void rejects(F fn) {
    try {
        fn();
        assert(false);
    } catch (const std::invalid_argument&) {}
}

Value enumerate(const std::vector<Range>& boxes, const std::vector<int>& weights,
                int step, int i = 0, int prev = 0) {
    if (i == int(boxes.size())) return 0;
    Value best = std::numeric_limits<Value>::min();
    for (int v = boxes[i].lo; v <= boxes[i].hi; ++v) {
        if (i && std::abs(v - prev) > step) continue;
        Value tail = enumerate(boxes, weights, step, i + 1, v);
        if (tail != std::numeric_limits<Value>::min()) {
            best = std::max(best, tail + Value(v) * weights[i]);
        }
    }
    return best;
}

Value dot(const Row& row, const std::vector<int>& signal) {
    return std::inner_product(row.weights.begin(), row.weights.end(),
                              signal.begin() + row.first, Value(0), std::plus<>(),
                              [](int w, int x) { return Value(w) * x; });
}

void solver(std::mt19937& rng) {
    for (int trial = 0; trial < 6000; ++trial) {
        std::vector<Range> boxes;
        std::vector<int> weights;
        int n = 1 + rng() % 7;
        int step = rng() % 6;
        for (int i = 0; i < n; ++i) {
            int a = int(rng() % 7) - 3;
            int b = int(rng() % 7) - 3;
            boxes.push_back({std::min(a, b), std::max(a, b)});
            weights.push_back(int(rng() % 13) - 6);
        }
        auto expected = enumerate(boxes, weights, step);
        if (expected == std::numeric_limits<Value>::min()) {
            rejects([&] { maximize(boxes, weights, step); });
            continue;
        }
        auto answer = maximize(boxes, weights, step, true);
        assert(answer.score == expected && dot({0, weights}, answer.path) == expected);
        for (int i = 0; i < n; ++i) {
            assert(answer.path[i] >= boxes[i].lo && answer.path[i] <= boxes[i].hi);
            if (i) assert(std::abs(answer.path[i] - answer.path[i - 1]) <= step);
        }
    }
}

void witnesses(std::mt19937& rng) {
    for (int trial = 0; trial < 400; ++trial) {
        int step = rng() % 65536;
        int n = 1 + rng() % 160;
        Samples input;
        std::vector<int> signal;
        int x = int(rng() % 65536) - 32768;
        for (int i = 0; i < n; ++i) {
            x = std::clamp(x + int(rng() % (2 * step + 1)) - step, -32768, 32767);
            signal.push_back(x);
            input.push_back(rng() % 3 ? std::optional<int>{} : std::optional<int>{x});
        }
        Audit audit(input, step);
        Filter filter(48000, 6000 + rng() % 378001, 4 + rng() % 61);
        for (int m : {0, filter.length(n) / 2, filter.length(n) - 1}) {
            Row row = filter.row(m, n);
            auto result = audit.evaluate(row, true);
            auto fast = audit.evaluate(row);
            assert(result.exact.low == fast.exact.low && result.exact.high == fast.exact.high);
            assert(result.exact.low <= dot(row, signal) && result.exact.high >= dot(row, signal));
            assert(dot(row, result.minimizer) == result.exact.low);
            assert(dot(row, result.maximizer) == result.exact.high);
            for (const auto* path : {&result.minimizer, &result.maximizer}) {
                assert(int(path->size()) == n);
                for (int i = 0; i < n; ++i) {
                    int v = (*path)[i];
                    assert(v >= -32768 && v <= 32767);
                    if (input[i]) assert(v == *input[i]);
                    if (i) assert(std::abs(v - (*path)[i - 1]) <= step);
                }
            }
            auto contains = [](Envelope a, Envelope b) {
                return a.low <= b.low && b.high <= a.high;
            };
            assert(contains(result.amplitude, result.forward));
            assert(contains(result.forward, result.projected));
            assert(contains(result.projected, result.exact));
        }
    }
}

int main() {
    std::mt19937 rng(48823);
    solver(rng);
    witnesses(rng);
    rejects([] { Audit({0, std::nullopt, 3}, 1); });
    rejects([] { Audit({}, 1); });
    rejects([] { Audit({32768}, 1); });
    rejects([] { Audit({0}, -1); });
    rejects([] { Filter(0, 1, 4); });
    rejects([] { Filter(100, 1, 8); });
    rejects([] { Filter(1, 1, 65); });
    rejects([] { Filter(1, 1, 4).row(1, 1); });
    rejects([] { Audit({1}, 1).evaluate({0, {1, 2}}); });
    rejects([] { Audit({1}, 1).evaluate({0, {std::numeric_limits<int>::min()}}); });
    assert(Filter(44100, 48000, 8).length(441) == 480);
    for (int rate : {6000, 16000, 44100, 48000, 384000}) {
        Filter f(48000, rate, 16);
        for (int m = 0; m < f.length(512); ++m) {
            Row r = f.row(m, 512);
            if (r.weights.size() == 33) {
                assert(std::accumulate(r.weights.begin(), r.weights.end(), 0) == scale);
            }
        }
    }
    auto b = Audit(Samples(2), 0).evaluate({0, {1, -1}});
    assert(b.exact.low == 0 && b.exact.high == 0 && b.projected.high == 65535);
    // Both observations are outside the row. Their constraints must still
    // reach the erased coordinates, including when constructing a witness.
    auto anchored = Audit({0, {}, {}, 0}, 1).evaluate({1, {1, -1}}, true);
    assert(anchored.projected.high == 2 && anchored.projected.low == -2);
    assert(anchored.exact.high == 1 && anchored.exact.low == -1);
    assert(anchored.maximizer.front() == 0 && anchored.maximizer.back() == 0);
    auto wide = Audit(Samples(129), 65535).evaluate(
        {0, std::vector<int>(129, std::numeric_limits<int>::max())});
    assert(wide.exact.high == Value(129) * 32767 * std::numeric_limits<int>::max());
    assert(wide.exact.low == Value(129) * -32768 * std::numeric_limits<int>::max());
    std::cout << "Passed 6000 exhaustive comparisons, 1200 witness pairs and edge checks\n";
}
