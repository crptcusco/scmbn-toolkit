"""Empirical analysis utilities for SC-MBN experiments."""

from .attractor_metrics import (
    GlobalSceneStats,
    ScalingFit,
    compute_edge_equivalence_metrics,
    fit_scaling_law,
    summarize_descriptive,
    summarize_global_scenes,
)
from .memory_wall import MemoryProjection, analyze_memory_wall
from .powerlaw import (
    ModelComparison,
    PowerLawFit,
    bootstrap_goodness_of_fit,
    compare_with_alternatives,
    compute_ccdf,
    fit_discrete_powerlaw,
    hurwitz_zeta,
    logarithmic_bins,
)
from .reporting import format_latex_table, plot_powerlaw_ccdf, powerlaw_results_to_latex
from .reporting import generate_statistical_report_pdf
from .statistical import analyze_statistical_data

__all__ = [
    "GlobalSceneStats",
    "MemoryProjection",
    "ModelComparison",
    "PowerLawFit",
    "ScalingFit",
    "analyze_memory_wall",
    "analyze_statistical_data",
    "bootstrap_goodness_of_fit",
    "compare_with_alternatives",
    "compute_ccdf",
    "compute_edge_equivalence_metrics",
    "fit_discrete_powerlaw",
    "fit_scaling_law",
    "format_latex_table",
    "generate_statistical_report_pdf",
    "hurwitz_zeta",
    "logarithmic_bins",
    "plot_powerlaw_ccdf",
    "powerlaw_results_to_latex",
    "summarize_descriptive",
    "summarize_global_scenes",
]
