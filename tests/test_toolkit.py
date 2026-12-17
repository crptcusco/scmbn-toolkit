"""Unit tests for scmbn-toolkit (fast, self-contained, no heavy experiments)."""

from __future__ import annotations

import json
import math
from pathlib import Path
import random
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from scmbn_toolkit.analysis import (  # noqa: E402
    analyze_memory_wall,
    analyze_statistical_data,
    bootstrap_goodness_of_fit,
    compare_with_alternatives,
    compute_ccdf,
    compute_edge_equivalence_metrics,
    fit_discrete_powerlaw,
    fit_scaling_law,
    powerlaw_results_to_latex,
    summarize_global_scenes,
)
from scmbn_toolkit.coupling import build_coupling_spec  # noqa: E402
from scmbn_toolkit.generator import (  # noqa: E402
    generate_cbn_json,
    generate_incremental_edge_sequence,
    generate_incremental_node_sequence,
    save_network_json,
)
from scmbn_toolkit.reference_solver import solve_network_reference  # noqa: E402
from scmbn_toolkit.runner import extract_dynamics_counts  # noqa: E402
from scmbn_toolkit.schema import SchemaValidationError, validate_network_json  # noqa: E402
from scmbn_toolkit.topology import generate_topology  # noqa: E402


class TestTopologyAndCoupling(unittest.TestCase):
    def test_all_topologies_generate(self) -> None:
        for topo_id in (1, 2, 3, 4, 7, 8, 9, 10):
            topo = generate_topology(topo_id, n_nodes=5, seed=42)
            m = topo.metrics()
            self.assertEqual(m["n_nodes"], 5.0)
            self.assertGreaterEqual(m["n_edges"], 4.0)

    def test_coupling_specs_truth_tables(self) -> None:
        or_spec = build_coupling_spec("OR", [1, 2], signal_var=10)
        self.assertEqual(or_spec.true_table, {"00": "0", "01": "1", "10": "1", "11": "1"})

        and_spec = build_coupling_spec("AND", [1, 2], signal_var=10)
        self.assertEqual(and_spec.true_table, {"00": "0", "01": "0", "10": "0", "11": "1"})

        xor_spec = build_coupling_spec("XOR", [1, 2], signal_var=10)
        self.assertEqual(xor_spec.true_table, {"00": "0", "01": "1", "10": "1", "11": "0"})

        thr_spec = build_coupling_spec("THRESHOLD", [1, 2, 3], signal_var=10, coupling_param=2)
        self.assertEqual(thr_spec.true_table["011"], "1")
        self.assertEqual(thr_spec.true_table["001"], "0")


class TestGeneratorAndSchema(unittest.TestCase):
    def test_deterministic_generation_and_schema(self) -> None:
        net_a = generate_cbn_json(v_topology=3, n_networks=4, n_var_network=3, seed=123)
        net_b = generate_cbn_json(v_topology=3, n_networks=4, n_var_network=3, seed=123)
        self.assertEqual(net_a, net_b)
        validate_network_json(net_a)

        with tempfile.TemporaryDirectory() as tmp:
            p = save_network_json(net_a, Path(tmp) / "net.json")
            loaded = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(loaded["metadata"]["n_networks"], 4)

    def test_schema_rejects_colliding_signal_var(self) -> None:
        bad = generate_cbn_json(v_topology=4, n_networks=2, n_var_network=3, seed=1)
        bad["directed_edges"][0]["signal_var"] = 1
        with self.assertRaises(SchemaValidationError):
            validate_network_json(bad)

    def test_incremental_sequences(self) -> None:
        node_seq = generate_incremental_node_sequence(
            v_topology=4, n_min=3, n_max=5, n_var_network=3, seed=7
        )
        self.assertEqual([n for n, _ in node_seq], [3, 4, 5])
        edge_seq = generate_incremental_edge_sequence(
            v_topology=2, n_networks=4, n_edges_min=4, n_edges_max=6, n_var_network=3, seed=7
        )
        self.assertEqual([e for e, _ in edge_seq], [4, 5, 6])


