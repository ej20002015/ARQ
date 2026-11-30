# ARQ Benchmark Results

This branch is updated by the weekly benchmark workflow. Raw Google Benchmark JSON
is retained with each workflow run as an artifact.

**Latest run:** 2026-11-30T13:59:38Z

| Context | Value |
|---|---|
| Commit | [d2606cc79805](https://github.com/ej20002015/ARQ/commit/d2606cc798055ce9289caa2707b5f8fd67309585) |
| Workflow | [run 46432987249](https://github.com/ej20002015/ARQ/actions/runs/46432987249) |
| Branch | `master` |
| Runner | ubuntu-24.04 |
| Compiler | GCC 14.3.0 |
| CPU | INTEL(R) XEON(R) PLATINUM 8573C |
| Logical CPUs | 4 |
| Google Benchmark | v1.9.1 |

## Latest measurements

| Suite | Benchmark | Median CPU | Change | Median real | Throughput | CPU CV |
|---|---|---:|---:|---:|---:|---:|
| ARQMarket | `MarketBenchmark/AcquireSnapshotAndReadFXRate/MarketSize:32` | 21.4 ns | -2.92% | 21.4 ns | 46.8 M/s | 0.14% |
| ARQMarket | `MarketBenchmark/AcquireSnapshotAndReadFXRate/MarketSize:512` | 19.9 ns | -1.92% | 19.9 ns | 50.2 M/s | 0.51% |
| ARQMarket | `MarketBenchmark/AcquireSnapshotAndReadFXRate/MarketSize:8192` | 20.6 ns | -2.69% | 20.6 ns | 48.6 M/s | 0.36% |
| ARQMarket | `MarketBenchmark/UpdateSnapshot/MarketSize:32/UpdateSize:1` | 63.9 µs | -0.33% | 63.8 µs | 15.6 k/s | 4.16% |
| ARQMarket | `MarketBenchmark/UpdateSnapshot/MarketSize:512/UpdateSize:1` | 66.4 µs | +2.66% | 66.3 µs | 15.1 k/s | 3.10% |
| ARQMarket | `MarketBenchmark/UpdateSnapshot/MarketSize:8192/UpdateSize:1` | 67.1 µs | +6.83% | 67 µs | 14.9 k/s | 4.06% |
| ARQMarket | `MarketBenchmark/UpdateSnapshot/MarketSize:8192/UpdateSize:32` | 66.3 µs | -0.53% | 66.2 µs | 482 k/s | 3.13% |
| ARQUtils | `LoggerBenchmark/InfoLogging` | 7.46 µs | -17.03% | 7.57 µs | 134 k/s | 9.20% |

CPU-time changes are relative to the previous run with the same runner image,
compiler, CPU model, logical CPU count and Google Benchmark version. Negative values
are faster. No automatic regression threshold is applied while the baseline is being
established.

See [HISTORY.md](HISTORY.md) for all recorded runs and `history.json` for the
machine-readable data.
