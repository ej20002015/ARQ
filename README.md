# ARQ Benchmark Results

This branch is updated by the weekly benchmark workflow. Raw Google Benchmark JSON
is retained with each workflow run as an artifact.

**Latest run:** 2026-12-14T19:38:50Z

| Context | Value |
|---|---|
| Commit | [910129f76582](https://github.com/ej20002015/ARQ/commit/910129f7658212a1f1070cce17a2ccbaeed32328) |
| Workflow | [run 49373408232](https://github.com/ej20002015/ARQ/actions/runs/49373408232) |
| Branch | `master` |
| Runner | ubuntu-24.04 |
| Compiler | GCC 14.3.0 |
| CPU | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz |
| Logical CPUs | 4 |
| Google Benchmark | v1.9.1 |

## Latest measurements

| Suite | Benchmark | Median CPU | Change | Median real | Throughput | CPU CV |
|---|---|---:|---:|---:|---:|---:|
| ARQMarket | `MarketBenchmark/AcquireSnapshotAndReadFXRate/MarketSize:32` | 20.4 ns | new baseline | 20.4 ns | 48.9 M/s | 0.42% |
| ARQMarket | `MarketBenchmark/AcquireSnapshotAndReadFXRate/MarketSize:512` | 18.8 ns | new baseline | 18.8 ns | 53.2 M/s | 0.05% |
| ARQMarket | `MarketBenchmark/AcquireSnapshotAndReadFXRate/MarketSize:8192` | 19.3 ns | new baseline | 19.3 ns | 51.7 M/s | 0.44% |
| ARQMarket | `MarketBenchmark/UpdateSnapshot/MarketSize:32/UpdateSize:1` | 86.4 µs | new baseline | 86.2 µs | 11.6 k/s | 3.36% |
| ARQMarket | `MarketBenchmark/UpdateSnapshot/MarketSize:512/UpdateSize:1` | 86 µs | new baseline | 85.8 µs | 11.6 k/s | 41.99% |
| ARQMarket | `MarketBenchmark/UpdateSnapshot/MarketSize:8192/UpdateSize:1` | 85.8 µs | new baseline | 85.6 µs | 11.7 k/s | 0.83% |
| ARQMarket | `MarketBenchmark/UpdateSnapshot/MarketSize:8192/UpdateSize:32` | 89.1 µs | new baseline | 88.9 µs | 359 k/s | 0.64% |
| ARQUtils | `LoggerBenchmark/InfoLogging` | 7.57 µs | new baseline | 7.98 µs | 132 k/s | 17.20% |

CPU-time changes are relative to the previous run with the same runner image,
compiler, CPU model, logical CPU count and Google Benchmark version. Negative values
are faster. No automatic regression threshold is applied while the baseline is being
established.

See [HISTORY.md](HISTORY.md) for all recorded runs and `history.json` for the
machine-readable data.
