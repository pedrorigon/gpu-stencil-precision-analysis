#pragma once

#include "driver.hpp"
#include "field2.hpp"
#include "precision.hpp"
#include <hip/hip_runtime.h>

class HipDriver : public Driver {

    public:
        HipDriver(int argc, char** argv);
        void initialize(
            const int sx_, const int sy_, const int sz_,
            const float dx_, const float dy_, const float dz_,
            const float dt_,
            const int nx_, const int ny_, const int nz_,
            const int bord_, const int absorb_,
            const int block_x_, const int block_y_) override;
        void insertSource(int index, float value) override;
        void propagate() override;
        void updateHost() override;
        void finalize() override;
        float* getData() override;

    private:
        using Field   = Precision::Field;
        using Tile    = Precision::Tile;
        using Compute = Precision::Compute;
        using Model   = Precision::Model;

        int sx, sy, sz;
        float dx, dy, dz, dt;
        int nx, ny, nz;
        int bord, absorb;
        int block_x, block_y;

        Model* dev_ch1dxx = nullptr;
        Model* dev_ch1dyy = nullptr;
        Model* dev_ch1dzz = nullptr;
        Model* dev_ch1dxy = nullptr;
        Model* dev_ch1dyz = nullptr;
        Model* dev_ch1dxz = nullptr;
        Model* dev_v2px = nullptr;
        Model* dev_v2pz = nullptr;
        Model* dev_v2sz = nullptr;
        Model* dev_v2pn = nullptr;

        Field2<Field>* dev_wc = nullptr;   // (pc, qc)
        Field2<Field>* dev_wp = nullptr;   // (pp, qp)

        // p lane as float: device staging and the page-locked host copy that
        // the output writer reads.
        float* dev_out  = nullptr;
        float* host_out = nullptr;
};
