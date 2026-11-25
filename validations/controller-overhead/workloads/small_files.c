/* Small-file class: each unit writes and removes 1000 files of 4 KiB in DIRECTORY (node-local scratch). */
#include "common.h"
#include <fcntl.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv) {
    long units = parse_units(argc, argv);
    if (argc < 4) {
        fprintf(stderr, "usage: %s UNITS RESULT_JSON DIRECTORY\n", argv[0]);
        return 2;
    }
    char block[4096], path[4096];
    memset(block, 'r', sizeof block);
    double start = monotonic_s();
    for (long unit = 0; unit < units; ++unit) {
        for (int file = 0; file < 1000; ++file) {
            snprintf(path, sizeof path, "%s/f%04d", argv[3], file);
            int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0600);
            if (fd < 0 || write(fd, block, sizeof block) != (ssize_t)sizeof block || close(fd)) {
                perror(path);
                return 1;
            }
        }
        for (int file = 0; file < 1000; ++file) {
            snprintf(path, sizeof path, "%s/f%04d", argv[3], file);
            if (unlink(path)) {
                perror(path);
                return 1;
            }
        }
    }
    write_result(argv[2], "files", units, monotonic_s() - start, -1.0, (double)units * 1000.0);
    return 0;
}
