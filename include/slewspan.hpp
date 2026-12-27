#pragma once
#include <cstdint>
#include <optional>
#include <span>
#include <vector>

namespace slew {
using Value = std::int64_t;
using Samples = std::vector<std::optional<int>>;
constexpr int scale = 1 << 20;

struct Range {
    int lo = -32768;
    int hi = 32767;
};

struct Extremum {
    Value score;
    std::vector<int> path;
};

// Maximum of the signed dot product, over integer paths in the given boxes.
Extremum maximize(std::span<const Range> boxes, std::span<const int> weights,
                  int step, bool witness = false);

struct Row {
    int first;
    std::vector<int> weights;
};

class Filter {
public:
    Filter(int input_rate, int output_rate, int radius);
    int length(int samples) const;
    Row row(int output, int samples) const;

private:
    int input_rate_, output_rate_, radius_;
};

struct Envelope {
    Value low, high;
};

struct Bounds {
    Envelope amplitude, forward, projected, exact;
    std::vector<int> minimizer, maximizer;
};

class Audit {
public:
    Audit(const Samples& input, int step);
    Bounds evaluate(const Row& row, bool witness = false) const;
    int size() const { return static_cast<int>(tight_.size()); }

private:
    int step_;
    std::vector<Range> raw_, forward_, tight_;
    void extend(std::vector<int>& local, int first) const;
};
} // namespace slew
