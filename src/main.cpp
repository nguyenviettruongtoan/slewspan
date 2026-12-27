#include "slewspan.hpp"
#include <charconv>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>

namespace {
int number(std::string_view text) {
    int value = 0;
    auto [end, error] = std::from_chars(text.data(), text.data() + text.size(), value);
    if (error != std::errc{} || end != text.data() + text.size()) {
        throw std::invalid_argument("expected a decimal integer");
    }
    return value;
}

slew::Samples read_samples(const char* file) {
    std::ifstream input(file);
    if (!input) throw std::runtime_error("cannot open input track");
    slew::Samples samples;
    std::string token;
    while (input >> token) {
        if (samples.size() == 10000000) throw std::invalid_argument("track too long");
        if (token == "?") samples.push_back(std::nullopt);
        else samples.push_back(number(token));
    }
    if (input.bad()) throw std::runtime_error("input read error");
    return samples;
}

void print_range(slew::Envelope e) {
    std::cout << ',' << e.low << ',' << e.high;
}

void inspect(const slew::Audit& audit, const slew::Filter& filter, int output) {
    const auto row = filter.row(output, audit.size());
    auto result = audit.evaluate(row, true);
    std::cout << "input,weight,minimum_path,maximum_path\n";
    for (int i = 0; i < audit.size(); ++i) {
        int offset = i - row.first;
        int w = offset >= 0 && offset < int(row.weights.size()) ? row.weights[offset] : 0;
        std::cout << i << ',' << w << ',' << result.minimizer[i] << ','
                  << result.maximizer[i] << '\n';
    }
    std::cerr << "output " << output << " in [" << result.exact.low << ", "
              << result.exact.high << "] / " << slew::scale << '\n';
}

void scan(const slew::Audit& audit, const slew::Filter& filter) {
    std::cout << "output,amplitude_lo,amplitude_hi,forward_lo,forward_hi,"
                 "projected_lo,projected_hi,exact_lo,exact_hi\n";
    for (int m = 0; m < filter.length(audit.size()); ++m) {
        auto result = audit.evaluate(filter.row(m, audit.size()));
        std::cout << m;
        print_range(result.amplitude);
        print_range(result.forward);
        print_range(result.projected);
        print_range(result.exact);
        std::cout << '\n';
    }
}
} // namespace

int main(int argc, char** argv) {
    std::ios::sync_with_stdio(false);
    try {
        if (argc < 2) throw std::invalid_argument("expected bounds or witness");
        std::string mode = argv[1];
        if (!((mode == "bounds" && argc == 7) || (mode == "witness" && argc == 8))) {
            throw std::invalid_argument("usage: slewspan bounds IN_HZ OUT_HZ RADIUS SLEW FILE\n"
                                        "       slewspan witness IN_HZ OUT_HZ RADIUS SLEW FILE INDEX");
        }
        slew::Filter filter(number(argv[2]), number(argv[3]), number(argv[4]));
        slew::Audit audit(read_samples(argv[6]), number(argv[5]));
        if (mode == "witness") inspect(audit, filter, number(argv[7]));
        else scan(audit, filter);
        std::cout.flush();
        if (!std::cout) throw std::runtime_error("output write error");
    } catch (const std::exception& error) {
        std::cerr << "slewspan: " << error.what() << '\n';
        return 2;
    }
}
