"""JSON schema validation for SC-MBN network topologies and experiment manifests."""

from __future__ import annotations

from typing import Any, Dict, List


class SchemaValidationError(ValueError):
    """Raised when a CBN topology JSON or experiment manifest violates the contract."""


def validate_network_json(data: Dict[str, Any]) -> None:
    """Validate the canonical JSON contract shared between scmbn-toolkit and scmbn-core.

    Raises:
        SchemaValidationError: If required fields are missing or indices are inconsistent.
    """
    if not isinstance(data, dict):
        raise SchemaValidationError("Network JSON root must be an object.")

    for key in ("local_networks", "directed_edges"):
        if key not in data or not isinstance(data[key], list):
            raise SchemaValidationError(f"Missing or invalid '{key}' array.")

    net_indices = set()
    all_internal_vars = set()
    net_internal_map: Dict[int, set[int]] = {}

    for i, net in enumerate(data["local_networks"]):
        if not isinstance(net, dict):
            raise SchemaValidationError(f"local_networks[{i}] must be an object.")
        if "index" not in net or not isinstance(net["index"], int):
            raise SchemaValidationError(f"local_networks[{i}] missing integer 'index'.")
        idx = net["index"]
        if idx in net_indices:
            raise SchemaValidationError(f"Duplicate local network index: {idx}.")
        net_indices.add(idx)

        ivars = net.get("internal_variables")
        if not isinstance(ivars, list) or not ivars:
            raise SchemaValidationError(f"Network {idx} must have non-empty 'internal_variables'.")
        for v in ivars:
            if not isinstance(v, int):
                raise SchemaValidationError(f"Network {idx} has non-integer internal variable {v!r}.")
            if v in all_internal_vars:
                raise SchemaValidationError(f"Duplicate internal variable index {v} across networks.")
            all_internal_vars.add(v)
        net_internal_map[idx] = set(ivars)

        logic = net.get("logic", net.get("descriptive_function_variables"))
        if not isinstance(logic, list):
            raise SchemaValidationError(f"Network {idx} missing 'logic' or 'descriptive_function_variables'.")
        for var_entry in logic:
            if not isinstance(var_entry, dict) or "index" not in var_entry or "cnf" not in var_entry:
                raise SchemaValidationError(f"Network {idx} has malformed logic entry: {var_entry!r}.")
            if not isinstance(var_entry["cnf"], list):
                raise SchemaValidationError(f"Network {idx} variable {var_entry['index']} CNF must be a list.")

    signal_vars = set()
    edge_indices = set()
    for i, edge in enumerate(data["directed_edges"]):
        if not isinstance(edge, dict):
            raise SchemaValidationError(f"directed_edges[{i}] must be an object.")
        idx = edge.get("index")
        if not isinstance(idx, int) or idx in edge_indices:
            raise SchemaValidationError(f"directed_edges[{i}] invalid or duplicate 'index': {idx!r}.")
        edge_indices.add(idx)

        src = edge.get("source", edge.get("output_local_network"))
        dst = edge.get("target", edge.get("input_local_network"))
        if src not in net_indices or dst not in net_indices:
            raise SchemaValidationError(f"Edge {idx} references unknown network(s): {src} -> {dst}.")

        sig_var = edge.get("signal_var", edge.get("index_variable"))
        if not isinstance(sig_var, int):
            raise SchemaValidationError(f"Edge {idx} missing integer 'signal_var'/'index_variable'.")
        if sig_var in all_internal_vars:
            raise SchemaValidationError(
                f"Edge {idx} signal_var {sig_var} collides with an internal variable; "
                "signal variables must be disjoint from internal variables."
            )
        if sig_var in signal_vars:
            raise SchemaValidationError(f"Duplicate edge signal_var {sig_var} on edge {idx}.")
        signal_vars.add(sig_var)

        out_vars = edge.get("output_vars", edge.get("output_variables"))
        if not isinstance(out_vars, list) or not out_vars:
            raise SchemaValidationError(f"Edge {idx} must specify non-empty 'output_vars'.")
        for ov in out_vars:
            if ov not in net_internal_map[src]:
                raise SchemaValidationError(
                    f"Edge {idx} output variable {ov} is not an internal variable of source network {src}."
                )

        has_tt = isinstance(edge.get("true_table"), dict) and len(edge["true_table"]) > 0
        has_fn = bool(edge.get("function", edge.get("coupling_function", "")).strip())
        if not has_tt and not has_fn:
            raise SchemaValidationError(f"Edge {idx} must define 'true_table' or 'function'.")


def validate_experiment_manifest(manifest: Dict[str, Any]) -> List[str]:
    """Validate an experiment manifest dictionary and return any warnings."""
    if not isinstance(manifest, dict):
        raise SchemaValidationError("Experiment manifest must be a JSON object.")

    required = ["experiment_id", "title", "mode", "parameters"]
    missing = [k for k in required if k not in manifest]
    if missing:
        raise SchemaValidationError(f"Experiment manifest missing keys: {missing}")

    params = manifest["parameters"]
    if not isinstance(params, dict):
        raise SchemaValidationError("'parameters' must be an object.")

    warnings: List[str] = []
    n_nets = params.get("n_networks_max", params.get("n_networks", 0))
    n_vars = params.get("n_vars_max", params.get("n_var_network", 0))
    if isinstance(n_nets, int) and n_nets >= 12:
        warnings.append(
            f"High network count ({n_nets}) may trigger exponential attractor-field growth (Memory Wall)."
        )
    if isinstance(n_vars, int) and n_vars >= 20:
        warnings.append(
            f"High local variable count ({n_vars}) requires SAT-based solver and substantial RAM/time."
        )
    return warnings
