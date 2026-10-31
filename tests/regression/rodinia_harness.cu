// Harness de regressão do HotSpot3D original (Rodinia 3.1 @ 366b283).
// Inclui 3D.cu (que inclui opt1.cu) SEM MODIFICAÇÃO; apenas renomeia main() para chamar as funções
// originais readinput, hotspot_opt1 (GPU), computeTempCPU e accuracy, e grava em binário (float32,
// índice x + y*nx + z*nx*ny) os arrays que o original produziria — o original só imprime texto "%g".
//
// Uso: rodinia_hotspot3d_harness <rows/cols> <layers> <iterations> <powerFile> <tempFile> <gpu.bin> <cpu.bin>
#define main rodinia_original_main
#include "3D.cu"
#undef main

static int dump(const char* path, const float* v, int n) {
    FILE* f = fopen(path, "wb");
    if (!f) return 1;
    int ok = fwrite(v, sizeof(float), n, f) == (size_t)n;
    return (fclose(f) == 0 && ok) ? 0 : 1;
}

int main(int argc, char** argv) {
    if (argc != 8) {
        fprintf(stderr, "uso: %s <rows/cols> <layers> <iterations> <powerFile> <tempFile> <gpu.bin> <cpu.bin>\n", argv[0]);
        return 2;
    }
    // Linhas abaixo copiadas literalmente de main() em 3D.cu (156-196); só a saída difere.
    char *pfile, *tfile;
    int iterations = atoi(argv[3]);

    pfile = argv[4];
    tfile = argv[5];
    int numCols = atoi(argv[1]);
    int numRows = atoi(argv[1]);
    int layers = atoi(argv[2]);

    float dx = chip_height/numRows;
    float dy = chip_width/numCols;
    float dz = t_chip/layers;

    float Cap = FACTOR_CHIP * SPEC_HEAT_SI * t_chip * dx * dy;
    float Rx = dy / (2.0 * K_SI * t_chip * dx);
    float Ry = dx / (2.0 * K_SI * t_chip * dy);
    float Rz = dz / (K_SI * dx * dy);

    float max_slope = MAX_PD / (FACTOR_CHIP * t_chip * SPEC_HEAT_SI);
    float dt = PRECISION / max_slope;

    float *powerIn, *tempOut, *tempIn, *tempCopy;
    int size = numCols * numRows * layers;

    powerIn = (float*)calloc(size, sizeof(float));
    tempCopy = (float*)malloc(size * sizeof(float));
    tempIn = (float*)calloc(size,sizeof(float));
    tempOut = (float*)calloc(size, sizeof(float));
    float* answer = (float*)calloc(size, sizeof(float));

    readinput(powerIn,numRows, numCols, layers,pfile);
    readinput(tempIn, numRows, numCols, layers, tfile);

    memcpy(tempCopy,tempIn, size * sizeof(float));

    hotspot_opt1(powerIn, tempIn, tempOut, numCols, numRows, layers, Cap, Rx, Ry, Rz, dt,iterations);

    computeTempCPU(powerIn, tempCopy, answer, numCols, numRows, layers, Cap, Rx, Ry, Rz, dt,iterations);

    float acc = accuracy(tempOut,answer,numRows*numCols*layers);
    printf("Accuracy: %e\n",acc);
    // Fim do trecho copiado; em vez de writeoutput (texto %g), grava os arrays completos.
    int rc = dump(argv[6], tempOut, size) | dump(argv[7], answer, size);
    free(tempIn); free(tempOut); free(powerIn); free(tempCopy); free(answer);
    return rc;
}
