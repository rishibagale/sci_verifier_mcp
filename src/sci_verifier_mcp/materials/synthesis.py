"""Crystal chemistry, local coordination, simulated powder XRD, and precursor synthesis auditing."""

from typing import Any

from sci_verifier_mcp.core.schemas import VerificationResult, VerificationStatus
from sci_verifier_mcp.materials.stoichiometry import check_stoichiometry_and_valence
from sci_verifier_mcp.materials.structure import validate_crystal_structure


def _match_xrd_peaks(
    simulated_peaks: list[dict[str, Any]],
    claimed_peaks: list[float],
    tolerance_deg: float = 0.35,
) -> dict[str, Any]:
    """Compare claimed 2-theta XRD peak positions against simulated peaks."""
    sim_angles = [float(p["two_theta"]) for p in simulated_peaks]
    matched: list[dict[str, Any]] = []
    unmatched: list[float] = []

    for c in claimed_peaks:
        if not sim_angles:
            unmatched.append(c)
            continue
        best = min(sim_angles, key=lambda s: abs(s - c))
        diff = abs(best - c)
        if diff <= tolerance_deg:
            matched.append({"claimed_two_theta": c, "simulated_two_theta": round(best, 4), "delta_deg": round(diff, 4)})
        else:
            unmatched.append(c)

    return {
        "tolerance_deg": tolerance_deg,
        "matched_peaks": matched,
        "unmatched_claimed_peaks": unmatched,
        "all_claimed_matched": len(unmatched) == 0,
    }


def audit_crystal_chemistry_and_synthesis(
    structure_text: str | None = None,
    format: str = "cif",
    precursor_reaction: str | None = None,
    claimed_xrd_peaks_two_theta: list[float] | None = None,
    wavelength_angstrom: float = 1.5406,
) -> VerificationResult:
    """Audit crystal coordination chemistry, Wyckoff simplicity, simulated XRD peaks, and precursor balance."""
    if not structure_text and not precursor_reaction:
        return VerificationResult(
            status=VerificationStatus.ERROR,
            summary="Provide 'structure_text' and/or 'precursor_reaction' to audit.",
            details={},
        )

    findings: dict[str, Any] = {}
    issues: list[str] = []
    partial_notes: list[str] = []

    # 1. Precursor Reaction Audit
    if precursor_reaction:
        rxn_res = check_stoichiometry_and_valence(precursor_reaction)
        findings["precursor_reaction"] = {
            "status": rxn_res.status.value,
            "summary": rxn_res.summary,
            "details": rxn_res.details,
        }
        if rxn_res.status != VerificationStatus.VERIFIED:
            issues.append(f"Precursor reaction failed: {rxn_res.summary}")

    # 2. Crystal Chemistry, Coordination & Simulated XRD
    if structure_text:
        geom_res = validate_crystal_structure(structure_text, format=format)
        findings["geometry_and_symmetry"] = {
            "status": geom_res.status.value,
            "summary": geom_res.summary,
            "details": geom_res.details,
        }
        if geom_res.status == VerificationStatus.FAILED:
            issues.append(f"Crystal geometry failed: {geom_res.summary}")
        elif geom_res.status == VerificationStatus.ERROR:
            return VerificationResult(
                status=VerificationStatus.ERROR,
                summary=f"Could not parse crystal structure: {geom_res.summary}",
                details=findings,
            )

        # Try pymatgen CrystalNN / XRDCalculator
        try:
            from typing import Literal

            from pymatgen.analysis.diffraction.xrd import XRDCalculator
            from pymatgen.analysis.local_env import MinimumDistanceNN
            from pymatgen.core import Structure
            from pymatgen.symmetry.analyzer import SpacegroupAnalyzer

            fmt_clean = format.strip().lower()
            pmg_fmt: Literal["cif", "poscar"] = "poscar" if fmt_clean in ("poscar", "contcar", "vasp") else "cif"
            struct = Structure.from_str(structure_text.strip(), fmt=pmg_fmt)

            # Wyckoff site simplicity
            sga = SpacegroupAnalyzer(struct, symprec=0.01)
            sym_struct = sga.get_symmetrized_structure()
            findings["site_simplicity"] = {
                "spacegroup_symbol": sga.get_space_group_symbol(),
                "spacegroup_number": sga.get_space_group_number(),
                "num_unique_wyckoff_sites": len(sym_struct.equivalent_sites),
                "total_sites": len(struct),
            }

            # Local coordination numbers (MinimumDistanceNN is fast and robust)
            nn = MinimumDistanceNN(tol=0.35, cutoff=6.0)
            cn_report: list[dict[str, Any]] = []
            cn_anomalies: list[str] = []
            for idx in range(len(struct)):
                cn = int(nn.get_cn(struct, idx))
                elem = str(struct[idx].specie)
                cn_report.append({"site_index": idx, "species": elem, "coordination_number": cn})
                if cn == 0:
                    cn_anomalies.append(f"Isolated floating atom {elem}#{idx} (CN=0)")
                elif cn > 14:
                    cn_anomalies.append(f"Over-coordinated atom {elem}#{idx} (CN={cn} > 14)")

            findings["coordination"] = {
                "method": "MinimumDistanceNN",
                "sites": cn_report[:24],
                "anomalies": cn_anomalies,
            }
            if cn_anomalies:
                issues.extend(cn_anomalies)

            # Simulated powder XRD
            xrd_calc = XRDCalculator(wavelength=wavelength_angstrom)
            pattern = xrd_calc.get_pattern(struct, two_theta_range=(5.0, 90.0))
            sim_peaks: list[dict[str, Any]] = []
            for tt, inten, hkls in zip(pattern.x, pattern.y, pattern.hkls, strict=False):
                sim_peaks.append({
                    "two_theta": round(float(tt), 4),
                    "intensity": round(float(inten), 2),
                    "hkl": str(hkls[0].get("hkl")) if hkls else "",
                })
            sim_peaks_sorted = sorted(sim_peaks, key=lambda p: p["intensity"], reverse=True)[:10]
            findings["simulated_xrd"] = {
                "wavelength_angstrom": wavelength_angstrom,
                "top_peaks": sim_peaks_sorted,
            }

            if claimed_xrd_peaks_two_theta:
                xrd_match = _match_xrd_peaks(sim_peaks, claimed_xrd_peaks_two_theta)
                findings["xrd_peak_comparison"] = xrd_match
                if not xrd_match["all_claimed_matched"]:
                    issues.append(
                        f"Claimed XRD 2-theta peak(s) {xrd_match['unmatched_claimed_peaks']} "
                        f"do not match simulated pattern (tol +/- 0.35 deg)."
                    )

        except ImportError:
            partial_notes.append(
                "pymatgen is not installed in this environment; coordination/XRD simulation skipped."
            )
        except Exception as e:
            partial_notes.append(f"Coordination/XRD analysis partial fallback: {e}")

    if issues:
        return VerificationResult(
            status=VerificationStatus.FAILED,
            summary=f"Crystal chemistry/synthesis audit flagged {len(issues)} issue(s): {issues[0]}",
            details={"issues": issues, **findings},
        )

    if partial_notes:
        return VerificationResult(
            status=VerificationStatus.PARTIAL_MATCH,
            summary=f"Completed with partial coverage: {'; '.join(partial_notes)}",
            details={"notes": partial_notes, **findings},
        )

    return VerificationResult(
        status=VerificationStatus.VERIFIED,
        summary="Crystal coordination, simulated XRD, and synthesis checks passed.",
        details=findings,
    )
