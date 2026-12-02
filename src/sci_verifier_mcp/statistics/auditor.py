"""Statistical consistency, GRIM, multiple-testing, metric verification, and AST ML data-leakage auditing."""

import ast
import math
from typing import Any

from sci_verifier_mcp.core.schemas import VerificationResult, VerificationStatus

PREPROCESSING_CALLS = {
    "StandardScaler",
    "MinMaxScaler",
    "RobustScaler",
    "MaxAbsScaler",
    "Normalizer",
    "PCA",
    "SelectKBest",
    "SelectFromModel",
    "RFE",
    "SimpleImputer",
    "KNNImputer",
    "TfidfVectorizer",
    "CountVectorizer",
}


def _compute_p_value(test_type: str, stat: float, df: float | None, df2: float | None) -> float:
    """Compute exact two-sided p-value using scipy.stats (with pure-Python normal fallback for z)."""
    t = test_type.strip().lower()
    try:
        from scipy import stats

        if t == "z":
            return float(2.0 * (1.0 - stats.norm.cdf(abs(stat))))
        if t == "t":
            if df is None or df <= 0:
                raise ValueError("t-test requires positive 'df'.")
            return float(2.0 * (1.0 - stats.t.cdf(abs(stat), df=df)))
        if t == "chi2":
            if df is None or df <= 0:
                raise ValueError("chi2 test requires positive 'df'.")
            return float(1.0 - stats.chi2.cdf(stat, df=df))
        if t == "f":
            if df is None or df2 is None or df <= 0 or df2 <= 0:
                raise ValueError("F-test requires positive 'df' (df1) and 'df2'.")
            return float(1.0 - stats.f.cdf(stat, dfn=df, dfd=df2))
        raise ValueError(f"Unsupported test_type '{test_type}'. Use 't', 'f', 'chi2', or 'z'.")
    except ImportError as exc:
        if t == "z":
            return float(math.erfc(abs(stat) / math.sqrt(2.0)))
        raise ValueError("scipy is required for non-z statistical distribution checks.") from exc


def _check_grim(n: int, mean: float, decimals: int = 2) -> dict[str, Any]:
    """GRIM (Granularity-Related Inconsistency of Means) check for integer sample sizes."""
    if n <= 0:
        raise ValueError("Sample size 'n' must be a positive integer.")
    granularity = 1.0 / n
    nearest_int_sum = round(mean * n)
    reconstructed_mean = nearest_int_sum / n
    half_ulp = 0.5 * (10.0 ** (-decimals))
    consistent = abs(reconstructed_mean - mean) <= half_ulp + 1e-12
    return {
        "n": n,
        "reported_mean": mean,
        "decimals": decimals,
        "nearest_valid_mean": round(reconstructed_mean, decimals + 2),
        "granularity": round(granularity, 6),
        "consistent": consistent,
    }


def _benjamini_hochberg(p_values: list[float]) -> list[float]:
    """Compute Benjamini-Hochberg FDR adjusted p-values."""
    m = len(p_values)
    indexed = sorted(enumerate(p_values), key=lambda x: x[1])
    adjusted = [0.0] * m
    running_min = 1.0
    for rank_idx in range(m - 1, -1, -1):
        orig_idx, p = indexed[rank_idx]
        rank = rank_idx + 1
        val = min(running_min, p * m / rank)
        running_min = val
        adjusted[orig_idx] = min(1.0, val)
    return adjusted


