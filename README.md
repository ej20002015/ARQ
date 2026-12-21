# ARQ Benchmark Results

This branch is updated by the weekly benchmark workflow. Raw Google Benchmark JSON
is retained with each workflow run as an artifact.

**Latest run:** 2026-12-21T10:50:08Z

| Context | Value |
|---|---|
| Commit | [72cd34d1da4d](https://github.com/ej20002015/ARQ/commit/72cd34d1da4d68ed373e8f36514c5cea7c03421d) |
| Workflow | [run 50783541656](https://github.com/ej20002015/ARQ/actions/runs/50783541656) |
| Branch | `master` |
| Runner | ubuntu-24.04 |
| Compiler | GCC 14.3.0 |
| CPU | Intel(R) Xeon(R) 6973P-C |
| Logical CPUs | 4 |
| Google Benchmark | v1.9.1 |

## Latest measurements

| Suite | Benchmark | Median CPU | Change | Median real | Throughput | CPU CV |
|---|---|---:|---:|---:|---:|---:|
| ARQMarket | `MarketBenchmark/AcquireSnapshotAndReadFXRate/MarketSize:32` | 15.2 ns | new baseline | 15.2 ns | 66 M/s | 2.53% |
| ARQMarket | `MarketBenchmark/AcquireSnapshotAndReadFXRate/MarketSize:512` | 14.5 ns | new baseline | 14.5 ns | 68.9 M/s | 2.97% |
| ARQMarket | `MarketBenchmark/AcquireSnapshotAndReadFXRate/MarketSize:8192` | 14.9 ns | new baseline | 14.9 ns | 67.2 M/s | 2.45% |
| ARQMarket | `MarketBenchmark/UpdateSnapshot/MarketSize:32/UpdateSize:1` | 39.6 µs | new baseline | 39.5 µs | 25.2 k/s | 3.82% |
| ARQMarket | `MarketBenchmark/UpdateSnapshot/MarketSize:512/UpdateSize:1` | 42.3 µs | new baseline | 42.2 µs | 23.6 k/s | 6.31% |
| ARQMarket | `MarketBenchmark/UpdateSnapshot/MarketSize:8192/UpdateSize:1` | 42.6 µs | new baseline | 42.5 µs | 23.4 k/s | 8.24% |
| ARQMarket | `MarketBenchmark/UpdateSnapshot/MarketSize:8192/UpdateSize:32` | 42.1 µs | new baseline | 42 µs | 761 k/s | 3.79% |
| ARQUtils | `LoggerBenchmark/InfoLogging` | 7.09 µs | +28.84% | 7.15 µs | 141 k/s | 11.21% |

CPU-time changes are relative to the previous run with the same runner image,
compiler, CPU model, logical CPU count and Google Benchmark version. Negative values
are faster. No automatic regression threshold is applied while the baseline is being
established.

See [HISTORY.md](HISTORY.md) for all recorded runs and `history.json` for the
machine-readable data.
