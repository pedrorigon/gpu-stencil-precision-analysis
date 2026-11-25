/* Shared timer and result writer: each workload measures a fixed amount of work with the monotonic clock. */
#ifndef OVERHEAD_COMMON_H
#define OVERHEAD_COMMON_H
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

static double monotonic_s(void) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (double)now.tv_sec + (double)now.tv_nsec * 1e-9;
}

static long parse_units(int argc, char **argv) {
    if (argc < 3) {
        fprintf(stderr, "usage: %s UNITS RESULT_JSON [ARGS]\n", argv[0]);
        exit(2);
    }
    char *end = NULL;
    long units = strtol(argv[1], &end, 10);
    if (!end || *end || units < 1) {
        fprintf(stderr, "UNITS must be a positive integer\n");
        exit(2);
    }
    return units;
}

static void write_result(const char *path, const char *workload, long units, double elapsed_s, double device_s,
                         double checksum) {
    FILE *stream = fopen(path, "w");
    if (!stream) {
        perror(path);
        exit(1);
    }
    fprintf(stream, "{\"workload\": \"%s\", \"units\": %ld, \"elapsed_s\": %.9f, \"device_s\": ", workload, units,
            elapsed_s);
    if (device_s < 0) fprintf(stream, "null"); else fprintf(stream, "%.9f", device_s);
    fprintf(stream, ", \"checksum\": %.17g}\n", checksum);
    if (fclose(stream)) {
        perror(path);
        exit(1);
    }
}
#endif