def _audit_ml_pipeline_ast(code: str) -> list[dict[str, Any]]:
    """Statically inspect Python ML code AST for preprocessing data leakage and seed omissions."""
    tree = ast.parse(code)
    findings: list[dict[str, Any]] = []

    split_lines: list[int] = []
    preproc_vars: set[str] = set()

    # Pass 1: locate train_test_split lines and preprocessor assignments
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn_name = node.func.id if isinstance(node.func, ast.Name) else (
                node.func.attr if isinstance(node.func, ast.Attribute) else ""
            )
            if fn_name == "train_test_split":
                split_lines.append(node.lineno)
                has_seed = any(kw.arg == "random_state" for kw in node.keywords)
                if not has_seed:
                    findings.append({
                        "line": node.lineno,
                        "severity": "warning",
                        "issue": "reproducibility_missing_seed",
                        "message": "train_test_split() called without 'random_state' (non-reproducible split).",
                    })
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            cls_name = node.value.func.id if isinstance(node.value.func, ast.Name) else (
                node.value.func.attr if isinstance(node.value.func, ast.Attribute) else ""
            )
            if cls_name in PREPROCESSING_CALLS:
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name):
                        preproc_vars.add(tgt.id)

    first_split_line = min(split_lines) if split_lines else None

    # Pass 2: detect .fit() / .fit_transform() before split or on test data
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            method = node.func.attr
            if method in ("fit", "fit_transform"):
                caller = node.func.value.id if isinstance(node.func.value, ast.Name) else ""
                is_preproc = caller in preproc_vars or (
                    isinstance(node.func.value, ast.Call)
                    and isinstance(node.func.value.func, ast.Name)
                    and node.func.value.func.id in PREPROCESSING_CALLS
                )

                # Check if fitted on test variable
                arg_names = [a.id for a in node.args if isinstance(a, ast.Name)]
                if any("test" in a.lower() for a in arg_names):
                    findings.append({
                        "line": node.lineno,
                        "severity": "critical",
                        "issue": "fit_on_test_data",
                        "message": f".{method}() called directly on test variable ({arg_names}).",
                    })
                elif first_split_line is not None and node.lineno < first_split_line and is_preproc:
                    findings.append({
                        "line": node.lineno,
                        "severity": "critical",
                        "issue": "pre_split_preprocessing_leakage",
                        "message": (
                            f"Preprocessor '{caller or 'inline'}' calls .{method}() on line {node.lineno} "
                            f"before train_test_split() on line {first_split_line}."
                        ),
                    })

    return findings


