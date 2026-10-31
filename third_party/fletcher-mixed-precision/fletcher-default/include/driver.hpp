#pragma once

#include <memory>

#if defined(USE_CUDA)
    #define BACKEND "CUDA"
#elif defined(USE_HIP)
    #define BACKEND "HIP"
#else
    #define BACKEND "UNKNOWN"
#endif

#define SIGMA  0.75      // value of sigma on formula 7 of Fletcher's paper
#define MAX_SIGMA 10.0   // above this value, SIGMA is considered infinite; as so, vsz=0

#define BSIZE_X 32
#define BSIZE_Y 8

class Driver {
public:
    virtual void initialize(
        const int sx_, const int sy_, const int sz_,
        const float dx_, const float dy_, const float dz_,
        const float dt_,
        const int nx_, const int ny_, const int nz_,
        const int bord_, const int absorb_,
        const int block_x_, const int block_y_
    ) = 0;
    virtual void insertSource(int index, float value) = 0;
    virtual void propagate() = 0;
    virtual void updateHost() = 0;
    virtual void finalize() = 0;
    virtual float* getData() = 0;
    virtual ~Driver() = default;
};

// Implemented by each backend.
std::unique_ptr<Driver> createDriver(int argc, char** argv);
