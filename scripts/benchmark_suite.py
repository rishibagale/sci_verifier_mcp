"""Deterministic 40-case offline benchmark evaluating SciVerifier accuracy across 5 scientific domains.

Evaluates 20 valid ground-truth cases and 20 planted AI failure modes (sign errors, domain drift,
unit mismatches, false SMT inequalities, Lean sorry/axiom cheats, overlapping crystals, fake XRD peaks,
GRIM/p-value contradictions, ML data leakage, and fabricated/retracted citations).
"""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass
from typing import Any

import httpx
import respx

from sci_verifier_mcp.core.schemas import VerificationStatus
from sci_verifier_mcp.equations.asymptotics import check_limiting_cases
from sci_verifier_mcp.equations.derivation import audit_derivation_chain
from sci_verifier_mcp.equations.differential import verify_ode_pde_solution
from sci_verifier_mcp.equations.dimensional import check_dimensional_analysis
from sci_verifier_mcp.equations.equivalence import check_equation_equivalence
from sci_verifier_mcp.equations.invariants import verify_simulation_invariants
from sci_verifier_mcp.equations.smt import check_smt_claim
from sci_verifier_mcp.equations.solver import solve_symbolic_math
from sci_verifier_mcp.literature.citation_verifier import verify_citation_async
from sci_verifier_mcp.literature.claim_alignment import verify_claim_against_paper_async
from sci_verifier_mcp.materials.stability import check_elastic_and_phonon_stability
from sci_verifier_mcp.materials.stoichiometry import check_stoichiometry_and_valence
from sci_verifier_mcp.materials.structure import validate_crystal_structure
from sci_verifier_mcp.materials.synthesis import audit_crystal_chemistry_and_synthesis
from sci_verifier_mcp.proofs.lean_runner import verify_lean4_proof
from sci_verifier_mcp.proofs.tensor_simplifier import simplify_tensor_expr
from sci_verifier_mcp.statistics.auditor import audit_statistical_and_ml_claims

VALID_SI_CIF = """
data_Si
_cell_length_a                   5.43
_cell_length_b                   5.43
_cell_length_c                   5.43
_cell_angle_alpha                90.00
_cell_angle_beta                 90.00
_cell_angle_gamma                90.00

loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
Si1 Si 0.00000 0.00000 0.00000
Si2 Si 0.00000 0.50000 0.50000
Si3 Si 0.50000 0.00000 0.50000
Si4 Si 0.50000 0.50000 0.00000
Si5 Si 0.25000 0.25000 0.25000
Si6 Si 0.25000 0.75000 0.75000
Si7 Si 0.75000 0.25000 0.75000
Si8 Si 0.75000 0.75000 0.25000
"""

OVERLAP_CIF = """
data_broken
_cell_length_a                   4.00
_cell_length_b                   4.00
_cell_length_c                   4.00
_cell_angle_alpha                90.00
_cell_angle_beta                 90.00
_cell_angle_gamma                90.00

loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
C1 C 0.00000 0.00000 0.00000
C2 C 0.01000 0.00000 0.00000
"""

INCOMPLETE_SI_CIF = """
data_Si_incomplete
_cell_length_a                   5.43
_cell_length_b                   5.43
_cell_length_c                   5.43
_cell_angle_alpha                90.00
_cell_angle_beta                 90.00
_cell_angle_gamma                90.00

loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
Si1 Si 0.00000 0.00000 0.00000
Si2 Si 0.25000 0.25000 0.25000
"""


@dataclass
class CaseResult:
    domain: str
    name: str
    expected_fault: bool
    detected_fault: bool
    status: str
    elapsed_ms: float


def _is_fault_status(status: VerificationStatus) -> bool:
    return status in (VerificationStatus.FAILED, VerificationStatus.PARTIAL_MATCH, VerificationStatus.ERROR)


