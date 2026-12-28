#ifndef RENDERER_BENCHMARK_H
#define RENDERER_BENCHMARK_H

extern unsigned int gBenchmarkClock;
void BenchmarkRace(void);
void BenchmarkStep(void);
void BenchmarkRender(void);
void BenchmarkReplay(void);

#endif
