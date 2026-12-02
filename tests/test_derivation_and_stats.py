"""Unit tests for derivation chain auditing, crystal synthesis/XRD, statistical/ML leakage, and epistemic trust."""

from pathlib import Path

from sci_verifier_mcp.core.ledger import AuditLedger, export_audit_certificate
from sci_verifier_mcp.core.schemas import VerificationStatus
from sci_verifier_mcp.equations.derivation import audit_derivation_chain
from sci_verifier_mcp.materials.synthesis import audit_crystal_chemistry_and_synthesis
from sci_verifier_mcp.statistics.auditor import audit_statistical_and_ml_claims

SAMPLE_SI_CIF = """
data_Si
_cell_length_a                   5.43
_cell_length_b                   5.43
_cell_length_c                   5.43
_cell_angle_alpha                90.00
_cell_angle_beta                 90.00
_cell_angle_gamma                90.00
_symmetry_space_group_name_H-M   'F d -3 m'
_space_group_IT_number           227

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


def test_derivation_chain_valid_and_midchain_error():
    valid_steps = [
        {"lhs": "(x + 1)**2", "rhs": "x**2 + 2*x + 1", "operation": "simplify"},
        {"lhs": "x**2 + 2*x + 1", "rhs": "2*x + 2", "operation": "differentiate", "var": "x"},
    ]
    res_ok = audit_derivation_chain(valid_steps, format="sympy")
    assert res_ok.status == VerificationStatus.VERIFIED
    assert res_ok.details["total_steps"] == 2

    broken_steps = [
        {"lhs": "(x - 1)**2", "rhs": "x**2 - 2*x + 1", "operation": "simplify"},
        {"lhs": "x**2 - 2*x + 1", "rhs": "x**2 + 2*x + 1", "operation": "simplify"},
        {"lhs": "x**2 + 2*x + 1", "rhs": "2*x + 2", "operation": "differentiate", "var": "x"},
    ]
    res_fail = audit_derivation_chain(broken_steps, format="sympy")
    assert res_fail.status == VerificationStatus.FAILED
    assert res_fail.details["first_failing_step_index"] == 1
    assert res_fail.details["step_reports"][2]["tainted_by_prior_error"] is True


def test_derivation_chain_domain_drift_warning():
    steps = [
        {"lhs": "(x**2 - 1)/(x - 1)", "rhs": "(x - 1)*(x + 1)/(x - 1)", "operation": "simplify"},
        {"lhs": "(x - 1)*(x + 1)/(x - 1)", "rhs": "x + 1", "operation": "simplify"},
    ]
    res = audit_derivation_chain(steps, format="sympy")
    assert res.status == VerificationStatus.PARTIAL_MATCH
    assert len(res.details["domain_drift_warnings"]) >= 1


def test_crystal_chemistry_xrd_and_precursor():
    # Silicon Diamond cubic main (111) Cu Ka peak is near 28.44 deg
    res = audit_crystal_chemistry_and_synthesis(
        structure_text=SAMPLE_SI_CIF,
        format="cif",
        precursor_reaction="SiO2 + 2 C -> Si + 2 CO",
        claimed_xrd_peaks_two_theta=[28.44],
    )
    assert res.status in (VerificationStatus.VERIFIED, VerificationStatus.PARTIAL_MATCH)
    if res.status == VerificationStatus.VERIFIED:
        assert res.details["xrd_peak_comparison"]["all_claimed_matched"] is True

    # Fake XRD peak should fail when pymatgen is installed
    res_bad = audit_crystal_chemistry_and_synthesis(
        structure_text=SAMPLE_SI_CIF,
        format="cif",
        claimed_xrd_peaks_two_theta=[12.0],
    )
    assert res_bad.status in (VerificationStatus.FAILED, VerificationStatus.PARTIAL_MATCH)


def test_statistical_grim_pvalue_and_confusion_matrix():
    # GRIM impossibility + p-value mismatch + confusion matrix F1 mismatch
    res = audit_statistical_and_ml_claims(
        reported_stats={
            "test_type": "z",
            "statistic": 1.0,
            "reported_p": 0.01,
            "n": 10,
            "mean": 3.45,
            "decimals": 2,
        },
        confusion_matrix={"tp": 40, "fp": 10, "tn": 40, "fn": 10},
        claimed_metrics={"accuracy": 0.95, "f1": 0.80},
    )
    assert res.status == VerificationStatus.FAILED
    assert len(res.details["failures"]) >= 3


def test_ml_pipeline_ast_leakage_and_id_overlap():
    leaky_code = """
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split

scaler = StandardScaler()
X_scaled = scaler.fit_transform(X)
X_train, X_test, y_train, y_test = train_test_split(X_scaled, y, test_size=0.2)
"""
    res = audit_statistical_and_ml_claims(
        python_pipeline_code=leaky_code,
        train_ids=["id_1", "id_2", "id_3"],
        test_ids=["id_3", "id_4"],
    )
    assert res.status == VerificationStatus.FAILED
    issues = {f["issue"] for f in res.details["ml_pipeline_ast_audit"]}
    assert "pre_split_preprocessing_leakage" in issues
    assert "reproducibility_missing_seed" in issues
    assert res.details["split_overlap_check"]["overlap_count"] == 1


def test_epistemic_trust_certificate_stratification(tmp_path: Path):
    ledger = AuditLedger(db_path=tmp_path / "epistemic.sqlite")
    ledger.record("verify_lean4_proof", {"lean_code": "..."}, {"status": "verified", "summary": "OK", "sources": []})
    ledger.record("check_equation_equivalence", {"lhs": "x"}, {"status": "verified", "summary": "OK", "sources": []})
    ledger.record("simplify_tensor_expr", {"expr": "R"}, {"status": "unavailable", "summary": "No cadabra2", "sources": []})

    cert = export_audit_certificate(title="Trust Test", format="markdown", ledger=ledger)
    trust = cert.details["epistemic_trust"]
    assert trust["trust_posture"] == "incomplete_blind_spots"
    assert trust["tier_breakdown"]["formal_deductive"]["verified"] == 1
    assert trust["tier_breakdown"]["symbolic_analytical"]["verified"] == 1
    assert len(trust["blind_spots"]) == 1
    assert "Blind Spots & Unverified Gates" in cert.details["certificate"]
