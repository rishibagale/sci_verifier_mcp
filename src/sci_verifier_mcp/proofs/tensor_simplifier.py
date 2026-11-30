"""Cadabra2 tensor calculus wrapper (QFT and General Relativity tensor algebra)."""

import contextlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from sci_verifier_mcp.core.schemas import VerificationResult, VerificationStatus


def _try_sympy_tensor_fallback(expr: str, rules: list[str] | None) -> VerificationResult | None:
    """Attempt index-notation canonicalization via SymPy's tensor module when Cadabra2 is absent."""
    # Only activate when explicit symmetry rules are provided
    if not rules:
        return None
    try:
        from sympy.tensor.tensor import TensorHead, TensorIndexType, TensorSymmetry, tensor_indices

        Lorentz = TensorIndexType("L", dummy_name="L")
        symmetry_map: dict[str, str] = {}
        for r in rules:
            r_clean = r.strip()
            m_sym = re.match(r"^(symmetric|antisymmetric|riemann)\s*:\s*([A-Za-z]\w*)$", r_clean, re.IGNORECASE)
            if m_sym:
                kind, name = m_sym.group(1).lower(), m_sym.group(2)
                symmetry_map[name] = kind

        if not symmetry_map:
            return None

        # Normalize spaces and split into signed tensor monomials
        raw_terms = re.findall(r"[+-]?[^+-]+", expr.replace(" ", ""))
        if not raw_terms:
            return None

        idx_cache: dict[str, Any] = {}
        heads_cache: dict[tuple[str, int], Any] = {}

        def get_idx(name: str, is_up: bool) -> Any:
            if name not in idx_cache:
                idx_cache[name] = tensor_indices(name, Lorentz)
            return idx_cache[name] if is_up else -idx_cache[name]

        total_expr: Any = 0
        for term in raw_terms:
            sign = -1 if term.startswith("-") else 1
            body = term.lstrip("+-")
            # Match factors like F_{ab} or F_{a b} or A^{a}_{b}
            factors = re.findall(r"([A-Za-z]\w*)((?:_\{[^}]+\}|\^\{[^}]+\})+)", body)
            if not factors or "".join(f[0] + f[1] for f in factors) != body:
                return None

            term_prod: Any = sign
            for head_name, idx_groups_str in factors:
                groups = re.findall(r"([_^])\{([^}]+)\}", idx_groups_str)
                indices = []
                for pos, names_str in groups:
                    is_up = pos == "^"
                    idx_names = list(names_str) if len(names_str) > 1 and " " not in names_str else names_str.split()
                    for n in idx_names:
                        indices.append(get_idx(n, is_up))

                rank = len(indices)
                key = (head_name, rank)
                if key not in heads_cache:
                    sym_kind = symmetry_map.get(head_name)
                    if sym_kind == "symmetric":
                        sym = TensorSymmetry.fully_symmetric(rank)
                    elif sym_kind == "antisymmetric":
                        sym = TensorSymmetry.fully_symmetric(-rank)
                    elif sym_kind == "riemann" and rank == 4:
                        sym = TensorSymmetry.riemann()
                    else:
                        sym = TensorSymmetry.no_symmetry(rank)
                    heads_cache[key] = TensorHead(head_name, [Lorentz] * rank, sym)

                term_prod = term_prod * heads_cache[key](*indices)
            total_expr = total_expr + term_prod

        simplified = total_expr.canon_bp()
        return VerificationResult(
            status=VerificationStatus.VERIFIED,
            summary=f"Tensor expression canonicalized via SymPy fallback: {simplified}",
            details={
                "engine": "sympy_tensor_fallback",
                "input_expression": expr,
                "simplified_expression": str(simplified),
                "rules_applied": rules,
            },
        )
    except Exception:
        return None


def simplify_tensor_expr(
    expr: str,
    rules: list[str] | None = None,
    timeout_seconds: int = 15,
) -> VerificationResult:
    """Simplify tensor expression using Cadabra2 in a sandboxed subprocess (graceful fallback if uninstalled)."""
    clean_expr = expr.strip()
    if not clean_expr:
        return VerificationResult(
            status=VerificationStatus.ERROR,
            summary="Empty tensor expression provided.",
            details={},
        )

    cadabra_bin = shutil.which("cadabra2") or shutil.which("cadabra2-cli")

    if not cadabra_bin:
        fallback_res = _try_sympy_tensor_fallback(clean_expr, rules)
        if fallback_res is not None:
            return fallback_res
        return VerificationResult(
            status=VerificationStatus.UNAVAILABLE,
            summary="Cadabra2 tensor calculus engine is not installed on this system.",
            details={
                "help": (
                    "Cadabra2 is an optional computer algebra system for field theory and general relativity. "
                    "Install from https://cadabra.science"
                ),
                "expression": clean_expr,
                "rules": rules or [],
            },
        )

    rule_lines = "\n".join(str(r) for r in (rules or []))
    script_content = (
        "import json\n"
        "from cadabra2 import *\n"
        f"ex = Ex({json.dumps(clean_expr)})\n"
        f"{rule_lines}\n"
        "canonicalise(ex)\n"
        "collect_terms(ex)\n"
        "print('RESULT_JSON:' + json.dumps({'simplified': str(ex)}))\n"
    )

    with tempfile.TemporaryDirectory() as tmp_dir:
        script_path = Path(tmp_dir) / "simplify.py"
        script_path.write_text(script_content, encoding="utf-8")

        try:
            proc = subprocess.run(
                [cadabra_bin, str(script_path)],
                cwd=tmp_dir,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
        except subprocess.TimeoutExpired:
            return VerificationResult(
                status=VerificationStatus.TIMEOUT,
                summary=f"Cadabra2 simplification timed out after {timeout_seconds}s.",
                details={"expression": clean_expr, "timeout_seconds": timeout_seconds},
            )
        except Exception as e:
            return VerificationResult(
                status=VerificationStatus.ERROR,
                summary=f"Failed to run Cadabra2 subprocess: {e}",
                details={"error": str(e)},
            )

        if proc.returncode != 0:
            return VerificationResult(
                status=VerificationStatus.FAILED,
                summary=f"Cadabra2 execution failed: {proc.stderr.strip()[:200]}",
                details={"returncode": proc.returncode, "stderr": proc.stderr, "stdout": proc.stdout[:500]},
            )

        simplified = None
        for line in proc.stdout.splitlines():
            if line.startswith("RESULT_JSON:"):
                with contextlib.suppress(Exception):
                    simplified = json.loads(line.removeprefix("RESULT_JSON:")).get("simplified")

        return VerificationResult(
            status=VerificationStatus.VERIFIED,
            summary=f"Tensor expression simplified via Cadabra2: {simplified or proc.stdout.strip()}",
            details={
                "input_expression": clean_expr,
                "simplified_expression": simplified or proc.stdout.strip(),
                "rules_applied": rules or [],
            },
        )
