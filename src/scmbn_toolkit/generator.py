"""Deterministic SC-MBN JSON network and template generators."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .coupling import build_coupling_spec
from .schema import validate_network_json
from .topology import Edge, GlobalTopology, generate_topology


def simplify_clause(clause: Sequence[int]) -> List[int]:
    """Remove duplicate literals and drop tautological complementary pairs."""
    seen = sorted(set(clause))
    s = set(seen)
    return [lit for lit in seen if -lit not in s]


def generate_cnf(
    internal_vars: Sequence[int],
    input_signal_var: Optional[int],
    max_clauses: int = 2,
    max_literals: int = 3,
    rng: Optional[random.Random] = None,
) -> List[List[int]]:
    """Generate a valid non-empty random CNF list over `internal_vars` (+ optional `input_signal_var`)."""
    r = rng or random.Random()
    if not internal_vars:
        raise ValueError("internal_vars must be non-empty.")

    for _ in range(100):
        num_clauses = r.randint(1, max(1, max_clauses))
        cnf: List[List[int]] = []

        if input_signal_var is not None:
            sig = -input_signal_var if r.choice([True, False]) else input_signal_var
            cnf.append([sig])

        eff_max_lits = min(max(1, max_literals), len(internal_vars))
        for _ in range(num_clauses):
            k = r.randint(1, eff_max_lits)
            chosen = r.sample(list(internal_vars), k)
            clause = simplify_clause([-v if r.choice([True, False]) else v for v in chosen])
            if clause:
                cnf.append(clause)

        # Deduplicate clauses canonically
        unique = sorted({tuple(sorted(c)) for c in cnf if c})
        if unique:
            return [list(c) for c in unique]

    raise RuntimeError("Failed to generate a non-empty CNF after 100 attempts.")


@dataclass
class LocalNetworkTemplate:
    """Reusable local Boolean dynamics template across modular sub-networks."""

    n_var_network: int
    n_input_variables: int
    n_output_variables: int
    n_max_of_clauses: int = 2
    n_max_of_literals: int = 3
    seed: Optional[int] = None
    output_var_positions: List[int] = field(default_factory=list)
    template_cnfs: Dict[int, List[List[int]]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.template_cnfs:
            self._build()

    def _build(self) -> None:
        rng = random.Random(self.seed)
        # Template indices: internal vars in [n+1 .. 2n], external signals in [2n+1 .. 2n+n_in]
        n = self.n_var_network
        internal_tpl = list(range(n + 1, 2 * n + 1))
        ext_tpl = list(range(2 * n + 1, 2 * n + 1 + max(0, self.n_input_variables)))

        n_in_targets = min(max(0, self.n_input_variables), len(internal_tpl))
        coupled_targets = set(rng.sample(internal_tpl, n_in_targets)) if ext_tpl else set()

        for ivar in internal_tpl:
            sig = rng.choice(ext_tpl) if (ivar in coupled_targets and ext_tpl) else None
            self.template_cnfs[ivar] = generate_cnf(
                internal_vars=internal_tpl,
                input_signal_var=sig,
                max_clauses=self.n_max_of_clauses,
                max_literals=self.n_max_of_literals,
                rng=rng,
            )

        n_out = min(max(1, self.n_output_variables), n)
        self.output_var_positions = sorted(rng.sample(range(1, n + 1), n_out))


def instantiate_network_from_template(
    n_networks: int,
    template: LocalNetworkTemplate,
    edges: Sequence[Edge],
    v_topology: int = 2,
    coupling_type: str = "OR",
    coupling_param: int = 1,
    seed: Optional[int] = None,
    variable_names: Optional[Sequence[str]] = None,
    per_network_random: bool = False,
) -> Dict[str, Any]:
    """Instantiate a canonical SC-MBN JSON dict from a template (or per-network random CNFs)."""
    rng = random.Random(seed)
    n_vars = template.n_var_network

    # 1. Build local network index spaces
    local_nets: List[Dict[str, Any]] = []
    net_internal_vars: Dict[int, List[int]] = {}
    var_counter = 1
    for net_idx in range(1, n_networks + 1):
        ivars = list(range(var_counter, var_counter + n_vars))
        var_counter += n_vars
        net_internal_vars[net_idx] = ivars
        if variable_names and len(variable_names) >= n_vars:
            vnames = list(variable_names[:n_vars])
        else:
            vnames = [f"Var_{k}" for k in range(n_vars)]
        local_nets.append(
            {
                "index": net_idx,
                "internal_variables": ivars,
                "variable_names": vnames,
                "logic": [],
            }
        )

    # 2. Build directed edges with disjoint signal_var IDs
    directed_edges: List[Dict[str, Any]] = []
    incoming_by_net: Dict[int, List[int]] = {i: [] for i in range(1, n_networks + 1)}
    signal_counter = var_counter

    for edge_idx, (src, dst) in enumerate(edges, start=1):
        out_vars = [net_internal_vars[src][pos - 1] for pos in template.output_var_positions]
        spec = build_coupling_spec(
            coupling_type=coupling_type,
            output_vars=out_vars,
            signal_var=signal_counter,
            coupling_param=coupling_param,
            rng=rng,
        )
        directed_edges.append(
            {
                "index": edge_idx,
                "signal_var": signal_counter,
                "source": src,
                "target": dst,
                "output_vars": out_vars,
                "function": spec.function_str,
                "coupling_type": spec.coupling_type,
                "bitmask": spec.bitmask,
                "true_table": spec.true_table,
            }
        )
        incoming_by_net[dst].append(signal_counter)
        signal_counter += 1

    # 3. Map local CNF dynamics for each network
    for net in local_nets:
        net_idx = net["index"]
        ivars = net["internal_variables"]
        in_sigs = incoming_by_net[net_idx]

        if per_network_random:
            net_tpl = LocalNetworkTemplate(
                n_var_network=n_vars,
                n_input_variables=template.n_input_variables,
                n_output_variables=template.n_output_variables,
                n_max_of_clauses=template.n_max_of_clauses,
                n_max_of_literals=template.n_max_of_literals,
                seed=(seed + net_idx * 997) if seed is not None else None,
            )
            tpl_cnfs = net_tpl.template_cnfs
        else:
            tpl_cnfs = template.template_cnfs

        logic_list: List[Dict[str, Any]] = []
        for local_pos, ivar in enumerate(ivars, start=1):
            tpl_key = local_pos + n_vars
            pre_cnf = tpl_cnfs[tpl_key]
            mapped_cnf: List[List[int]] = []
            for pre_clause in pre_cnf:
                clause: List[int] = []
                for lit in pre_clause:
                    abs_v = abs(lit)
                    if n_vars + 1 <= abs_v <= 2 * n_vars:
                        mapped_v = (abs_v - n_vars) + (net_idx - 1) * n_vars
                    elif abs_v > 2 * n_vars:
                        if not in_sigs:
                            continue
                        sig_idx = abs_v - (2 * n_vars) - 1
                        mapped_v = in_sigs[sig_idx % len(in_sigs)]
                    else:
                        mapped_v = abs_v
                    clause.append(-mapped_v if lit < 0 else mapped_v)
                if clause:
                    mapped_cnf.append(clause)
            if not mapped_cnf:
                mapped_cnf = generate_cnf(
                    internal_vars=ivars,
                    input_signal_var=None,
                    max_clauses=template.n_max_of_clauses,
                    max_literals=template.n_max_of_literals,
                    rng=rng,
                )
            logic_list.append({"index": ivar, "cnf": mapped_cnf})

        net["logic"] = logic_list

    network_json: Dict[str, Any] = {
        "metadata": {
            "v_topology": v_topology,
            "n_networks": n_networks,
            "n_var_network": n_vars,
            "n_input_variables": template.n_input_variables,
            "n_output_variables": template.n_output_variables,
            "n_max_of_clauses": template.n_max_of_clauses,
            "n_max_of_literals": template.n_max_of_literals,
            "n_edges": len(directed_edges),
            "coupling_type": coupling_type.upper(),
            "coupling_param": coupling_param,
            "per_network_random": per_network_random,
            "seed": seed,
        },
        "local_networks": local_nets,
        "directed_edges": directed_edges,
    }
    validate_network_json(network_json)
    return network_json


def generate_cbn_json(
    v_topology: int,
    n_networks: int,
    n_var_network: int,
    n_input_variables: int = 2,
    n_output_variables: int = 2,
    n_max_of_clauses: int = 2,
    n_max_of_literals: int = 2,
    n_edges: Optional[int] = None,
    coupling_type: str = "OR",
    coupling_param: int = 1,
    seed: Optional[int] = None,
    per_network_random: bool = False,
    variable_names: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """One-shot generator producing a validated SC-MBN JSON network ready for scmbn-core."""
    topo = generate_topology(
        v_topology=v_topology,
        n_nodes=n_networks,
        n_edges=n_edges,
        seed=seed,
    )
    template = LocalNetworkTemplate(
        n_var_network=n_var_network,
        n_input_variables=n_input_variables,
        n_output_variables=n_output_variables,
        n_max_of_clauses=n_max_of_clauses,
        n_max_of_literals=n_max_of_literals,
        seed=(seed + 17) if seed is not None else None,
    )
    return instantiate_network_from_template(
        n_networks=n_networks,
        template=template,
        edges=topo.edges,
        v_topology=v_topology,
        coupling_type=coupling_type,
        coupling_param=coupling_param,
        seed=seed,
        variable_names=variable_names,
        per_network_random=per_network_random,
    )


def generate_incremental_node_sequence(
    v_topology: int,
    n_min: int,
    n_max: int,
    n_var_network: int,
    n_input_variables: int = 2,
    n_output_variables: int = 2,
    n_max_of_clauses: int = 2,
    n_max_of_literals: int = 2,
    coupling_type: str = "OR",
    coupling_param: int = 1,
    seed: Optional[int] = None,
) -> List[Tuple[int, Dict[str, Any]]]:
    """Generate a sequence of CBNs growing from `n_min` to `n_max` nodes using a shared template."""
    topo: GlobalTopology = generate_topology(v_topology=v_topology, n_nodes=n_min, seed=seed)
    template = LocalNetworkTemplate(
        n_var_network=n_var_network,
        n_input_variables=n_input_variables,
        n_output_variables=n_output_variables,
        n_max_of_clauses=n_max_of_clauses,
        n_max_of_literals=n_max_of_literals,
        seed=(seed + 17) if seed is not None else None,
    )
    sequence: List[Tuple[int, Dict[str, Any]]] = []
    for n_nets in range(n_min, n_max + 1):
        net_json = instantiate_network_from_template(
            n_networks=n_nets,
            template=template,
            edges=list(topo.edges),
            v_topology=v_topology,
            coupling_type=coupling_type,
            coupling_param=coupling_param,
            seed=(seed + n_nets) if seed is not None else None,
        )
        sequence.append((n_nets, net_json))
        if n_nets < n_max:
            topo.add_node()
    return sequence


def generate_incremental_edge_sequence(
    v_topology: int,
    n_networks: int,
    n_edges_min: int,
    n_edges_max: int,
    n_var_network: int,
    n_input_variables: int = 2,
    n_output_variables: int = 2,
    n_max_of_clauses: int = 2,
    n_max_of_literals: int = 2,
    coupling_type: str = "OR",
    coupling_param: int = 1,
    seed: Optional[int] = None,
) -> List[Tuple[int, Dict[str, Any]]]:
    """Generate a sequence of CBNs with fixed nodes `n_networks` and growing coupling edges."""
    topo: GlobalTopology = generate_topology(
        v_topology=v_topology, n_nodes=n_networks, n_edges=n_edges_min, seed=seed
    )
    template = LocalNetworkTemplate(
        n_var_network=n_var_network,
        n_input_variables=n_input_variables,
        n_output_variables=n_output_variables,
        n_max_of_clauses=n_max_of_clauses,
        n_max_of_literals=n_max_of_literals,
        seed=(seed + 17) if seed is not None else None,
    )
    sequence: List[Tuple[int, Dict[str, Any]]] = []
    for target_e in range(n_edges_min, n_edges_max + 1):
        while len(topo.edges) < target_e:
            added = topo.add_random_edge()
            if added is None:
                break
        net_json = instantiate_network_from_template(
            n_networks=n_networks,
            template=template,
            edges=list(topo.edges),
            v_topology=v_topology,
            coupling_type=coupling_type,
            coupling_param=coupling_param,
            seed=(seed + target_e) if seed is not None else None,
        )
        sequence.append((len(topo.edges), net_json))
    return sequence


def save_network_json(data: Dict[str, Any], path: str | Path) -> Path:
    """Validate and write a CBN network JSON to disk."""
    validate_network_json(data)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return out
