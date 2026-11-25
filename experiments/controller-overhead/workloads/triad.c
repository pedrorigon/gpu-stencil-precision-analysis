/* Memory bandwidth class: a STREAM-style triad over arrays larger than the caches, on the threads OpenMP is given. */
#include "common.h"
#include <omp.h>

#define ELEMENTS (16L * 1024 * 1024)

int main(int argc, char **argv) {
    long units = parse_units(argc, argv);
    double *a = malloc(ELEMENTS * sizeof *a), *b = malloc(ELEMENTS * sizeof *b), *c = malloc(ELEMENTS * sizeof *c);
    if (!a || !b || !c) {
        fprintf(stderr, "triad: out of memory\n");
        return 1;
    }
#pragma omp parallel for schedule(static)
    for (long i = 0; i < ELEMENTS; ++i) {
        a[i] = 0.0;
        b[i] = 1.0;
        c[i] = 2.0;
    }
    double start = monotonic_s();
    for (long unit = 0; unit < units; ++unit) {
#pragma omp parallel for schedule(static)
        for (long i = 0; i < ELEMENTS; ++i)
            a[i] = b[i] + 3.0 * c[i];
    }
    double elapsed = monotonic_s() - start;
    write_result(argv[2], "triad", units, elapsed, -1.0, a[ELEMENTS / 2] + (double)omp_get_max_threads());
    free(a);
    free(b);
    free(c);
    return 0;
}