class TestReferenceSolverAndMetrics(unittest.TestCase):
    def test_reference_solver_small_cycle_and_path(self) -> None:
        for topo in (3, 4):
            net = generate_cbn_json(v_topology=topo, n_networks=3, n_var_network=3, seed=11)
            res = solve_network_reference(net)
            self.assertGreater(res["local_attractors_count"], 0)
            self.assertEqual(
                sum(res["global_scenes_counts"].values()),
                res["attractor_fields_count"],
            )
            stats = summarize_global_scenes(res["global_scenes_counts"], len(net["directed_edges"]))
            self.assertGreaterEqual(stats.saturation_ratio, 0.0)
            self.assertLessEqual(stats.saturation_ratio, 1.0)

    def test_edge_equivalence_metrics(self) -> None:
        eq = compute_edge_equivalence_metrics({"00": 4, "01": 2}, {"000": 2, "001": 1, "010": 1})
        self.assertAlmostEqual(eq["field_retention_ratio"], 4.0 / 6.0)
        self.assertAlmostEqual(eq["preserved_prefix_fraction"], 1.0)

    def test_extract_dynamics_counts(self) -> None:
        payload = {
            "pipeline_execution": {
                "step_1_local_attractors": [
                    {"attractors": [{}, {}]},
                    {"attractors": [{}]},
                ],
                "step_2_compatible_pairs": [
                    {"is_compatible": True},
                    {"is_compatible": False},
                    {"is_compatible": True},
                ],
                "step_3_global_fields": {
                    "attractor_fields": [{}, {}, {}, {}],
                },
            }
        }
        self.assertEqual(
            extract_dynamics_counts(payload),
            {
                "local_attractors": 3,
                "compatible_pairs": 2,
                "attractor_fields": 4,
            },
        )


class TestPowerLawAndScalingAnalysis(unittest.TestCase):
    def test_discrete_powerlaw_recovery(self) -> None:
        rng = random.Random(42)
        true_alpha = 2.35
        xmin = 2
        samples = []
        for _ in range(800):
            u = rng.random()
            x = int(math.floor((xmin - 0.5) * ((1.0 - u) ** (-1.0 / (true_alpha - 1.0))) + 0.5))
            samples.append(max(xmin, x))

        fit = fit_discrete_powerlaw(samples, xmin=xmin)
        self.assertLess(abs(fit.alpha - true_alpha), 0.20)
        self.assertLess(fit.ks_distance, 0.06)

        p_val = bootstrap_goodness_of_fit(samples, fit, n_boot=30, seed=42)
        fit.p_value = p_val
        self.assertGreater(p_val, 0.05)

        comps = compare_with_alternatives(samples, fit)
        self.assertEqual(len(comps), 3)
        exp_comp = [c for c in comps if c.alternative == "exponential"][0]
        self.assertEqual(exp_comp.preferred, "power_law")

        xs, ys = compute_ccdf(samples)
        self.assertEqual(ys[0], 1.0)
        self.assertGreater(len(xs), 5)

        latex = powerlaw_results_to_latex([{"name": "Synth", "fit": fit, "comparisons": comps}])
        self.assertIn(r"\begin{table}", latex)

    def test_scaling_and_memory_wall(self) -> None:
        xs = [3, 4, 5, 6, 7]
        ys = [10 * (2 ** x) for x in xs]
        sfit = fit_scaling_law(xs, ys)
        self.assertEqual(sfit.best_regime, "exponential")
        self.assertGreater(sfit.exponential_r2, 0.99)

        mem = analyze_memory_wall(
            n_values=[6, 7, 8, 9, 10],
            max_rss_kb=[1e5, 3.8e5, 1.4e6, 5.3e6, 2.0e7],
            target_ns=[11, 12],
            ram_budget_gb=64.0,
        )
        self.assertGreater(mem["fitted_step_growth_factor"], 3.0)
        self.assertEqual(len(mem["projections"]), 2)

    def test_general_statistical_analysis_and_pdf(self) -> None:
        rows = [
            {"group": 2, "metric": 4.0},
            {"group": 2, "metric": 6.0},
            {"group": 4, "metric": 16.0},
            {"group": 4, "metric": 20.0},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "report.pdf"
            report = analyze_statistical_data(
                rows,
                group_key="group",
                metrics=["metric"],
                pdf_output_path=output,
            )
            self.assertEqual(report["n_rows"], 4)
            self.assertEqual(report["n_groups"], 2)
            self.assertEqual(report["by_group"]["2"]["metric"]["count"], 2.0)
            self.assertEqual(report["scaling"]["metric"]["best_regime"], "power_law")
            self.assertEqual(output.read_bytes()[:4], b"%PDF")


if __name__ == "__main__":
    unittest.main()
