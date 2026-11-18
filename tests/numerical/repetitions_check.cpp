#include <iostream>

#include "repetitions.hpp"

int main() {
    stencil::Repetitions repetitions;
    repetitions.min_region_s = 2.0;
    repetitions.max_repetitions = 3;
    repetitions.add_kernel_time(0.5);
    repetitions.add_kernel_time(0.5);
    if (repetitions.total() != 1.0 || !repetitions.want_more(1) || repetitions.want_more(0)) {
        std::cerr << "A short region should request another simulation when steps remain\n";
        return 1;
    }
    repetitions.add_kernel_time(1.0);
    repetitions.max_repetitions = 4;
    if (repetitions.total() != 2.0 || repetitions.want_more(1)) {
        std::cerr << "The requested kernel region should stop repetition\n";
        return 1;
    }
    repetitions.min_region_s = 3.0;
    repetitions.max_repetitions = 3;
    if (repetitions.want_more(1)) {
        std::cerr << "The repetition cap should stop a short region\n";
        return 1;
    }
}
