"""Pure-Python reference SC-MBN solver for small-network parity validation.

Intended strictly for small verification instances (e.g., n_var_network <= 8,
n_networks <= 6) to validate C++ `scmbn-core` outputs without external solvers.
"""

from __future__ import annotations

from collections import defaultdict
from itertools import product
from typing import Any, Dict, List, Set, Tuple


def evaluate_cnf(
    cnf: List[List[int]], state: Dict[int, int], external: Dict[int, int]
) -> int:
    for clause in cnf:
        satisfied = False
        for lit in clause:
            var = abs(lit)
            val = state.get(var, external.get(var, 0))
            if lit < 0:
                val = 1 - val
            if val == 1:
                satisfied = True
                break
        if not satisfied:
            return 0
    return 1


def solve_network_reference(network_json: Dict[str, Any]) -> Dict[str, Any]:
    """Compute exact local attractors, compatible pairs, and attractor fields in pure Python."""
    nets = network_json["local_networks"]
    edges = network_json["directed_edges"]

    # Map incoming signal variables per network
    incoming_sigs: Dict[int, List[int]] = defaultdict(list)
    for e in edges:
        dst = e.get("target", e.get("input_local_network"))
        sig = e.get("signal_var", e.get("index_variable"))
        incoming_sigs[dst].append(sig)

    g_attr_idx = 1
    attr_info: Dict[int, Tuple[int, Tuple[int, ...], Tuple[int, ...], Dict[int, int]]] = {}
    net_scene_attractors: Dict[Tuple[int, int, int], List[int]] = defaultdict(list)
    edge_out_attractors: Dict[Tuple[int, int], List[int]] = defaultdict(list)

    for net in nets:
        net_idx = net["index"]
        ivars = net["internal_variables"]
        n_int = len(ivars)
        logic = net.get("logic", net.get("descriptive_function_variables", []))
        cnf_map = {item["index"]: item["cnf"] for item in logic}
        ext_vars = incoming_sigs[net_idx]

        scenes = list(product((0, 1), repeat=len(ext_vars))) if ext_vars else [()]
        for scene_bits in scenes:
            ext_dict = dict(zip(ext_vars, scene_bits))
            # Enumerate full transition graph on 2^n_int states
            transitions: Dict[Tuple[int, ...], Tuple[int, ...]] = {}
            for bits in product((0, 1), repeat=n_int):
                state_dict = dict(zip(ivars, bits))
                nxt = tuple(
                    evaluate_cnf(cnf_map[v], state_dict, ext_dict) if v in cnf_map else 0
                    for v in ivars
                )
                transitions[bits] = nxt

            visited: Set[Tuple[int, ...]] = set()
            for start in transitions:
                if start in visited:
                    continue
                path: List[Tuple[int, ...]] = []
                path_pos: Dict[Tuple[int, ...], int] = {}
                cur = start
                while cur not in visited:
                    visited.add(cur)
                    path_pos[cur] = len(path)
                    path.append(cur)
                    cur = transitions[cur]
                if cur in path_pos:
                    cycle = path[path_pos[cur] :]
                    # Canonical cycle tuple sorted lexicographically for parity comparison
                    attr_id = g_attr_idx
                    g_attr_idx += 1
                    attr_info[attr_id] = (net_idx, tuple(ext_vars), tuple(scene_bits), ext_dict)

                    for pos, sig_var in enumerate(ext_vars):
                        net_scene_attractors[(net_idx, sig_var, scene_bits[pos])].append(attr_id)

                    # Evaluate outgoing edges on every state of the attractor
                    for e in edges:
                        src = e.get("source", e.get("output_local_network"))
                        if src != net_idx:
                            continue
                        out_vars = e.get("output_vars", e.get("output_variables", []))
                        tt = e.get("true_table", {})
                        out_vals = set()
                        for st in cycle:
                            st_map = dict(zip(ivars, st))
                            key = "".join(str(st_map[v]) for v in out_vars)
                            out_vals.add(int(tt[key]))
                        if len(out_vals) == 1:
                            val = next(iter(out_vals))
                            edge_out_attractors[(e["index"], val)].append(attr_id)

    # Step 2: Compatible pairs per edge
    edge_pairs: Dict[int, List[Tuple[int, int]]] = {}
    total_pairs = 0
    for e in edges:
        e_idx = e["index"]
        dst = e.get("target", e.get("input_local_network"))
        sig = e.get("signal_var", e.get("index_variable"))
        pairs: Set[Tuple[int, int]] = set()
        for val in (0, 1):
            srcs = edge_out_attractors[(e_idx, val)]
            dsts = net_scene_attractors[(dst, sig, val)]
            for s_id in srcs:
                for d_id in dsts:
                    pairs.add((s_id, d_id))
            total_pairs += len(srcs) * len(dsts)
        edge_pairs[e_idx] = sorted(pairs)

    # Step 3: Hash-join stable attractor fields
    fields: List[Dict[int, int]] = []
    if edges:
        first_e = edges[0]
        u0 = first_e.get("source", first_e.get("output_local_network"))
        v0 = first_e.get("target", first_e.get("input_local_network"))
        for a, b in edge_pairs[first_e["index"]]:
            if u0 == v0 and a != b:
                continue
            fields.append({u0: a, v0: b})

        for e in edges[1:]:
            u = e.get("source", e.get("output_local_network"))
            v = e.get("target", e.get("input_local_network"))
            pairs = edge_pairs[e["index"]]
            if not pairs or not fields:
                fields = []
                break
            next_fields: List[Dict[int, int]] = []
            u_cov = u in fields[0]
            v_cov = v in fields[0]
            if u == v:
                valid = {a for a, b in pairs if a == b}
                for f in fields:
                    if not u_cov:
                        for a in valid:
                            nf = dict(f)
                            nf[u] = a
                            next_fields.append(nf)
                    elif f[u] in valid:
                        next_fields.append(f)
            elif u_cov and v_cov:
                valid_set = set(pairs)
                for f in fields:
                    if (f[u], f[v]) in valid_set:
                        next_fields.append(f)
            elif u_cov:
                adj = defaultdict(list)
                for a, b in pairs:
                    adj[a].append(b)
                for f in fields:
                    for b in adj.get(f[u], []):
                        nf = dict(f)
                        nf[v] = b
                        next_fields.append(nf)
            elif v_cov:
                adj = defaultdict(list)
                for a, b in pairs:
                    adj[b].append(a)
                for f in fields:
                    for a in adj.get(f[v], []):
                        nf = dict(f)
                        nf[u] = a
                        next_fields.append(nf)
            else:
                for f in fields:
                    for a, b in pairs:
                        nf = dict(f)
                        nf[u] = a
                        nf[v] = b
                        next_fields.append(nf)
            fields = next_fields

    # Count fields by global scenes
    global_scenes_counts: Dict[str, int] = defaultdict(int)
    canonical_fields = [sorted(f.values()) for f in fields]
    for f in fields:
        sig_vals: Dict[int, int] = {}
        for attr_id in f.values():
            _, ext_vars, scene_bits, _ = attr_info[attr_id]
            for pos, sv in enumerate(ext_vars):
                sig_vals[sv] = scene_bits[pos]
        key = "".join(str(sig_vals[k]) for k in sorted(sig_vals))
        global_scenes_counts[key] += 1

    return {
        "local_attractors_count": len(attr_info),
        "compatible_pairs_count": total_pairs,
        "attractor_fields_count": len(canonical_fields),
        "attractor_fields": sorted(canonical_fields),
        "global_scenes_counts": dict(global_scenes_counts),
    }
