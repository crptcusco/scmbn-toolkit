# SCMBN Toolkit

Python package for generating, validating, orchestrating, and empirically
analyzing **Stationary-Coupled Modular Boolean Networks (SC-MBNs)**.
Links cleanly via canonical JSON to the native C++ solver (`scmbn-core`).

## Features

- **Canonical JSON Contract (`scmbn_toolkit.schema`)**: Validates network topologies,
  disjoint internal/signal variable indexing, CNF clauses, and truth tables before
  invoking `scmbn-core`.
- **Deterministic Generators (`scmbn_toolkit.generator`, `scmbn_toolkit.topology`, `scmbn_toolkit.coupling`)**:
  Supports all global topologies (`1` Complete, `2` Aleatory Fixed, `3` Cycle,
  `4` Path, `7` Dorogovtsev-Mendes, `8` Small-World, `9` Scale-Free, `10` Erdős-Rényi),
  incremental node/edge growth, shared `LocalNetworkTemplate` vs per-network random
  dynamics, and coupling rules (`OR`, `AND`, `XOR`, `MAJORITY`, `THRESHOLD`, `CONSTANT`, `MIXED_RANDOM`).
- **C++ Solver Orchestrator (`scmbn_toolkit.runner`)**: Locates `scmbn-core` binaries
  (`SCMBN_CORE_BUILD`, `lib/scmbn-core/build`, or `../scmbn-core/build`), runs
  `scientific_benchmarking` / `run_pipeline` via JSON, and handles OOM/timeouts safely.
- **Empirical Complex-Networks Analysis (`scmbn_toolkit.analysis`)**:
  - **Power-Law Rigor (`powerlaw.py`)**: Discrete Clauset–Shalizi–Newman (2009) MLE ($\hat{\alpha}$, $x_{\min}$),
    KS distance, bootstrap $p$-values, Vuong log-likelihood ratio tests vs Exponential /
    Log-Normal / Truncated Power Law, CCDF, and logarithmic binning.
  - **Attractor & Global Scene Metrics (`attractor_metrics.py`)**: Global scene saturation
    ($\text{active} / 2^{|E|}$), Shannon entropy, Gini concentration, scaling exponents
    (polynomial vs exponential), and edge-addition equivalence metrics.
  - **Memory Wall (`memory_wall.py`)**: Empirical RSS growth factors and HPC RAM projection.
  - **Reporting (`reporting.py`)**: Academic LaTeX table generators, optional log-log plots,
    and general grouped statistical PDFs with boxplots and mean-trend pages.
- **Reference Solver (`scmbn_toolkit.reference_solver`)**: Pure-Python ground-truth
  enumerator for small-scale parity verification against C++.

## Installation & Tests

The core library requires only **Python >= 3.10** (standard library). Optional plotting
and DataFrame extras are listed in `requirements.txt` (`pip install -e ".[analysis]"`).

```bash
pip install -e .
python3 -m unittest discover -s tests -v
```

## Biological Models Note

The `data_drosophila_clasic/` and `data_drosophila_update/` assets are retained here for
compatibility and are intended to be migrated into a dedicated `scmbn-bioinformatics`
repository (kept separate from synthetic scaling experiments in `scmbn-journal`).
