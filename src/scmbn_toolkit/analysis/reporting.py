"""Publication-grade LaTeX table builders and optional Matplotlib visualizers."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Sequence

from .powerlaw import ModelComparison, PowerLawFit, compute_ccdf, logarithmic_bins


def format_latex_table(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    caption: str,
    label: str,
) -> str:
    """Build a clean academic LaTeX table without requiring pandas."""
    col_spec = "l" + "r" * (len(headers) - 1)
    lines = [
        r"\begin{table}[htbp]",
        r"\centering",
        f"\\caption{{{caption}}}",
        f"\\label{{{label}}}",
        f"\\begin{{tabular}}{{{col_spec}}}",
        r"\hline",
        " & ".join(f"\\textbf{{{h}}}" for h in headers) + r" \\ \hline",
    ]
    for row in rows:
        lines.append(" & ".join(str(cell) for cell in row) + r" \\")
    lines.extend([r"\hline", r"\end{tabular}", r"\end{table}"])
    return "\n".join(lines) + "\n"


def powerlaw_results_to_latex(
    entries: Sequence[Dict[str, Any]],
    caption: str = "Empirical power-law MLE parameters and goodness-of-fit across experiments.",
    label: str = "tab:powerlaw_summary",
) -> str:
    """Format PowerLawFit + ModelComparison summaries into a journal-ready LaTeX table."""
    headers = [
        "Experiment",
        r"$N_{\text{tail}}$",
        r"$x_{\min}$",
        r"$\hat{\alpha} \pm \text{SE}$",
        r"$D_{\text{KS}}$",
        r"$p_{\text{boot}}$",
        "vs. Alt.",
    ]
    rows: List[List[str]] = []
    for e in entries:
        fit: PowerLawFit = e["fit"]
        comps: Sequence[ModelComparison] = e.get("comparisons", [])
        alt_str = ", ".join(f"{c.alternative}:{c.preferred}" for c in comps) if comps else "--"
        p_str = f"{fit.p_value:.3f}" if fit.p_value is not None else "--"
        rows.append(
            [
                str(e["name"]),
                str(fit.n_tail),
                str(fit.xmin),
                f"${fit.alpha:.3f} \\pm {fit.alpha_std_err:.3f}$",
                f"{fit.ks_distance:.4f}",
                p_str,
                alt_str,
            ]
        )
    return format_latex_table(headers, rows, caption=caption, label=label)


def plot_powerlaw_ccdf(
    data: Sequence[int],
    fit: PowerLawFit,
    title: str,
    output_path: Path,
) -> bool:
    """Save a log-log CCDF plot with fitted power-law tail if matplotlib is installed."""
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        return False

    xs, ys = compute_ccdf(data)
    if not xs:
        return False

    fig, ax = plt.subplots(figsize=(7.5, 5.2))
    ax.loglog(xs, ys, "o", markersize=4, alpha=0.7, label="Empirical CCDF $P(X \\geq x)$")

    tail_xs = [x for x in xs if x >= fit.xmin]
    if tail_xs:
        p_xmin = ys[xs.index(tail_xs[0])]
        model_ys = [p_xmin * ((x / fit.xmin) ** (1.0 - fit.alpha)) for x in tail_xs]
        ax.loglog(
            tail_xs,
            model_ys,
            "--",
            linewidth=2.0,
            color="#d62728",
            label=f"MLE Fit ($\\hat{{\\alpha}}={fit.alpha:.2f}$, $x_{{\\min}}={fit.xmin}$)",
        )

    bx, by = logarithmic_bins(data)
    if bx:
        ax.loglog(bx, by, "s", markersize=4, alpha=0.5, color="#2ca02c", label="Log-binned PMF")

    ax.set_title(title)
    ax.set_xlabel("Stable Attractor Fields ($x$)")
    ax.set_ylabel("CCDF $P(X \\geq x)$")
    ax.grid(True, which="both", linestyle="--", alpha=0.35)
    ax.legend()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(output_path, dpi=200)
    plt.close(fig)
    return True
