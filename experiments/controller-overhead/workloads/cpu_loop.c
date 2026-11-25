/* Single-thread CPU class: UNITS dependent floating-point chains of one million steps each. */
#include "common.h"

int main(int argc, char **argv) {
    long units = parse_units(argc, argv);
    double value = 1.0;
    double start = monotonic_s();
    for (long unit = 0; unit < units; ++unit)
        for (int step = 0; step < 1000000; ++step)
            value = value * 1.0000001 + 1e-9;
    write_result(argv[2], "cpu", units, monotonic_s() - start, -1.0, value);
    return 0;
}
