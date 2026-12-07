# ARQ Benchmark Results

This branch is updated by the weekly benchmark workflow. Raw Google Benchmark JSON
is retained with each workflow run as an artifact.

**Latest run:** 2026-12-07T13:46:11Z

| Context | Value |
|---|---|
| Commit | [62bd2c702aad](https://github.com/ej20002015/ARQ/commit/62bd2c702aad4d2ad2de61cc4047c8d784041b0e) |
| Workflow | [run 47833504896](https://github.com/ej20002015/ARQ/actions/runs/47833504896) |
| Branch | `master` |
| Runner | ubuntu-24.04 |
| Compiler | GCC 14.3.0 |
| CPU | Intel(R) Xeon(R) 6975P-C |
| Logical CPUs | 4 |
| Google Benchmark | v1.9.1 |

## Latest measurements

| Suite | Benchmark | Median CPU | Change | Median real | Throughput | CPU CV |
|---|---|---:|---:|---:|---:|---:|
| ARQMarket | `MarketBenchmark/AcquireSnapshotAndReadFXRate/MarketSize:32` | 15.3 ns | new baseline | 15.3 ns | 65.4 M/s | 0.11% |
| ARQMarket | `MarketBenchmark/AcquireSnapshotAndReadFXRate/MarketSize:512` | 14.7 ns | new baseline | 14.7 ns | 68.2 M/s | 0.08% |
| ARQMarket | `MarketBenchmark/AcquireSnapshotAndReadFXRate/MarketSize:8192` | 15.2 ns | new baseline | 15.2 ns | 65.9 M/s | 0.17% |
| ARQMarket | `MarketBenchmark/UpdateSnapshot/MarketSize:32/UpdateSize:1` | 42.3 µs | new baseline | 42.1 µs | 23.7 k/s | 5.06% |
| ARQMarket | `MarketBenchmark/UpdateSnapshot/MarketSize:512/UpdateSize:1` | 42.4 µs | new baseline | 42.3 µs | 23.6 k/s | 5.83% |
| ARQMarket | `MarketBenchmark/UpdateSnapshot/MarketSize:8192/UpdateSize:1` | 46.5 µs | new baseline | 46.3 µs | 21.5 k/s | 5.15% |
| ARQMarket | `MarketBenchmark/UpdateSnapshot/MarketSize:8192/UpdateSize:32` | 45.6 µs | new baseline | 45.5 µs | 701 k/s | 3.49% |
| ARQUtils | `LoggerBenchmark/InfoLogging` | 5.28 µs | new baseline | 5.3 µs | 189 k/s | 1.31% |

CPU-time changes are relative to the previous run with the same runner image,
compiler, CPU model, logical CPU count and Google Benchmark version. Negative values
are faster. No automatic regression threshold is applied while the baseline is being
established.

See [HISTORY.md](HISTORY.md) for all recorded runs and `history.json` for the
machine-readable data.
