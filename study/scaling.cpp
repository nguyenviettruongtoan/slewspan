// Independent exact reference for a constant box at every tap.
#include "slewspan.hpp"
#include <algorithm>
#include <chrono>
#include <deque>
#include <iostream>
#include <stdexcept>

using namespace slew;

Value dense(const Row& row, Range box, int step) {
    int width = box.hi - box.lo + 1;
    std::vector<Value> previous(width), current(width);
    for (int weight : row.weights) {
        std::deque<int> candidates;
        int right = 0;
        for (int j = 0; j < width; ++j) {
            while (right < width && right <= j + step) {
                while (!candidates.empty() && previous[candidates.back()] <= previous[right]) {
                    candidates.pop_back();
                }
                candidates.push_back(right++);
            }
            while (candidates.front() < j - step) candidates.pop_front();
            current[j] = previous[candidates.front()] + Value(weight) * (box.lo + j);
        }
        previous.swap(current);
    }
    return *std::max_element(previous.begin(), previous.end());
}

template<class Evaluate>
double time_us(Evaluate solve, const std::vector<Row>& rows, int repeats,
               const std::vector<Value>& reference) {
    using Clock = std::chrono::steady_clock;
    auto start = Clock::now();
    for (int i = 0; i < repeats; ++i) {
        for (std::size_t j = 0; j < rows.size(); ++j) {
            if (solve(rows[j]) != reference[j]) throw std::logic_error("score mismatch");
        }
    }
    auto elapsed = std::chrono::duration<double, std::micro>(Clock::now() - start);
    return elapsed.count() / (repeats * rows.size());
}

int main() {
    std::cout << "width,taps,step,run,profile_us,dense_us\n";
    for (int radius : {8, 24, 64}) {
        Filter filter(22050, 16000, radius);
        std::vector<Row> rows;
        for (int m = 100; m < 105; ++m) rows.push_back(filter.row(m, 1024));
        for (int width : {4, 256, 65536}) {
            Range box{-width / 2, width / 2 - 1};
            int step = std::max(1, width / 64);
            std::vector<Range> boxes(2 * radius + 1, box);
            auto profile = [&](const Row& row) { return maximize(boxes, row.weights, step).score; };
            auto array = [&](const Row& row) { return dense(row, box, step); };
            std::vector<Value> reference;
            for (const auto& row : rows) reference.push_back(array(row));
            for (int run = 0; run < 5; ++run) {
                double a = 0, b = 0;
                for (int k = 0; k < 2; ++k) {
                    if ((run + k) % 2 == 0) a = time_us(profile, rows, 500, reference);
                    else b = time_us(array, rows, std::max(1, 2000 / width), reference);
                }
                std::cout << width << ',' << boxes.size() << ',' << step << ',' << run
                          << ',' << a << ',' << b << '\n';
            }
        }
    }
}
