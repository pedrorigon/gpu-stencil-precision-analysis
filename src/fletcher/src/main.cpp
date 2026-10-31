#include <cstdlib>
#include <stdio.h>
#include <stdlib.h>
#include "model.hpp"
#include <string.h>
#include <math.h>
#include "utils.hpp"
#include "instrumented.hpp"
#include <chrono>
#include <vector>

#define BORD 4
#define FLETCHER_ARGS 11
#define indirecao(ix,iy,iz) (((iz)*sy+(iy))*sx+(ix))

int main(int argc, char** argv){
    const auto t_proc0 = std::chrono::steady_clock::now();  // [ADAPTAÇÃO] origem das amostras NVML

    int nx;                // grid points in x
    int ny;                // grid points in y
    int nz;                // grid points in z
    int bord=BORD;            // border size to apply the stencil at grid extremes
    int absorb;            // absortion zone size
    int sx;                // grid dimension in x (grid points + 2*border + 2*absortion)
    int sy;                // grid dimension in y (grid points + 2*border + 2*absortion)
    int sz;                // grid dimension in z (grid points + 2*border + 2*absortion)
    int st;                // number of time steps
    float dx;              // grid step in x
    float dy;              // grid step in y
    float dz;              // grid step in z
    float dt;              // time advance at each time step
    float tmax;            // desired simulation final time
    int ixSource;          // source x index
    int iySource;          // source y index
    int izSource;          // source z index
    int iSource;           // source index (ix,iy,iz) maped into 1D array
    int it = 0;            // for indices
    char fNameSec[128];    // prefix of sections files
    int block_x = 0;           // number of blocks in x
    int block_y = 0;           // number of blocks in y
    int write_data = 0;

    const float dtOutput=0.01;


    // [ADAPTAÇÃO] Argumentos posicionais do original primeiro; opções nomeadas (--chave valor) em qualquer
    // posição depois deles ativam a instrumentação do projeto (instrumented.hpp). Sem elas, nada muda.
    RunOptions opt;
    std::vector<char*> args{argv[0]};
    for (int i = 1; i < argc; ++i) {
        if (strncmp(argv[i], "--", 2) == 0) {
            if (!parseOption(argc, argv, i, opt)) exit(-1);
        } else {
            args.push_back(argv[i]);
        }
    }
    const int npos = static_cast<int>(args.size());  // equivale ao argc do original

    if (npos < FLETCHER_ARGS) {
        printf("program requires %d input arguments; execution halted\n",FLETCHER_ARGS-1);
        exit(-1);
    }

    strcpy(fNameSec,args[1]);
    nx=atoi(args[2]);
    ny=atoi(args[3]);
    nz=atoi(args[4]);
    absorb=atoi(args[5]);
    dx=atof(args[6]);
    dy=atof(args[7]);
    dz=atof(args[8]);
    dt=atof(args[9]);
    tmax=atof(args[10]);

    if(npos > 11)
        block_x=atoi(args[11]);
    if(npos > 12)
        block_y=atoi(args[12]);
    // argv[13] is BLOCK_Z in the argument layout shared with fletcher-baseline;
    // the kernel runs on a 2D grid, so it is accepted and not read.
    if (npos > 14) {
        write_data = atoi(args[14]);
    }
    if (npos > 15) {
        printf("KERNEL_TYPE is not accepted: fletcher-default runs a single kernel\n");
        exit(-1);
    }

    if(block_x == 0)
        block_x = BSIZE_X;
    if(block_y == 0)
        block_y = BSIZE_Y;

    // grid dimensions from problem size
    sx=nx+2*bord+2*absorb;
    sy=ny+2*bord+2*absorb;
    sz=nz+2*bord+2*absorb;
    // number of time iterations
    st=ceil(tmax/dt);
    // source position
    ixSource=sx/2;
    iySource=sy/2;
    izSource=sz/2;
    iSource=indirecao(ixSource,iySource,izSource);

    int ixStart=0;
    int ixEnd=sx-1;
    int iyStart=0;
    int iyEnd=sy-1;
    int izStart=0;
    int izEnd=sz-1;

    if (opt.instrumented()) {
        // [ADAPTAÇÃO] Saídas no diretório indicado; instantâneos .rsf só com WRITE_DATA=1.
        enterOutputDir(opt);
        SlicePtr out = write_data ? OpenSliceFile(ixStart, ixEnd, iyStart, iyEnd, izStart, izEnd,
                                                  dx, dy, dz, dt, fNameSec) : nullptr;
        runInstrumented(opt, t_proc0, st, iSource, dtOutput, nx, ny, nz, sx, sy, sz, dx, dy, dz, dt, tmax,
                        bord, absorb, out, argc, argv, block_x, block_y, write_data);
        if (out) CloseSliceFile(out);
        return 0;
    }

    SlicePtr sPtr;
    sPtr=OpenSliceFile(ixStart, ixEnd,
		     iyStart, iyEnd,
		     izStart, izEnd,
		     dx, dy, dz, dt,
		     fNameSec);

    Model(st, iSource, dtOutput, nx, ny, nz, sx, sy, sz, dx, dy, dz, dt, it, bord, absorb, sPtr, argc, argv, block_x, block_y, write_data);

    CloseSliceFile(sPtr);
    return 0;
}
