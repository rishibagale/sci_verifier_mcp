# Multi-Agent Verification Protocol (OpenCode, Aider & Agent Frameworks)

This repository provides the `sci-verifier` MCP server (26 tools) for formal and empirical scientific verification and bounded solving across Mathematics, Theoretical Physics, and Materials Science.

## Core Directives for Autonomous Agents
1. **Equations, Derivations, ODEs, Solvers & Simulations**:
   - Verify algebraic steps via `check_equation_equivalence`, multi-step derivations + domain drift via `audit_derivation_chain`, differential ansatzes + boundary conditions via `verify_ode_pde_solution`, and asymptotic regimes via `check_limiting_cases`.
   - Use `solve_symbolic_math` for safe bounded algebraic/ODE/calculus solving and `solve_smt_constraints` to find satisfying models or optimize objectives under constraints.
   - Audit numerical trajectories, probability norms, PSD/unitary matrices, and convergence orders via `verify_simulation_invariants`.
2. **Dimensions & Units**: Always run `check_dimensional_analysis` before evaluating physical equations.
3. **Materials Science**:
   - Never trust AI-generated CIF/POSCAR files without checking `validate_crystal_structure` (overlapping atoms $< 0.7\text{ \AA}$, extreme density, BVS anomalies, space group symmetry).
   - Verify stoichiometric formulas and balanced reactions with `check_stoichiometry_and_valence`.
   - Verify Born mechanical/phonon stability via `check_elastic_and_phonon_stability`, coordination/XRD/precursor synthesis via `audit_crystal_chemistry_and_synthesis`, Materials Project properties via `verify_material_properties`, and OPTIMADE novelty via `check_novel_structure_prior_art`.
4. **Statistics & ML Reproducibility**: Audit $p$-values, GRIM, confusion-matrix metrics, and preprocessing/split leakage via `audit_statistical_and_ml_claims`.
5. **Formal Proofs**: Search Mathlib4/`PhysLib` lemmas via `search_lean_premises` before writing Lean 4 code; never accept proofs containing `sorry`, `admit`, or undeclared `axiom` assertions (`verify_lean4_proof`).
6. **Literature Integrity & Provenance**:
   - Verify DOIs/arXiv IDs and retraction status with `verify_citation`, check claim-to-abstract alignment with `verify_claim_against_paper`, and track new preprints via `track_recent_discoveries`.
   - Export reproducible verification trails (with epistemic trust stratification & blind-spot disclosure) via `export_audit_certificate`.

## Engineering, CI & Environment Guardrails
1. **Optional-Dependency & Python 3.12+ Type Safety**:
   - Narrow `ase.io.read(...)` return values with `isinstance(..., list)` (`ase` types it as `Atoms | list[Atoms]`, hidden locally when `ase` is absent under `ignore_missing_imports = true`).
   - Do not reassign a variable from 1D to 2D `np.ndarray` (`numpy>=2.5` on Python `3.12+` enforces shape generics in `mypy`).
2. **MCP v2 Streamable HTTP (`mcp>=2.0`)**:
   - `MCPServer.streamable_http_app` enforces `TransportSecurityMiddleware` (`127.0.0.1`/`localhost` `Host` header). Starlette `TestClient` tests must pass `base_url="http://127.0.0.1:8000"` (`Host: 127.0.0.1:8000`) to avoid HTTP `421`.
3. **Windows / PowerShell 5.1 & OneDrive**:
   - Chain PowerShell commands with `; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE };` (not `&&`).
   - Pass `--link-mode=copy` to `uv pip install` when operating inside OneDrive-synced paths to avoid `os error 396` hardlink failures.
