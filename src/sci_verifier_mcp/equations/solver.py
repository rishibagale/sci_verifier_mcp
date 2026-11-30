"""Safe bounded symbolic solver for algebraic equations, systems, ODEs, calculus, and series."""

from typing import Any

import sympy

from sci_verifier_mcp.core import config
from sci_verifier_mcp.core.schemas import VerificationResult, VerificationStatus
from sci_verifier_mcp.core.security import ExecutionTimeoutError, run_with_timeout
from sci_verifier_mcp.equations.differential import _safe_parse_ode_expr
from sci_verifier_mcp.equations.parser import parse_math_expression


def _split_equation(expr_str: str, assumptions: dict[str, Any] | None) -> tuple[sympy.Expr | None, str | None]:
    """Parse either 'LHS = RHS' into LHS - RHS or a standalone expression."""
    if "=" in expr_str:
        parts = expr_str.split("=")
        if len(parts) != 2:
            return None, f"Expected at most one '=' in equation '{expr_str}'."
        lhs_expr, lhs_err = parse_math_expression(parts[0], format="sympy", assumptions=assumptions)
        if lhs_err or lhs_expr is None:
            return None, lhs_err
        rhs_expr, rhs_err = parse_math_expression(parts[1], format="sympy", assumptions=assumptions)
        if rhs_err or rhs_expr is None:
            return None, rhs_err
        return lhs_expr - rhs_expr, None
    return parse_math_expression(expr_str, format="sympy", assumptions=assumptions)


