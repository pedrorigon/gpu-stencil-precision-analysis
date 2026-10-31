// [ADAPTAÇÃO] Backends sem a instrumentação do projeto (HIP): as opções nomeadas são recusadas.
#include "instrumented.hpp"

#include <cstdio>
#include <cstdlib>

bool parseOption(int, char** argv, int& i, RunOptions&) {
    std::fprintf(stderr, "%s: o modo instrumentado exige o backend CUDA\n", argv[i]);
    return false;
}

void enterOutputDir(const RunOptions&) { std::exit(2); }

void runInstrumented(const RunOptions&, std::chrono::steady_clock::time_point, int, int, float, int, int, int, int, int,
                     int, float, float, float, float, float, int, int, SlicePtr, int, char**, int, int, int) {
    std::exit(2);
}
