
## 2026-12-18 Long-history retrieval smoke (partial)

P04-08 now has a reproducible PC benchmark: `Tools/pc_history_cost_smoke.py`; record `docs/history-cost-smoke-20261218.json`. For synthetic archives (5 repeats), 1k events: restore/search 2.85/5.68 ms; 10k: 31.20/63.72 ms; 50k: 169.72/401.37 ms. Selective detail query at 50k returned 2 rows with complete coverage. This measures JSON archive decoding and production archive filtering only; physical disk, network, Unity/Quest and receiver apply are outside scope. Task remains partial; final study remains unperformed.