def audit_statistical_and_ml_claims(
    reported_stats: dict[str, Any] | None = None,
    confusion_matrix: dict[str, int] | None = None,
    claimed_metrics: dict[str, float] | None = None,
    python_pipeline_code: str | None = None,
    train_ids: list[str] | None = None,
    test_ids: list[str] | None = None,
) -> VerificationResult:
    """Audit statistical self-consistency, confusion-matrix metrics, and ML pipeline data leakage."""
    if not any([reported_stats, confusion_matrix, python_pipeline_code, train_ids is not None]):
        return VerificationResult(
            status=VerificationStatus.ERROR,
            summary="Provide at least one of: 'reported_stats', 'confusion_matrix', 'python_pipeline_code', or 'train_ids'/'test_ids'.",
            details={},
        )

    failures: list[str] = []
    warnings: list[str] = []
    details: dict[str, Any] = {}

    # 1. Statistical Self-Consistency
    if reported_stats:
        stat_report: dict[str, Any] = {}
        if "test_type" in reported_stats and "statistic" in reported_stats:
            try:
                computed_p = _compute_p_value(
                    str(reported_stats["test_type"]),
                    float(reported_stats["statistic"]),
                    float(reported_stats["df"]) if "df" in reported_stats else None,
                    float(reported_stats["df2"]) if "df2" in reported_stats else None,
                )
                reported_p = float(reported_stats["reported_p"]) if "reported_p" in reported_stats else None
                stat_report["p_value_check"] = {"computed_p": round(computed_p, 6), "reported_p": reported_p}
                if reported_p is not None:
                    diff = abs(computed_p - reported_p)
                    threshold_flip = (computed_p < 0.05) != (reported_p < 0.05)
                    stat_report["p_value_check"]["abs_diff"] = round(diff, 6)
                    stat_report["p_value_check"]["significance_flip_at_0_05"] = threshold_flip
                    if diff > 0.01 or threshold_flip:
                        failures.append(
                            f"Reported p={reported_p} contradicts computed p={computed_p:.5f} "
                            f"for {reported_stats['test_type']}={reported_stats['statistic']}."
                        )
            except Exception as e:
                failures.append(f"Statistical distribution check error: {e}")

        if "n" in reported_stats and "mean" in reported_stats:
            try:
                grim = _check_grim(
                    int(reported_stats["n"]),
                    float(reported_stats["mean"]),
                    int(reported_stats.get("decimals", 2)),
                )
                stat_report["grim_check"] = grim
                if not grim["consistent"]:
                    failures.append(
                        f"GRIM impossibility: mean {grim['reported_mean']} cannot arise from integer N={grim['n']}."
                    )
            except Exception as e:
                failures.append(f"GRIM check error: {e}")

        if "p_values" in reported_stats:
            p_vals = [float(p) for p in reported_stats["p_values"]]
            alpha = float(reported_stats.get("alpha", 0.05))
            bonf_alpha = alpha / max(len(p_vals), 1)
            bh_adj = _benjamini_hochberg(p_vals)
            raw_sig = [i for i, p in enumerate(p_vals) if p < alpha]
            bh_sig = [i for i, p in enumerate(bh_adj) if p < alpha]
            stat_report["multiple_testing"] = {
                "alpha": alpha,
                "num_tests": len(p_vals),
                "bonferroni_threshold": bonf_alpha,
                "bh_fdr_adjusted_p": [round(x, 6) for x in bh_adj],
                "raw_significant_indices": raw_sig,
                "fdr_significant_indices": bh_sig,
            }
            if len(raw_sig) > len(bh_sig):
                warnings.append(
                    f"Multiple-testing inflation: {len(raw_sig)} p-value(s) < {alpha} before correction, "
                    f"but only {len(bh_sig)} survive Benjamini-Hochberg FDR."
                )

        details["statistical_checks"] = stat_report

    # 2. Confusion Matrix & ML Metric Consistency
    if confusion_matrix:
        tp = int(confusion_matrix.get("tp", 0))
        fp = int(confusion_matrix.get("fp", 0))
        tn = int(confusion_matrix.get("tn", 0))
        fn = int(confusion_matrix.get("fn", 0))
        total = tp + fp + tn + fn
        if total <= 0:
            failures.append("Confusion matrix total count must be > 0.")
        else:
            acc = (tp + tn) / total
            prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
            rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
            f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
            spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
            computed_metrics = {
                "accuracy": round(acc, 6),
                "precision": round(prec, 6),
                "recall": round(rec, 6),
                "f1": round(f1, 6),
                "specificity": round(spec, 6),
            }
            mismatches: dict[str, Any] = {}
            for k, claimed_v in (claimed_metrics or {}).items():
                kl = k.strip().lower()
                if kl in computed_metrics and abs(computed_metrics[kl] - float(claimed_v)) > 0.01:
                    mismatches[kl] = {"claimed": float(claimed_v), "computed": computed_metrics[kl]}
            details["confusion_matrix_audit"] = {
                "computed_metrics": computed_metrics,
                "mismatches": mismatches,
            }
            if mismatches:
                failures.append(f"Claimed metrics contradict confusion matrix: {mismatches}")

    # 3. AST-Based ML Pipeline Data-Leakage Audit
    if python_pipeline_code:
        try:
            ast_findings = _audit_ml_pipeline_ast(python_pipeline_code)
            details["ml_pipeline_ast_audit"] = ast_findings
            for f in ast_findings:
                if f["severity"] == "critical":
                    failures.append(f"Line {f['line']}: {f['message']}")
                else:
                    warnings.append(f"Line {f['line']}: {f['message']}")
        except SyntaxError as e:
            return VerificationResult(
                status=VerificationStatus.ERROR,
                summary=f"Syntax error in python_pipeline_code: {e}",
                details={"error": str(e)},
            )

    # 4. Train/Test ID Overlap Check
    if train_ids is not None and test_ids is not None:
        overlap = sorted(set(train_ids) & set(test_ids))
        details["split_overlap_check"] = {
            "train_count": len(train_ids),
            "test_count": len(test_ids),
            "overlap_count": len(overlap),
            "overlapping_ids_sample": overlap[:10],
        }
        if overlap:
            failures.append(f"Direct train/test split leakage: {len(overlap)} overlapping ID(s) found.")

    if failures:
        return VerificationResult(
            status=VerificationStatus.FAILED,
            summary=f"Statistical/ML audit flagged {len(failures)} critical flaw(s): {failures[0]}",
            details={"failures": failures, "warnings": warnings, **details},
        )

    if warnings:
        return VerificationResult(
            status=VerificationStatus.PARTIAL_MATCH,
            summary=f"No fatal contradictions, but {len(warnings)} methodological warning(s) flagged.",
            details={"warnings": warnings, **details},
        )

    return VerificationResult(
        status=VerificationStatus.VERIFIED,
        summary="Statistical metrics, confusion matrix, and ML split checks passed.",
        details=details,
    )
