// Select support by frequency response before any recordings are masked.
#include "slewspan.hpp"
#include <cmath>
#include <complex>
#include <iostream>
#include <numbers>

int main() {
    std::cout << "out_hz,radius,pass_error,stop_gain\n";
    for (int rate : {8000, 16000}) {
        for (int radius : {8, 16, 24, 32}) {
            slew::Filter filter(22050, rate, radius);
            double pass = 0, stop = 0;
            double ratio = double(rate) / 22050;
            for (int m = 80; m < 112; ++m) {
                auto row = filter.row(m, 1024);
                for (int j = 0; j <= 256; ++j) {
                    double f = j / 256.0;
                    std::complex<double> sum{};
                    for (int i = 0; i < int(row.weights.size()); ++i) {
                        double angle = std::numbers::pi * f * i;
                        sum += double(row.weights[i]) * std::polar(1.0, angle);
                    }
                    double gain = std::abs(sum) / slew::scale;
                    if (f <= 0.7 * ratio) pass = std::max(pass, std::abs(1 - gain));
                    if (f >= 1.2 * ratio) stop = std::max(stop, gain);
                }
            }
            std::cout << rate << ',' << radius << ',' << pass << ',' << stop << '\n';
        }
    }
}
