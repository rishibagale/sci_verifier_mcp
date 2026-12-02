"""Multi-step derivation chain and hidden-assumption drift auditor."""

from typing import Any

import sympy

from sci_verifier_mcp.core.schemas import VerificationResult, VerificationStatus
from sci_verifier_mcp.equations.equivalence import check_equation_equivalence
from sci_verifier_mcp.equations.parser import parse_math_expression


def _extract_domain_constraints(expr: sympy.Expr) -> list[str]:
    """Extract implicit denominator, logarithm, and radical domain conditions from an expression."""
    constraints: list[str] = []
    try:
        _, denom = sympy.fraction(sympy.together(expr))
        if denom != 1 and not denom.is_number:
            constraints.append(f"nonzero_denom({denom})")
    except Exception:
        pass

    for log_node in expr.atoms(sympy.log):
        if log_node.args:
            constraints.append(f"positive_log_arg({log_node.args[0]})")

    for pow_node in expr.atoms(sympy.Pow):
        base, exp = pow_node.args
        if exp.is_Rational and exp.q % 2 == 0 and not base.is_positive:
            constraints.append(f"nonneg_even_root({base})")
        if exp.is_number and getattr(exp, "is_negative", False) and not base.is_number:
            constraints.append(f"nonzero_base({base})")

    return sorted(set(constraints))


