"""Coupling function strategies and truth-table encoders compatible with scmbn-core."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations, product
import random
from typing import Dict, List, Optional


@dataclass(frozen=True)
class CouplingSpec:
    """Evaluated coupling rule ready for JSON serialization."""

    coupling_type: str
    function_str: str
    true_table: Dict[str, str]
    cnf_clauses: List[List[int]]
    bitmask: int


def build_coupling_spec(
    coupling_type: str,
    output_vars: List[int],
    signal_var: int,
    coupling_param: int = 1,
    rng: Optional[random.Random] = None,
) -> CouplingSpec:
    """Build symbolic string, truth table, bitmask, and CNF clauses for an edge coupling."""
    ctype = coupling_type.strip().upper()
    k = len(output_vars)
    if k == 0:
        raise ValueError("output_vars must be non-empty.")

    if ctype == "BUFFER" or (k == 1 and ctype in ("OR", "AND", "IDENTITY")):
        func_str = f" {output_vars[0]} " if ctype != "CONSTANT" else f" {1 if coupling_param else 0} "
    elif ctype == "OR":
        func_str = " " + " ∨ ".join(map(str, output_vars)) + " "
    elif ctype == "AND":
        func_str = " " + " ∧ ".join(map(str, output_vars)) + " "
    elif ctype == "XOR":
        # Express XOR cleanly in truth-table form; scmbn-core consumes true_table directly
        func_str = "XOR(" + ", ".join(map(str, output_vars)) + ")"
    elif ctype == "MAJORITY":
        thresh = (k // 2) + 1
        func_str = f" Threshold({thresh}, {{{', '.join(map(str, output_vars))}}}) "
    elif ctype == "THRESHOLD":
        if coupling_param <= 0:
            raise ValueError("Threshold coupling_param must be >= 1.")
        func_str = f" Threshold({coupling_param}, {{{', '.join(map(str, output_vars))}}}) "
    elif ctype == "CONSTANT":
        val = 1 if coupling_param else 0
        func_str = f" {val} "
    elif ctype == "MIXED_RANDOM":
        func_str = f"MixedRandom({', '.join(map(str, output_vars))})"
    else:
        raise ValueError(f"Unsupported coupling_type: {coupling_type!r}")

    # Truth table keys ordered as bitstrings matching output_vars[0..k-1]
    random_bits: Optional[List[int]] = None
    if ctype == "MIXED_RANDOM":
        r = rng or random.Random()
        random_bits = [r.randint(0, 1) for _ in range(1 << k)]

    true_table: Dict[str, str] = {}
    bitmask = 0
    for idx, bits in enumerate(product((0, 1), repeat=k)):
        key = "".join(str(b) for b in bits)
        ones = sum(bits)
        if ctype in ("OR", "BUFFER", "IDENTITY"):
            out = 1 if ones >= 1 else 0
        elif ctype == "AND":
            out = 1 if ones == k else 0
        elif ctype == "XOR":
            out = ones % 2
        elif ctype == "MAJORITY":
            out = 1 if ones > (k / 2.0) else 0
        elif ctype == "THRESHOLD":
            out = 1 if ones >= coupling_param else 0
        elif ctype == "CONSTANT":
            out = 1 if coupling_param else 0
        elif ctype == "MIXED_RANDOM":
            assert random_bits is not None
            out = random_bits[idx]
        else:
            out = 0
        true_table[key] = str(out)
        if out:
            bitmask |= 1 << idx

    cnf_clauses = _to_cnf(ctype, output_vars, signal_var, coupling_param, true_table)
    return CouplingSpec(
        coupling_type=ctype,
        function_str=func_str,
        true_table=true_table,
        cnf_clauses=cnf_clauses,
        bitmask=bitmask,
    )


def _to_cnf(
    ctype: str,
    output_vars: List[int],
    signal_var: int,
    coupling_param: int,
    true_table: Dict[str, str],
) -> List[List[int]]:
    k = len(output_vars)
    if ctype in ("OR", "BUFFER", "IDENTITY"):
        clauses = [[-v, signal_var] for v in output_vars]
        clauses.append(list(output_vars) + [-signal_var])
        return clauses
    if ctype == "AND":
        clauses = [[v, -signal_var] for v in output_vars]
        clauses.append([-v for v in output_vars] + [signal_var])
        return clauses
    if ctype == "CONSTANT":
        return [[signal_var]] if coupling_param else [[-signal_var]]
    if ctype in ("THRESHOLD", "MAJORITY"):
        thresh = ((k // 2) + 1) if ctype == "MAJORITY" else coupling_param
        if thresh > k:
            return [[-signal_var]]
        clauses = []
        for combo in combinations(output_vars, thresh):
            clauses.append([-v for v in combo] + [signal_var])
        for combo in combinations(output_vars, k - thresh + 1):
            clauses.append([-signal_var] + list(combo))
        return clauses

    # General truth-table CNF encoding (XOR, MIXED_RANDOM)
    clauses = []
    for key, val in true_table.items():
        lits = [-output_vars[j] if key[j] == "1" else output_vars[j] for j in range(k)]
        lits.append(signal_var if val == "1" else -signal_var)
        clauses.append(lits)
    return clauses
