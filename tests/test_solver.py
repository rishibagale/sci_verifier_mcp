"""Unit tests for safe symbolic solving (SymPy) and SMT constraint satisfaction/optimization (Z3)."""

from sci_verifier_mcp.core.schemas import VerificationStatus
from sci_verifier_mcp.equations.smt import solve_smt_constraints
from sci_verifier_mcp.equations.solver import solve_symbolic_math


def test_solve_algebraic_single_real():
    res = solve_symbolic_math("solve", "x**2 - 5*x + 6 = 0", variables=["x"], domain="real")
    assert res.status == VerificationStatus.VERIFIED
    assert "2" in res.details["solution"]
    assert "3" in res.details["solution"]


def test_solve_linear_system():
    res = solve_symbolic_math("system", ["x + y = 5", "x - y = 1"], variables=["x", "y"])
    assert res.status == VerificationStatus.VERIFIED
    sols = res.details["solutions"]
    assert sols == [{"x": "3", "y": "2"}]


def test_solve_ode():
    res = solve_symbolic_math("ode", "y'(x) - 2*y(x) = 0", variables=["x", "y"])
    assert res.status == VerificationStatus.VERIFIED
    assert "exp(2*x)" in res.details["solution"]


def test_solve_calculus_and_series():
    int_res = solve_symbolic_math("integrate", "3*x**2", variables=["x"])
    assert int_res.status == VerificationStatus.VERIFIED
    assert int_res.details["result"] == "x**3"

    diff_res = solve_symbolic_math("differentiate", "sin(x**2)", variables=["x"], order=1)
    assert diff_res.status == VerificationStatus.VERIFIED
    assert "2*x*cos(x**2)" in diff_res.details["result"]

    ser_res = solve_symbolic_math("series", "exp(x)", variables=["x"], order=4, point=0)
    assert ser_res.status == VerificationStatus.VERIFIED
    assert "x**3/6" in ser_res.details["result"]


def test_solve_rejects_unsafe_ast():
    res = solve_symbolic_math("solve", "__import__('os').system('echo pwned')")
    assert res.status == VerificationStatus.ERROR
    assert "Security" in res.summary or "Failed to parse" in res.summary


def test_solve_smt_constraints_satisfiable_and_optimize():
    constraints = [
        {"op": ">=", "left": "x", "right": 1},
        {"op": ">=", "left": "y", "right": 2},
        {"op": "<=", "left": "x + y", "right": 10},
    ]
    res = solve_smt_constraints(
        constraints=constraints,
        variables={"x": "int", "y": "int"},
        objective={"sense": "minimize", "expr": "2*x + y"},
    )
    assert res.status == VerificationStatus.VERIFIED
    assert res.details["model"] == {"x": "1", "y": "2"}
    assert res.details["objective_value"] == "4"


def test_solve_smt_constraints_unsat():
    constraints = [
        {"op": ">", "left": "x", "right": 5},
        {"op": "<", "left": "x", "right": 2},
    ]
    res = solve_smt_constraints(constraints=constraints, variables={"x": "real"})
    assert res.status == VerificationStatus.FAILED
    assert "unsatisfiable" in res.summary.lower()
