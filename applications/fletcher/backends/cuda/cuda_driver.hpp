#pragma once

#include "driver.hpp"
#include "field2.hpp"
#include "precision.hpp"
#include <cuda_runtime.h>
#include <cstdint>
#include <vector>

template<class Policy> class CudaDriverT : public Driver {
    using Precision=Policy;

    public:
        CudaDriverT(int argc, char** argv);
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

        // [ADAPTAÇÃO] Instrumentação do projeto (driver.hpp).
        void warmup(double ms, double& seconds, long long& launches) override;
        void beginRegion() override;
        double endRegion() override;
        double saveFinalState(const std::string& path,int component=0) override;
        void resetState() override;
        std::string finalChecksum() const override { return final_checksum_; }
        double readPoint(long long index) override;
        void saveFieldSample(const std::string& path, const FieldSampleSpec& spec) override;
        DriverTimes times() const override { return times_; }
        DriverInfo info() const override;
        stencil::NumericDiagnostics numericalDiagnostics() const override;
        void beginCapture() override;
        void endCapture() override;
        void launchCaptured() override;
        bool setLogicalFormats(const LogicalFormats& f) override;

    private:
        using Field   = typename Precision::Field;
        using Tile    = typename Precision::Tile;
        using Compute = typename Precision::Compute;
        using Model   = typename Precision::Model;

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
        Field2<Field>* dev_wu = nullptr;   // [C1] incremento de meio passo (up, uq), só nas políticas incrementais

        // p lane as float: device staging and the page-locked host copy that
        // the output writer reads.
        float* dev_out  = nullptr;
        float* host_out = nullptr;

        void launchPropagate(const Field2<Field>* wc, Field2<Field>* wp);
        DriverTimes times_;
        cudaEvent_t region_start_ = nullptr, region_stop_ = nullptr;
        std::uint32_t step_ = 0;  // sorteio do arredondamento estocástico (DEC-028)
        LogicalFormats logical_{};  // [A1, C2] só nas políticas com logical_runtime
        std::string lost_logical_coefficient_;  // coeficiente do domínio que o formato do modelo zerou
        bool stochasticStep() const {
            return Precision::stochastic ||
                   (Precision::logical_runtime && ((logical_.state && logical_.state_format.stochastic) ||
                                                   (logical_.increment && logical_.increment_format.stochastic)));
        }
        stencil::NumericDiagnostics* diagnostics_=nullptr;
        float2 *scales_wc_=nullptr,*scales_wp_=nullptr;
        std::vector<float2> hostScales() const;
        cudaGraph_t graph_=nullptr;cudaGraphExec_t graph_exec_=nullptr;
        std::string final_checksum_;
        cudaStream_t executionStream() const{return graph_enabled_?cudaStreamPerThread:nullptr;}
};

using CudaDriver=CudaDriverT<::Precision>;
