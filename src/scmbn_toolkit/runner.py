"""Hybrid Python-C++ orchestration bridge linking scmbn-toolkit and scmbn-core via JSON."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import subprocess
from typing import Any, Dict, Iterable, List, Optional, Sequence

from .generator import save_network_json


@dataclass
class SolverResult:
    """Structured execution record from `scmbn-core`."""

    sample_id: int
    status: str  # SUCCESS | OOM | TIMEOUT | BINARY_NOT_FOUND | ERROR
    n_networks: int
    n_vars: int
    n_edges: int
    v_topology: int
    local_attractors: int = 0
    compatible_pairs: int = 0
    attractor_fields: int = 0
    active_global_scenes: int = 0
    step1_ms: float = 0.0
    step2_ms: float = 0.0
    step3_ms: float = 0.0
    total_ms: float = 0.0
    max_rss_kb: float = 0.0
    global_scenes_counts: Dict[str, int] = field(default_factory=dict)
    error_message: str = ""
    raw_json_path: Optional[str] = None


def locate_solver_binary(
    binary_name: str = "scientific_benchmarking",
    search_roots: Optional[Sequence[Path]] = None,
) -> Optional[Path]:
    """Locate a compiled `scmbn-core` executable across standard workspace/submodule paths."""
    env_dir = os.environ.get("SCMBN_CORE_BUILD")
    candidates: List[Path] = []
    if env_dir:
        candidates.append(Path(env_dir) / binary_name)

    toolkit_root = Path(__file__).resolve().parents[2]
    candidates.extend(
        [
            toolkit_root / "lib" / "scmbn-core" / "build" / binary_name,
            toolkit_root.parent / "scmbn-core" / "build" / binary_name,
        ]
    )
    if search_roots:
        for root in search_roots:
            candidates.append(Path(root) / binary_name)
            candidates.append(Path(root) / "build" / binary_name)

    for cand in candidates:
        if cand.is_file() and os.access(cand, os.X_OK):
            return cand
    return None


class CbnSolverRunner:
    """Executes `scmbn-core` binaries on JSON network definitions and collects metrics."""

    def __init__(
        self,
        build_dir: Optional[Path] = None,
        prefer_binary: str = "scientific_benchmarking",
    ) -> None:
        self.build_dir = Path(build_dir) if build_dir else None
        self.prefer_binary = prefer_binary

    def _get_binary(self, name: str) -> Optional[Path]:
        roots = [self.build_dir] if self.build_dir else None
        return locate_solver_binary(name, search_roots=roots)

    def run_network_json(
        self,
        network_json_path: Path,
        output_dir: Path,
        sample_id: int = 1,
        summary_only: bool = True,
        timeout_sec: Optional[float] = None,
    ) -> SolverResult:
        """Invoke `scmbn-core` on a single JSON topology and parse metrics."""
        with Path(network_json_path).open("r", encoding="utf-8") as f:
            net_data = json.load(f)
        meta = net_data.get("metadata", {})
        n_nets = len(net_data.get("local_networks", []))
        n_vars = (
            len(net_data["local_networks"][0].get("internal_variables", []))
            if n_nets > 0
            else 0
        )
        n_edges = len(net_data.get("directed_edges", []))
        v_topo = int(meta.get("v_topology", 0))

        binary = self._get_binary(self.prefer_binary)
        if binary is None:
            return SolverResult(
                sample_id=sample_id,
                status="BINARY_NOT_FOUND",
                n_networks=n_nets,
                n_vars=n_vars,
                n_edges=n_edges,
                v_topology=v_topo,
                error_message=(
                    f"Compiled scmbn-core binary '{self.prefer_binary}' not found. "
                    "Build scmbn-core or set SCMBN_CORE_BUILD."
                ),
            )

        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        if binary.name == "run_pipeline":
            cmd = [str(binary), str(network_json_path)]
        else:
            cmd = [
                str(binary),
                "--input",
                str(network_json_path),
                "--dir",
                str(output_dir),
            ]
            if summary_only:
                cmd.append("--summary-only")

        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout_sec, check=False
            )
        except subprocess.TimeoutExpired:
            return SolverResult(
                sample_id=sample_id,
                status="TIMEOUT",
                n_networks=n_nets,
                n_vars=n_vars,
                n_edges=n_edges,
                v_topology=v_topo,
                error_message=f"Timed out after {timeout_sec}s",
            )

        if proc.returncode in (-9, 137):
            return SolverResult(
                sample_id=sample_id,
                status="OOM",
                n_networks=n_nets,
                n_vars=n_vars,
                n_edges=n_edges,
                v_topology=v_topo,
                error_message="Process killed by OOM killer (SIGKILL / exit 137).",
            )
        if proc.returncode != 0:
            return SolverResult(
                sample_id=sample_id,
                status="ERROR",
                n_networks=n_nets,
                n_vars=n_vars,
                n_edges=n_edges,
                v_topology=v_topo,
                error_message=f"Exit {proc.returncode}: {proc.stderr.strip()}",
            )

        if binary.name == "run_pipeline":
            payload = json.loads(proc.stdout)
            m = payload.get("metrics", {})
            return SolverResult(
                sample_id=sample_id,
                status="SUCCESS",
                n_networks=n_nets,
                n_vars=n_vars,
                n_edges=n_edges,
                v_topology=v_topo,
                local_attractors=int(m.get("local_attractors_count", 0)),
                compatible_pairs=int(m.get("compatible_pairs_count", 0)),
                attractor_fields=int(m.get("attractor_fields_count", 0)),
                active_global_scenes=int(m.get("active_global_scenes_count", 0)),
                step1_ms=float(m.get("step1_time", 0.0)) * 1000.0,
                step2_ms=float(m.get("step2_time", 0.0)) * 1000.0,
                step3_ms=float(m.get("step3_time", 0.0)) * 1000.0,
                total_ms=float(m.get("total_time", 0.0)) * 1000.0,
                global_scenes_counts=payload.get("global_scenes_counts", {}),
            )

        # scientific_benchmarking writes cbn_sample_1_summary.json or cbn_sample_1_dynamics.json
        summary_file = output_dir / "cbn_sample_1_summary.json"
        dynamics_file = output_dir / "cbn_sample_1_dynamics.json"
        target_file = summary_file if summary_file.exists() else dynamics_file
        if not target_file.exists():
            return SolverResult(
                sample_id=sample_id,
                status="ERROR",
                n_networks=n_nets,
                n_vars=n_vars,
                n_edges=n_edges,
                v_topology=v_topo,
                error_message="Expected JSON output file not produced by scientific_benchmarking.",
            )

        with target_file.open("r", encoding="utf-8") as f:
            payload = json.load(f)
        perf = payload.get("performance", {})
        counts = payload.get("counts")
        if not isinstance(counts, dict):
            try:
                counts = extract_dynamics_counts(payload)
            except ValueError as exc:
                return SolverResult(
                    sample_id=sample_id,
                    status="ERROR",
                    n_networks=n_nets,
                    n_vars=n_vars,
                    n_edges=n_edges,
                    v_topology=v_topo,
                    error_message=str(exc),
                )
        scenes = payload.get(
            "global_scenes_counts",
            payload.get("pipeline_execution", {})
            .get("step_3_global_fields", {})
            .get("global_scenes_counts", {}),
        )
        return SolverResult(
            sample_id=sample_id,
            status="SUCCESS",
            n_networks=n_nets,
            n_vars=n_vars,
            n_edges=n_edges,
            v_topology=v_topo,
            local_attractors=int(counts.get("local_attractors", 0)),
            compatible_pairs=int(counts.get("compatible_pairs", 0)),
            attractor_fields=int(counts.get("attractor_fields", 0)),
            active_global_scenes=int(counts.get("active_global_scenes", len(scenes))),
            step1_ms=float(perf.get("step_1_ms", 0.0)),
            step2_ms=float(perf.get("step_2_ms", 0.0)),
            step3_ms=float(perf.get("step_3_ms", 0.0)),
            total_ms=float(perf.get("total_ms", 0.0)),
            max_rss_kb=float(perf.get("max_rss_kb", 0.0)),
            global_scenes_counts=scenes,
            raw_json_path=str(target_file),
        )


def extract_dynamics_counts(payload: Dict[str, Any]) -> Dict[str, int]:
    """Extract solver counts from the full dynamics JSON emitted by scientific_benchmarking."""
    pipeline = payload.get("pipeline_execution")
    if not isinstance(pipeline, dict):
        raise ValueError("Dynamics JSON has no pipeline_execution object.")

    local_entries = pipeline.get("step_1_local_attractors")
    pair_entries = pipeline.get("step_2_compatible_pairs")
    global_fields = pipeline.get("step_3_global_fields")
    if not isinstance(local_entries, list):
        raise ValueError("Dynamics JSON has no step_1_local_attractors list.")
    if not isinstance(pair_entries, list):
        raise ValueError("Dynamics JSON has no step_2_compatible_pairs list.")
    if not isinstance(global_fields, dict):
        raise ValueError("Dynamics JSON has no step_3_global_fields object.")

    fields = global_fields.get("attractor_fields")
    if not isinstance(fields, list):
        raise ValueError("Dynamics JSON has no step_3_global_fields.attractor_fields list.")

    local_attractors = sum(
        len(entry.get("attractors", []))
        for entry in local_entries
        if isinstance(entry, dict)
    )
    compatible_pairs = sum(
        1
        for entry in pair_entries
        if isinstance(entry, dict) and entry.get("is_compatible") is True
    )
    return {
        "local_attractors": local_attractors,
        "compatible_pairs": compatible_pairs,
        "attractor_fields": len(fields),
    }


def write_results_csv(results: Iterable[SolverResult], csv_path: Path) -> Path:
    """Persist SolverResult rows into a standardized experiment CSV."""
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "sample_id",
        "status",
        "v_topology",
        "n_networks",
        "n_var_network",
        "n_edges",
        "n_local_attractors",
        "n_pair_attractors",
        "n_attractor_fields",
        "active_global_scenes",
        "step1_ms",
        "step2_ms",
        "step3_ms",
        "total_ms",
        "max_rss_kb",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in results:
            writer.writerow(
                {
                    "sample_id": r.sample_id,
                    "status": r.status,
                    "v_topology": r.v_topology,
                    "n_networks": r.n_networks,
                    "n_var_network": r.n_vars,
                    "n_edges": r.n_edges,
                    "n_local_attractors": r.local_attractors,
                    "n_pair_attractors": r.compatible_pairs,
                    "n_attractor_fields": r.attractor_fields,
                    "active_global_scenes": r.active_global_scenes,
                    "step1_ms": f"{r.step1_ms:.4f}",
                    "step2_ms": f"{r.step2_ms:.4f}",
                    "step3_ms": f"{r.step3_ms:.4f}",
                    "total_ms": f"{r.total_ms:.4f}",
                    "max_rss_kb": f"{r.max_rss_kb:.1f}",
                }
            )
    return csv_path


def run_generated_batch(
    networks: Sequence[Tuple[int, Dict[str, Any]]],
    output_dir: Path,
    runner: Optional[CbnSolverRunner] = None,
    summary_only: bool = True,
    halt_on_oom: bool = True,
    timeout_sec: Optional[float] = None,
    keep_topologies: bool = True,
) -> List[SolverResult]:
    """Save generated network JSONs and solve each with `scmbn-core`."""
    output_dir = Path(output_dir)
    topo_dir = output_dir / "topologies"
    solve_dir = output_dir / "solver_outputs"
    topo_dir.mkdir(parents=True, exist_ok=True)
    solve_dir.mkdir(parents=True, exist_ok=True)

    solver = runner or CbnSolverRunner()
    results: List[SolverResult] = []
    for sample_id, net_json in networks:
        topo_path = topo_dir / f"network_{sample_id:04d}.json"
        save_network_json(net_json, topo_path)
        sample_out = solve_dir / f"sample_{sample_id:04d}"
        res = solver.run_network_json(
            network_json_path=topo_path,
            output_dir=sample_out,
            sample_id=sample_id,
            summary_only=summary_only,
            timeout_sec=timeout_sec,
        )
        results.append(res)
        if not keep_topologies and topo_path.exists():
            topo_path.unlink()
        if halt_on_oom and res.status == "OOM":
            break

    write_results_csv(results, output_dir / "metrics.csv")
    return results
