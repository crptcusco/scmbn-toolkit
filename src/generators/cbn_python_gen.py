"""CLI generator creating canonical SC-MBN topology JSONs for scmbn-core."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scmbn_toolkit.generator import generate_cbn_json, save_network_json  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="SC-MBN Canonical JSON Topology Generator")
    parser.add_argument("--topology", type=int, default=3, help="Topology ID (1,2,3,4,7,8,9,10)")
    parser.add_argument("--networks", type=int, default=4, help="Number of local networks")
    parser.add_argument("--vars", type=int, default=5, help="Internal variables per network")
    parser.add_argument("--inputs", type=int, default=2, help="Input coupling variables")
    parser.add_argument("--outputs", type=int, default=2, help="Output variables per edge")
    parser.add_argument("--edges", type=int, default=None, help="Edge count for topology=2")
    parser.add_argument("--coupling", type=str, default="OR", help="Coupling type (OR, AND, XOR, MAJORITY, THRESHOLD, MIXED_RANDOM)")
    parser.add_argument("--coupling-param", type=int, default=1, help="Parameter for THRESHOLD or CONSTANT")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--output", type=str, required=True, help="Output JSON file path")
    args = parser.parse_args()

    data = generate_cbn_json(
        v_topology=args.topology,
        n_networks=args.networks,
        n_var_network=args.vars,
        n_input_variables=args.inputs,
        n_output_variables=args.outputs,
        n_edges=args.edges,
        coupling_type=args.coupling,
        coupling_param=args.coupling_param,
        seed=args.seed,
    )
    out = save_network_json(data, args.output)
    print(f"[OK] Saved canonical SC-MBN JSON to {out}")


if __name__ == "__main__":
    main()
