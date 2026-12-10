// Minimal STREAM memory-bandwidth benchmark (standalone, no external deps).
//
// Measures sustained DRAM bandwidth with a 1 GiB-per-array working set
// (3 GiB total, defeats every cache AMD Raven Ridge-class APU has).
//
// Build:   gcc -O3 -march=native -funroll-loops -o stream stream.c
// Run:     ./stream
// Purpose: verify configured DDR4 speed (see docs/hardware-bringup.md).
//
// Reference points, dual channel:
//   DDR4-2666 (M715q stock): 42.7 GB/s theory; single-thread Zen 1 measures
//     Copy ~25, Scale ~17, Add ~20, Triad ~19 GB/s (healthy, 55-60% eff.)
//   DDR4-1333 (downclocked): theory 21.3 GB/s; Copy above ~21 proves
//     no downclock regardless of what dmidecode claims.
//
// History note: an earlier version of this file reported byte counts as
// 2.0*N / 4.0*N instead of 2.0*N*sizeof(double) / 3.0*N*sizeof(double),
// undercounting results 8x/6x. Verify byte math before trusting numbers.
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

#define N 134217728 /* 1 GiB per array as double */
#define NTIMES 8
#define STREAM_TYPE double

static STREAM_TYPE *a, *b, *c;

int main(void) {
    double bytes[4] = {
        2.0 * N * sizeof(STREAM_TYPE), /* Copy: read a, write c */
        2.0 * N * sizeof(STREAM_TYPE), /* Scale: read a, write b */
        3.0 * N * sizeof(STREAM_TYPE), /* Add: read a,b; write c */
        3.0 * N * sizeof(STREAM_TYPE), /* Triad: read b,c; write a */
    };
    char *label[4] = {"Copy:", "Scale:", "Add:", "Triad:"};
    double t[4][NTIMES] = {{0}};
    struct timespec s, e;

    a = malloc((long)N * sizeof(STREAM_TYPE));
    b = malloc((long)N * sizeof(STREAM_TYPE));
    c = malloc((long)N * sizeof(STREAM_TYPE));
    if (!a || !b || !c) { fprintf(stderr, "malloc failed\n"); return 1; }
    for (int i = 0; i < N; i++) { a[i] = 1.0; b[i] = 2.0; c[i] = 0.0; }

    for (int k = 0; k < NTIMES; k++) {
        clock_gettime(CLOCK_MONOTONIC, &s);
        for (int j = 0; j < N; j++) c[j] = a[j];
        clock_gettime(CLOCK_MONOTONIC, &e);
        t[0][k] = (e.tv_sec - s.tv_sec) + (e.tv_nsec - s.tv_nsec) / 1e9;

        clock_gettime(CLOCK_MONOTONIC, &s);
        for (int j = 0; j < N; j++) b[j] = 2.0 * a[j];
        clock_gettime(CLOCK_MONOTONIC, &e);
        t[1][k] = (e.tv_sec - s.tv_sec) + (e.tv_nsec - s.tv_nsec) / 1e9;

        clock_gettime(CLOCK_MONOTONIC, &s);
        for (int j = 0; j < N; j++) c[j] = a[j] + b[j];
        clock_gettime(CLOCK_MONOTONIC, &e);
        t[2][k] = (e.tv_sec - s.tv_sec) + (e.tv_nsec - s.tv_nsec) / 1e9;

        clock_gettime(CLOCK_MONOTONIC, &s);
        for (int j = 0; j < N; j++) a[j] = b[j] + 2.0 * c[j];
        clock_gettime(CLOCK_MONOTONIC, &e);
        t[3][k] = (e.tv_sec - s.tv_sec) + (e.tv_nsec - s.tv_nsec) / 1e9;
    }

    for (int i = 0; i < 4; i++) {
        double best = 1e18;
        for (int k = 1; k < NTIMES; k++)
            if (t[i][k] < best) best = t[i][k];
        printf("%s %.1f GB/s\n", label[i], bytes[i] / best / 1e9);
    }
    return 0;
}