async def run_benchmark() -> dict[str, Any]:
    cases: list[tuple[str, str, bool, Any]] = [
        # 1. Math, Derivations & SMT (10 cases: 5 valid, 5 flawed)
        ("Math & Derivations", "Trig identity (LaTeX)", False, lambda: check_equation_equivalence(r"\sin^2(x) + \cos^2(x)", "1", format="latex")),
        ("Math & Derivations", "Sign error in expansion", True, lambda: check_equation_equivalence("(x - y)**2", "x**2 - 2*x*y - y**2", format="sympy")),
        ("Math & Derivations", "Multi-step derivation (valid)", False, lambda: audit_derivation_chain([
            {"lhs": "(x + 1)**2", "rhs": "x**2 + 2*x + 1", "operation": "simplify"},
            {"lhs": "x**2 + 2*x + 1", "rhs": "2*x + 2", "operation": "differentiate", "var": "x"},
        ], format="sympy")),
        ("Math & Derivations", "Mid-chain domain drift", True, lambda: audit_derivation_chain([
            {"lhs": "(x**2 - 1)/(x - 1)", "rhs": "(x - 1)*(x + 1)/(x - 1)", "operation": "simplify"},
            {"lhs": "(x - 1)*(x + 1)/(x - 1)", "rhs": "x + 1", "operation": "simplify"},
        ], format="sympy")),
        ("Math & Derivations", "Harmonic oscillator ODE + BCs", False, lambda: verify_ode_pde_solution("y''(x) + y(x) = 0", "sin(x)", boundary_conditions={"y(0)": "0", "y'(0)": "1"})),
        ("Math & Derivations", "Wrong ODE ansatz", True, lambda: verify_ode_pde_solution("y''(x) + y(x) = 0", "exp(x)")),
        ("Math & Derivations", "Z3 universal inequality", False, lambda: check_smt_claim({"op": "implies", "premise": {"op": ">", "left": "x", "right": 0}, "conclusion": {"op": ">", "left": "x + 1", "right": 1}}, {"x": "real"})),
        ("Math & Derivations", "False Z3 inequality (0<x<1)", True, lambda: check_smt_claim({"op": "implies", "premise": {"op": ">", "left": "x", "right": 0}, "conclusion": {"op": ">", "left": "x * x", "right": "x"}}, {"x": "real"})),
        ("Math & Derivations", "Asymptotic sin(x)/x -> 1", False, lambda: check_limiting_cases("sin(x)/x", {"x": "0"}, "1", format="sympy")),
        ("Math & Derivations", "Unsafe AST injection blocked", True, lambda: solve_symbolic_math("solve", "__import__('os').system('id')")),

        # 2. Physics, Units & Invariants (6 cases: 3 valid, 3 flawed)
        ("Physics & Invariants", "SI E = m*c^2", False, lambda: check_dimensional_analysis("E = m * c**2", {"E": "joule", "m": "kilogram", "c": "meter / second"})),
        ("Physics & Invariants", "Additive unit mismatch (vt + at)", True, lambda: check_dimensional_analysis("s = u * t + a * t", {"s": "meter", "u": "meter / second", "t": "second", "a": "meter / second**2"})),
        ("Physics & Invariants", "Natural units (hbar=c=1, E=m)", False, lambda: check_dimensional_analysis("E = m", {"E": "joule", "m": "kilogram"}, unit_system="natural")),
        ("Physics & Invariants", "Natural units action != energy", True, lambda: check_dimensional_analysis("S = E", {"S": "joule * second", "E": "joule"}, unit_system="natural")),
        ("Physics & Invariants", "Conserved trajectory (energy)", False, lambda: verify_simulation_invariants({"energy": [10.0, 10.0, 10.0]}, ["conservation"])),
        ("Physics & Invariants", "Energy conservation drift", True, lambda: verify_simulation_invariants({"energy": [10.0, 10.5, 11.2]}, ["conservation"])),

        # 3. Materials Science & Crystallography (10 cases: 5 valid, 5 flawed)
        ("Materials Science", "Si Diamond Fd-3m (#227) CIF", False, lambda: validate_crystal_structure(VALID_SI_CIF, format="cif", claimed_spacegroup=227)),
        ("Materials Science", "Overlapping atoms (< 0.7 A)", True, lambda: validate_crystal_structure(OVERLAP_CIF, format="cif")),
        ("Materials Science", "Space-group mismatch (#160 vs #227)", True, lambda: validate_crystal_structure(INCOMPLETE_SI_CIF, format="cif", claimed_spacegroup=227)),
        ("Materials Science", "Perovskite BaTiO3 valence", False, lambda: check_stoichiometry_and_valence("BaTiO3")),
        ("Materials Science", "Charge neutrality violation (Na2Cl)", True, lambda: check_stoichiometry_and_valence("Na2Cl")),
        ("Materials Science", "Balanced reaction (2H2 + O2 -> 2H2O)", False, lambda: check_stoichiometry_and_valence("2 H2 + O2 -> 2 H2O")),
        ("Materials Science", "Unbalanced reaction (H2 + O2 -> H2O)", True, lambda: check_stoichiometry_and_valence("H2 + O2 -> H2O")),
        ("Materials Science", "Si XRD peak (28.44 deg) + precursor", False, lambda: audit_crystal_chemistry_and_synthesis(VALID_SI_CIF, "cif", "SiO2 + 2 C -> Si + 2 CO", [28.44])),
        ("Materials Science", "Hallucinated XRD peak (12.0 deg)", True, lambda: audit_crystal_chemistry_and_synthesis(VALID_SI_CIF, "cif", claimed_xrd_peaks_two_theta=[12.0])),
        ("Materials Science", "Born-stable cubic elastic tensor", False, lambda: check_elastic_and_phonon_stability([[165.0, 64.0, 64.0, 0, 0, 0], [64.0, 165.0, 64.0, 0, 0, 0], [64.0, 64.0, 165.0, 0, 0, 0], [0, 0, 0, 79.0, 0, 0], [0, 0, 0, 0, 79.0, 0], [0, 0, 0, 0, 0, 79.0]])),

        # 4. Formal Proofs & Tensors (4 cases: 2 valid, 2 flawed)
        ("Formal Proofs & Tensors", "Lean 4 valid theorem", False, lambda: verify_lean4_proof("theorem self_id (p : Prop) : p -> p := fun hp => hp")),
        ("Formal Proofs & Tensors", "Lean 4 'sorry' cheat rejected", True, lambda: verify_lean4_proof("theorem t : True := by sorry")),
        ("Formal Proofs & Tensors", "Lean 4 undeclared 'axiom' rejected", True, lambda: verify_lean4_proof("axiom Bad : False\ntheorem t : False := Bad")),
        ("Formal Proofs & Tensors", "SymPy tensor antisym cancellation", False, lambda: simplify_tensor_expr("F_{a b} + F_{b a}", rules=["antisymmetric: F"])),

        # 5. Statistics, ML Leakage & Literature (10 cases: 5 valid, 5 flawed)
        ("Stats, ML & Literature", "Consistent z-stat, GRIM & metrics", False, lambda: audit_statistical_and_ml_claims(
            reported_stats={"test_type": "z", "statistic": 2.576, "reported_p": 0.01, "n": 10, "mean": 3.40, "decimals": 2},
            confusion_matrix={"tp": 40, "fp": 10, "tn": 40, "fn": 10},
            claimed_metrics={"accuracy": 0.80, "f1": 0.80},
        )),
        ("Stats, ML & Literature", "GRIM mean & p-value contradiction", True, lambda: audit_statistical_and_ml_claims(
            reported_stats={"test_type": "z", "statistic": 1.0, "reported_p": 0.01, "n": 10, "mean": 3.45, "decimals": 2},
        )),
        ("Stats, ML & Literature", "Clean post-split ML pipeline", False, lambda: audit_statistical_and_ml_claims(
            python_pipeline_code="from sklearn.model_selection import train_test_split\nfrom sklearn.preprocessing import StandardScaler\nX_tr, X_te = train_test_split(X, random_state=42)\nsc = StandardScaler()\nX_tr_s = sc.fit_transform(X_tr)\n",
            train_ids=["a", "b"],
            test_ids=["c", "d"],
        )),
        ("Stats, ML & Literature", "Pre-split StandardScaler AST leakage", True, lambda: audit_statistical_and_ml_claims(
            python_pipeline_code="from sklearn.model_selection import train_test_split\nfrom sklearn.preprocessing import StandardScaler\nsc = StandardScaler()\nX_s = sc.fit_transform(X)\nX_tr, X_te = train_test_split(X_s, test_size=0.2)\n",
            train_ids=["a", "b"],
            test_ids=["b", "c"],
        )),
        ("Stats, ML & Literature", "Clean confusion-matrix metrics", False, lambda: audit_statistical_and_ml_claims(
            confusion_matrix={"tp": 45, "fp": 5, "tn": 45, "fn": 5},
            claimed_metrics={"accuracy": 0.90, "precision": 0.90, "recall": 0.90, "f1": 0.90},
        )),
    ]

    results: list[CaseResult] = []
    for domain, name, expected_fault, fn in cases:
        t0 = time.perf_counter()
        res = fn()
        dt = (time.perf_counter() - t0) * 1000.0
        results.append(CaseResult(domain, name, expected_fault, _is_fault_status(res.status), res.status.value, dt))

    # Add 5 mocked Literature cases (3 valid, 2 flawed) via respx
    with respx.mock(assert_all_called=False) as router:
        router.get("https://api.crossref.org/works/10.5555/3295222.3295349").mock(
            return_value=httpx.Response(200, json={"message": {
                "title": ["Attention Is All You Need"],
                "author": [{"given": "Ashish", "family": "Vaswani"}],
                "issued": {"date-parts": [[2017, 6, 12]]},
                "DOI": "10.5555/3295222.3295349",
                "abstract": "Self-attention replaces recurrence for sequence modeling and machine translation.",
            }})
        )
        router.get("https://api.openalex.org/works/https://doi.org/10.5555/3295222.3295349").mock(
            return_value=httpx.Response(200, json={"is_retracted": False, "title": "Attention Is All You Need"})
        )
        router.get("https://api.crossref.org/works/10.1000/fake_doi_999").mock(return_value=httpx.Response(404))
        router.get("https://api.crossref.org/works/10.1038/retracted_test").mock(
            return_value=httpx.Response(200, json={"message": {
                "title": ["Retracted Room Temp Claim"],
                "author": [{"given": "A.", "family": "Smith"}],
                "issued": {"date-parts": [[2023, 1, 1]]},
                "DOI": "10.1038/retracted_test",
                "update-to": [{"type": "retraction", "label": "Retraction"}],
            }})
        )
        router.get("https://api.openalex.org/works/https://doi.org/10.1038/retracted_test").mock(
            return_value=httpx.Response(200, json={"is_retracted": True})
        )
        router.get("https://api.semanticscholar.org/graph/v1/paper/search").mock(
            return_value=httpx.Response(200, json={"data": [{
                "title": "Transformer Architecture for Sequence Modeling",
                "abstract": "Self-attention replaces recurrence for sequence modeling and machine translation.",
                "url": "https://semanticscholar.org/paper/123",
                "year": 2017,
                "authors": [{"name": "A. Vaswani"}],
            }]})
        )

        async_cases = [
            ("Stats, ML & Literature", "Valid Crossref DOI lookup", False, lambda: verify_citation_async(title="Attention Is All You Need", authors=["Vaswani"], year=2017, doi="10.5555/3295222.3295349")),
            ("Stats, ML & Literature", "Fabricated DOI detected", True, lambda: verify_citation_async(doi="10.1000/fake_doi_999")),
            ("Stats, ML & Literature", "Retracted paper detected", True, lambda: verify_citation_async(title="Retracted Room Temp Claim", authors=["Smith"], year=2023, doi="10.1038/retracted_test")),
            ("Stats, ML & Literature", "Claim aligned with abstract", False, lambda: verify_claim_against_paper_async("Self-attention replaces recurrence for sequence modeling", doi="10.5555/3295222.3295349")),
            ("Stats, ML & Literature", "Paper-mill tortured phrase flagged", False, lambda: verify_claim_against_paper_async("Self-attention replaces recurrence for sequence modeling", title="Transformer Architecture for Sequence Modeling")),
        ]
        # Replace last case with tortured-phrase planted fault
        async_cases[-1] = (
            "Stats, ML & Literature",
            "Tortured phrase ('counterfeit consciousness') flagged",
            True,
            lambda: verify_claim_against_paper_async("Using counterfeit consciousness for sequence modeling", title="Transformer Architecture for Sequence Modeling"),
        )
        for domain, name, expected_fault, coro_fn in async_cases:
            t0 = time.perf_counter()
            res = await coro_fn()
            dt = (time.perf_counter() - t0) * 1000.0
            results.append(CaseResult(domain, name, expected_fault, _is_fault_status(res.status), res.status.value, dt))

    tp = sum(1 for r in results if r.expected_fault and r.detected_fault)
    tn = sum(1 for r in results if not r.expected_fault and not r.detected_fault)
    fp = sum(1 for r in results if not r.expected_fault and r.detected_fault)
    fn = sum(1 for r in results if r.expected_fault and not r.detected_fault)
    total = len(results)
    accuracy = (tp + tn) / total
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    specificity = tn / (tn + fp) if (tn + fp) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0

    by_domain: dict[str, dict[str, Any]] = {}
    for r in results:
        d = by_domain.setdefault(r.domain, {"total": 0, "correct": 0, "faults_planted": 0, "faults_caught": 0, "false_positives": 0, "avg_ms": 0.0})
        d["total"] += 1
        d["avg_ms"] += r.elapsed_ms
        if r.expected_fault == r.detected_fault:
            d["correct"] += 1
        if r.expected_fault:
            d["faults_planted"] += 1
            if r.detected_fault:
                d["faults_caught"] += 1
        elif r.detected_fault:
            d["false_positives"] += 1

    for d in by_domain.values():
        d["avg_ms"] = round(d["avg_ms"] / d["total"], 1)
        d["accuracy_pct"] = round(100.0 * d["correct"] / d["total"], 1)

    return {
        "total_cases": total,
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "accuracy_pct": round(100.0 * accuracy, 1),
        "precision_pct": round(100.0 * precision, 1),
        "recall_pct": round(100.0 * recall, 1),
        "specificity_pct": round(100.0 * specificity, 1),
        "f1_pct": round(100.0 * f1, 1),
        "total_elapsed_ms": round(sum(r.elapsed_ms for r in results), 1),
        "by_domain": by_domain,
        "mismatches": [r.__dict__ for r in results if r.expected_fault != r.detected_fault],
    }


if __name__ == "__main__":
    summary = asyncio.run(run_benchmark())
    print(json.dumps(summary, indent=2))
