---
name: ci-repro
description: Reproduce the GitHub Actions CI matrix (Python 3.11/3.12 with ase, ruff, mypy, compileall, and offline pytest) in an isolated temp uv environment on Windows/OneDrive or Unix.
---

# SciVerifier CI Matrix Reproduction

1. Create an isolated temp venv with the target Python version (`3.11` or `3.12`) in `$env:TEMP` (or `/tmp`) to avoid polluting `.venv`.
2. Install the package (`uv pip install --link-mode=copy --no-deps -e .`) and CI runtime/dev dependencies (`mcp`, `sympy`, `pint`, `z3-solver`, `httpx`, `bibtexparser`, `antlr4-python3-runtime>=4.11,<4.12`, `pydantic`, `spglib`, `ase`, `numpy`, `pytest`, `pytest-asyncio`, `respx`, `ruff`, `mypy`).
3. Run `ruff check src tests`, `mypy src`, `python -m compileall -q src tests`, and `pytest -m "not live" -v`, then remove the temporary environment.
