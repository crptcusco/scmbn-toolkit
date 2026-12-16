"""SC-MBN Toolkit: generators, JSON bridge, C++ solver orchestrator, and empirical analysis."""

from .coupling import CouplingSpec, build_coupling_spec
from .generator import (
    LocalNetworkTemplate,
    generate_cbn_json,
    generate_cnf,
    generate_incremental_edge_sequence,
    generate_incremental_node_sequence,
    instantiate_network_from_template,
    save_network_json,
)
from .reference_solver import solve_network_reference
from .runner import (
    CbnSolverRunner,
    SolverResult,
    locate_solver_binary,
    run_generated_batch,
    write_results_csv,
)
from .schema import SchemaValidationError, validate_experiment_manifest, validate_network_json
from .topology import ALLOWED_TOPOLOGIES, GlobalTopology, generate_topology

__all__ = [
    "ALLOWED_TOPOLOGIES",
    "CbnSolverRunner",
    "CouplingSpec",
    "GlobalTopology",
    "LocalNetworkTemplate",
    "SchemaValidationError",
    "SolverResult",
    "build_coupling_spec",
    "generate_cbn_json",
    "generate_cnf",
    "generate_incremental_edge_sequence",
    "generate_incremental_node_sequence",
    "generate_topology",
    "instantiate_network_from_template",
    "locate_solver_binary",
    "run_generated_batch",
    "save_network_json",
    "solve_network_reference",
    "validate_experiment_manifest",
    "validate_network_json",
    "write_results_csv",
]