def audit_derivation_chain(
    steps: list[dict[str, Any]],
    assumptions: dict[str, Any] | None = None,
    format: str = "latex",
) -> VerificationResult:
    """Audit a multi-step mathematical/physical derivation for algebraic errors and domain drift."""
    if not steps:
        return VerificationResult(
            status=VerificationStatus.ERROR,
            summary="Provide at least one derivation step in 'steps'.",
            details={},
        )

    step_reports: list[dict[str, Any]] = []
    first_failing_idx: int | None = None
    domain_history: set[str] = set()
    domain_drift_warnings: list[str] = []
    prev_rhs_str: str | None = None

    for idx, step in enumerate(steps):
        lhs = str(step.get("lhs", "")).strip()
        rhs = str(step.get("rhs", "")).strip()
        op = str(step.get("operation", "simplify")).strip().lower()
        var_name = step.get("var")
        substitutions = step.get("substitutions")
        condition = step.get("condition")

        if not lhs or not rhs:
            report_err = {
                "step_index": idx,
                "operation": op,
                "status": "error",
                "summary": "Step must include non-empty 'lhs' and 'rhs'.",
                "tainted_by_prior_error": first_failing_idx is not None,
            }
            step_reports.append(report_err)
            if first_failing_idx is None:
                first_failing_idx = idx
            continue

        # Check chain continuity if previous step had a RHS and caller didn't explicitly start a new branch
        chain_continuity = True
        if prev_rhs_str is not None and op in ("simplify", "identity") and step.get("chained", True):
            cont_res = check_equation_equivalence(prev_rhs_str, lhs, format=format, assumptions=assumptions)
            chain_continuity = cont_res.status == VerificationStatus.VERIFIED

        # Evaluate step transition
        if op in ("simplify", "identity"):
            step_res = check_equation_equivalence(lhs, rhs, format=format, assumptions=assumptions)
        elif op == "differentiate":
            lhs_expr, lhs_err = parse_math_expression(lhs, format=format, assumptions=assumptions)
            rhs_expr, rhs_err = parse_math_expression(rhs, format=format, assumptions=assumptions)
            if lhs_err or lhs_expr is None or rhs_err or rhs_expr is None:
                step_res = VerificationResult(
                    status=VerificationStatus.ERROR,
                    summary=f"Parse error in differentiate step: {lhs_err or rhs_err}",
                    details={},
                )
            else:
                target_var = sympy.Symbol(str(var_name)) if var_name else (
                    sorted(lhs_expr.free_symbols, key=lambda s: s.name)[0]
                    if lhs_expr.free_symbols
                    else sympy.Symbol("x")
                )
                expected_diff = sympy.diff(lhs_expr, target_var)
                step_res = check_equation_equivalence(str(expected_diff), str(rhs_expr), format="sympy", assumptions=assumptions)
        elif op == "integrate":
            lhs_expr, lhs_err = parse_math_expression(lhs, format=format, assumptions=assumptions)
            rhs_expr, rhs_err = parse_math_expression(rhs, format=format, assumptions=assumptions)
            if lhs_err or lhs_expr is None or rhs_err or rhs_expr is None:
                step_res = VerificationResult(
                    status=VerificationStatus.ERROR,
                    summary=f"Parse error in integrate step: {lhs_err or rhs_err}",
                    details={},
                )
            else:
                target_var = sympy.Symbol(str(var_name)) if var_name else (
                    sorted(lhs_expr.free_symbols, key=lambda s: s.name)[0]
                    if lhs_expr.free_symbols
                    else sympy.Symbol("x")
                )
                rhs_deriv = sympy.diff(rhs_expr, target_var)
                step_res = check_equation_equivalence(str(lhs_expr), str(rhs_deriv), format="sympy", assumptions=assumptions)
        elif op == "substitute":
            lhs_expr, lhs_err = parse_math_expression(lhs, format=format, assumptions=assumptions)
            if lhs_err or lhs_expr is None:
                step_res = VerificationResult(
                    status=VerificationStatus.ERROR,
                    summary=f"Parse error in substitute LHS: {lhs_err}",
                    details={},
                )
            else:
                subs_map: dict[sympy.Symbol, sympy.Expr] = {}
                for k, v in (substitutions or {}).items():
                    v_expr, v_err = parse_math_expression(str(v), format=format, assumptions=assumptions)
                    if v_err or v_expr is None:
                        step_res = VerificationResult(
                            status=VerificationStatus.ERROR,
                            summary=f"Invalid substitution '{k} -> {v}': {v_err}",
                            details={},
                        )
                        break
                    subs_map[sympy.Symbol(str(k))] = v_expr
                else:
                    subbed = lhs_expr.subs(subs_map)
                    step_res = check_equation_equivalence(str(subbed), rhs, format=format, assumptions=assumptions)
        else:
            step_res = check_equation_equivalence(lhs, rhs, format=format, assumptions=assumptions)

        # Track domain constraints on LHS and RHS
        lhs_parsed, _ = parse_math_expression(lhs, format=format, assumptions=assumptions)
        rhs_parsed, _ = parse_math_expression(rhs, format=format, assumptions=assumptions)
        step_constraints: list[str] = []
        if lhs_parsed is not None:
            step_constraints.extend(_extract_domain_constraints(lhs_parsed))
        if rhs_parsed is not None:
            step_constraints.extend(_extract_domain_constraints(rhs_parsed))
        step_constraint_set = set(step_constraints)

        dropped = sorted(domain_history - step_constraint_set)
        if dropped and not condition:
            domain_drift_warnings.append(
                f"Step {idx}: domain constraint(s) {dropped} disappeared without an explicit 'condition' note."
            )
        domain_history |= step_constraint_set

        step_passed = step_res.status == VerificationStatus.VERIFIED
        if not step_passed and first_failing_idx is None:
            first_failing_idx = idx

        step_reports.append({
            "step_index": idx,
            "operation": op,
            "status": step_res.status.value,
            "summary": step_res.summary,
            "chain_continuous": chain_continuity,
            "domain_constraints": sorted(step_constraint_set),
            "counterexample": step_res.details.get("counterexample"),
            "tainted_by_prior_error": first_failing_idx is not None and idx > first_failing_idx,
        })
        prev_rhs_str = rhs

    if first_failing_idx is not None:
        failing_step = step_reports[first_failing_idx]
        return VerificationResult(
            status=VerificationStatus.FAILED,
            summary=(
                f"Derivation chain failed at step {first_failing_idx} ({failing_step['operation']}): "
                f"{failing_step['summary']}"
            ),
            details={
                "total_steps": len(steps),
                "first_failing_step_index": first_failing_idx,
                "domain_drift_warnings": domain_drift_warnings,
                "step_reports": step_reports,
            },
        )

    if domain_drift_warnings:
        return VerificationResult(
            status=VerificationStatus.PARTIAL_MATCH,
            summary=(
                f"All {len(steps)} derivation step(s) match algebraically, but {len(domain_drift_warnings)} "
                f"undeclared domain/singularity constraint(s) shifted across steps."
            ),
            details={
                "total_steps": len(steps),
                "domain_drift_warnings": domain_drift_warnings,
                "step_reports": step_reports,
            },
        )

    return VerificationResult(
        status=VerificationStatus.VERIFIED,
        summary=f"All {len(steps)} derivation step(s) verified with consistent domain constraints.",
        details={
            "total_steps": len(steps),
            "domain_constraints_tracked": sorted(domain_history),
            "step_reports": step_reports,
        },
    )
