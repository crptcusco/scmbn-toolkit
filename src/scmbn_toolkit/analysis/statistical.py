"""General grouped statistical analysis utilities."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from .attractor_metrics import fit_scaling_law, summarize_descriptive
from .reporting import generate_statistical_report_pdf


def analyze_statistical_data(
    rows: Sequence[Mapping[str, Any]],
    *,
    group_key: str,
    metrics: Sequence[str],
    pdf_output_path: Path | None = None,
) -> dict[str, Any]:
    """Analyze numeric metrics by group and optionally save a PDF report."""
    if not rows:
        raise ValueError("At least one row is required.")
    if not metrics:
        raise ValueError("At least one metric is required.")

    grouped: dict[Any, list[Mapping[str, Any]]] = {}
    for row in rows:
        if group_key not in row:
            raise KeyError(f"Missing grouping key: {group_key}")
        grouped.setdefault(row[group_key], []).append(row)

    try:
        group_values = sorted(grouped)
    except TypeError:
        group_values = list(grouped)

    by_group: dict[str, dict[str, Any]] = {}
    scaling: dict[str, Any] = {}
    for group_value in group_values:
        group = grouped[group_value]
        by_group[str(group_value)] = {
            metric: summarize_descriptive(float(row[metric]) for row in group)
            for metric in metrics
        }

    overall = {
        metric: summarize_descriptive(float(row[metric]) for row in rows)
        for metric in metrics
    }

    for metric in metrics:
        means = [
            sum(float(row[metric]) for row in grouped[group_value])
            / len(grouped[group_value])
            for group_value in group_values
        ]
        positive_pairs = []
        for group_value, mean in zip(group_values, means):
            try:
                x = float(group_value)
            except (TypeError, ValueError):
                continue
            if x > 0 and mean > 0:
                positive_pairs.append((x, mean))

        if len(positive_pairs) >= 2:
            fit = fit_scaling_law(
                [pair[0] for pair in positive_pairs],
                [pair[1] for pair in positive_pairs],
            )
            scaling[metric] = asdict(fit)

    if pdf_output_path is not None:
        generate_statistical_report_pdf(
            rows,
            group_key=group_key,
            metrics=metrics,
            output_path=pdf_output_path,
        )

    return {
        "n_rows": len(rows),
        "n_groups": len(grouped),
        "group_values": group_values,
        "overall": overall,
        "by_group": by_group,
        "scaling": scaling,
    }
