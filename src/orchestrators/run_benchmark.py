"""Hybrid benchmark orchestrator comparing Python reference solver vs scmbn-core C++."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scmbn_toolkit.generator import generate_cbn_json, save_network_json  # noqa: E402
from scmbn_toolkit.reference_solver import solve_network_reference  # noqa: E402
from scmbn_toolkit.runner import CbnSolverRunner  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="SC-MBN Hybrid Benchmark & Parity Check")
    parser.add_argument("--topology", type=int, default=3, help="Topology ID")
    parser.add_argument("--networks", type=int, default=4, help="Number of local networks")
    parser.add_argument("--vars", type=int, default=4, help="Variables per local network")
    parser.add_argument("--samples", type=int, default=3, help="Number of random samples")
    parser.add_argument("--seed", type=int, default=42, help="Base seed")
    parser.add_argument("--output-dir", type=str, default="results/hybrid_benchmark", help="Output directory")
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    runner = CbnSolverRunner()

    for i in range(1, args.samples + 1):
        net_json = generate_cbn_json(
            v_topology=args.topology,
            n_networks=args.networks,
            n_var_network=args.vars,
            seed=args.seed + i,
        )
        topo_path = out_dir / f"sample_{i}_topology.json"
        save_network_json(net_json, topo_path)

        py_res = solve_network_reference(net_json)
        cpp_res = runner.run_network_json(topo_path, out_dir / f"sample_{i}_cpp", sample_id=i)
        if cpp_res.status == "BINARY_NOT_FOUND":
            print(f"[SKIP C++] {cpp_res.error_message}")
            print(f"  Sample {i} Python ref fields: {py_res['attractor_fields_count']}")
            continue

        match = py_res["attractor_fields_count"] == cpp_res.attractor_fields
        print(
            f"Sample {i}: py_fields={py_res['attractor_fields_count']} | "
            f"cpp_fields={cpp_res.attractor_fields} ({cpp_res.total_ms:.2f} ms) | parity={match}"
        )


if __name__ == "__main__":
    main()