def solve_symbolic_math(
    task: str,
    expression: str | list[str],
    variables: list[str] | None = None,
    domain: str = "complex",
    assumptions: dict[str, Any] | None = None,
    order: int | None = None,
    point: float | str = 0,
    timeout_seconds: float = config.DEFAULT_SYMBOLIC_TIMEOUT,
) -> VerificationResult:
    """Solve algebraic equations/systems, ODEs, integrals, derivatives, or series safely with SymPy."""
    mode = task.strip().lower()
    supported = {"solve", "system", "ode", "integrate", "differentiate", "diff", "series", "taylor"}
    if mode not in supported:
        return VerificationResult(
            status=VerificationStatus.ERROR,
            summary=f"Unsupported symbolic solver task '{task}'. Supported: {sorted(supported)}.",
            details={"task": task},
        )

    expr_list = [expression] if isinstance(expression, str) else list(expression)
    if not expr_list or any(not str(e).strip() for e in expr_list):
        return VerificationResult(
            status=VerificationStatus.ERROR,
            summary="Empty expression provided to symbolic solver.",
            details={},
        )

    try:
        if mode == "ode":
            indep = variables[0] if variables else "x"
            dep = variables[1] if (variables and len(variables) > 1) else "y"
            eq_str = expr_list[0].strip()
            if "=" in eq_str:
                lhs_s, rhs_s = eq_str.split("=", 1)
                ode_lhs = _safe_parse_ode_expr(lhs_s, dep, [indep])
                ode_rhs = _safe_parse_ode_expr(rhs_s, dep, [indep])
                ode_eq = sympy.Eq(ode_lhs, ode_rhs)
            else:
                ode_eq = sympy.Eq(_safe_parse_ode_expr(eq_str, dep, [indep]), 0)

            dep_func = sympy.Function(dep)(sympy.Symbol(indep))
            sol = run_with_timeout(
                lambda: sympy.dsolve(ode_eq, dep_func),
                timeout_seconds=timeout_seconds,
            )
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                summary=f"Solved ODE for {dep}({indep}): {sol}",
                details={
                    "task": "ode",
                    "equation": str(ode_eq),
                    "solution": str(sol),
                    "latex": sympy.latex(sol),
                },
            )

        # Parse algebraic / calculus expressions safely
        parsed_eqs: list[sympy.Expr] = []
        for raw_expr in expr_list:
            parsed, err = _split_equation(str(raw_expr), assumptions)
            if err or parsed is None:
                return VerificationResult(
                    status=VerificationStatus.ERROR,
                    summary=f"Failed to parse expression '{raw_expr}': {err}",
                    details={"error": err, "expression": raw_expr},
                )
            parsed_eqs.append(parsed)

        all_free = sorted({s for ex in parsed_eqs for s in ex.free_symbols}, key=lambda s: s.name)
        target_syms = (
            [next((s for s in all_free if s.name == v), sympy.Symbol(v)) for v in variables]
            if variables
            else all_free
        )

        if mode in ("solve", "system"):
            if not target_syms:
                return VerificationResult(
                    status=VerificationStatus.ERROR,
                    summary="No free variables found to solve for.",
                    details={"expressions": [str(e) for e in parsed_eqs]},
                )

            if len(parsed_eqs) == 1 and len(target_syms) == 1:
                sym_domain = sympy.S.Reals if domain.lower() == "real" else sympy.S.Complexes
                sol_set = run_with_timeout(
                    lambda: sympy.solveset(parsed_eqs[0], target_syms[0], domain=sym_domain),
                    timeout_seconds=timeout_seconds,
                )
                return VerificationResult(
                    status=VerificationStatus.VERIFIED,
                    summary=f"Solved for {target_syms[0]} over {domain}: {sol_set}",
                    details={
                        "task": mode,
                        "variable": str(target_syms[0]),
                        "domain": domain,
                        "solution": str(sol_set),
                        "latex": sympy.latex(sol_set),
                    },
                )

            sols = run_with_timeout(
                lambda: sympy.solve(parsed_eqs, target_syms, dict=True),
                timeout_seconds=timeout_seconds,
            )
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                summary=f"Found {len(sols)} symbolic solution(s) for {[str(v) for v in target_syms]}.",
                details={
                    "task": mode,
                    "variables": [str(v) for v in target_syms],
                    "solutions": [{str(k): str(v) for k, v in s.items()} for s in sols],
                },
            )

        target_var = target_syms[0] if target_syms else sympy.Symbol("x")
        expr = parsed_eqs[0]

        if mode == "integrate":
            res_expr = run_with_timeout(
                lambda: sympy.integrate(expr, target_var),
                timeout_seconds=timeout_seconds,
            )
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                summary=f"Computed integral with respect to {target_var}: {res_expr}",
                details={
                    "task": "integrate",
                    "variable": str(target_var),
                    "result": str(res_expr),
                    "latex": sympy.latex(res_expr),
                },
            )

        if mode in ("differentiate", "diff"):
            deriv_order = order if order is not None else 1
            res_expr = run_with_timeout(
                lambda: sympy.diff(expr, target_var, deriv_order),
                timeout_seconds=timeout_seconds,
            )
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                summary=f"Computed derivative (order {deriv_order}) wrt {target_var}: {res_expr}",
                details={
                    "task": "differentiate",
                    "variable": str(target_var),
                    "order": deriv_order,
                    "result": str(res_expr),
                    "latex": sympy.latex(res_expr),
                },
            )

        # mode in ("series", "taylor")
        series_order = order if order is not None else 6
        pt_expr, pt_err = parse_math_expression(str(point), format="sympy", assumptions=assumptions)
        if pt_err or pt_expr is None:
            return VerificationResult(
                status=VerificationStatus.ERROR,
                summary=f"Invalid expansion point '{point}': {pt_err}",
                details={"point": point, "error": pt_err},
            )
        res_expr = run_with_timeout(
            lambda: sympy.series(expr, target_var, x0=pt_expr, n=series_order),
            timeout_seconds=timeout_seconds,
        )
        return VerificationResult(
            status=VerificationStatus.VERIFIED,
            summary=f"Series expansion around {target_var}={pt_expr} (O({target_var}^{series_order})): {res_expr}",
            details={
                "task": "series",
                "variable": str(target_var),
                "point": str(pt_expr),
                "order": series_order,
                "result": str(res_expr),
                "latex": sympy.latex(res_expr),
            },
        )

    except ExecutionTimeoutError:
        return VerificationResult(
            status=VerificationStatus.TIMEOUT,
            summary=f"Symbolic solver timed out after {timeout_seconds}s.",
            details={"task": mode, "timeout_seconds": timeout_seconds},
        )
    except Exception as e:
        return VerificationResult(
            status=VerificationStatus.ERROR,
            summary=f"Symbolic solver failed: {e}",
            details={"task": mode, "error": str(e)},
        )
