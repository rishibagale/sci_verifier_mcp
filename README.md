# SciVerifier MCP Server (`sci-verifier-mcp`)

**A formal, symbolic, empirical, and literature verification layer for AI-assisted and AI-generated science across Mathematics, Theoretical Physics, Materials Science, Statistics/ML, and Lean 4.**

LLMs and scientific agents are great at generating fluent LaTeX derivations, crystal structures, Lean proofs, ML pipelines, and bibliographies—but they frequently fail silently via sign errors, dropped domain conditions, overlapping atoms, pre-split data leakage, `sorry` placeholders, or fabricated DOIs. **SciVerifier** plugs directly into any MCP-compatible AI coding agent or desktop client to catch those failures automatically before they reach a paper, simulation, or lab.

---

## Why SciVerifier? (The Value It Delivers)

| Scientific Risk Area | Without SciVerifier (Raw LLM / Agent Output) | With SciVerifier MCP (26 Tools + Audit Ledger) |
|---|---|---|
| **Math & Multi-Step Derivations** | Plausible-looking LaTeX hides sign flips, dropped factors of $2\pi$, or division-by-zero domain loss across long derivations. | `check_equation_equivalence` & `audit_derivation_chain` pinpoint the **exact failing step** and return a **concrete numerical counterexample**. |
| **Physics & Simulations** | Equations mix SI/natural units ($\hbar=c=1$), violate boundary conditions, or drift in energy/unitarity. | `check_dimensional_analysis`, `verify_ode_pde_solution`, `check_limiting_cases`, and `verify_simulation_invariants` catch mismatches in milliseconds. |
| **Materials Science & Crystals** | AI-generated CIFs look valid as text but have overlapping atoms ($< 0.7\text{ \AA}$), wrong space groups, non-neutral valences, or fake XRD peaks. | `validate_crystal_structure`, `check_stoichiometry_and_valence`, `audit_crystal_chemistry_and_synthesis`, and `check_novel_structure_prior_art` verify geometry, `spglib` symmetry, coordination, simulated XRD, and OPTIMADE prior art. |
| **Formal Proofs & Tensors** | Agents sneak in `sorry`, `admit`, or unvetted `axiom`s, or make index-contraction mistakes. | `verify_lean4_proof` statically rejects cheats and runs sandboxed `lean` / `lake env lean` compilation; `simplify_tensor_expr` canonicalizes index expressions. |
| **Statistics & ML Reproducibility** | Papers report impossible GRIM means, mismatched $p$-values, inflated F1s, or pre-split `StandardScaler` data leakage. | `audit_statistical_and_ml_claims` cross-checks `scipy.stats` $p$-values, GRIM, FDR, confusion matrices, train/test ID overlap, and Python AST leakage with exact line numbers. |
| **Citations & Provenance** | Hallucinated DOIs, retracted papers, and unverified claims slip into drafts with no audit trail. | `verify_citation`, `audit_bibliography`, `verify_claim_against_paper`, and `export_audit_certificate` check Crossref/OpenAlex/arXiv and emit a SQLite-backed **Epistemic Trust Certificate** with blind-spot disclosure. |

---

## Observed Results & Measured Accuracy

### 1. 40-Case Multi-Domain Verification Benchmark (`scripts/benchmark_suite.py`)
Evaluated on a balanced offline suite of **40 cases** (**20 valid ground-truth cases** + **20 planted AI failure modes** across all 5 domains, including live Lean `4.36.0` compilation, `pymatgen` XRD simulation, `spglib` symmetry, `Z3` SMT, `SymPy`, AST leakage detection, and `respx`-mocked Crossref/OpenAlex/S2 literature checks):

| Metric | Measured Result |
|---|---|
| **Overall Accuracy** | **97.5%** (`39 / 40` correct) |
| **Fault Detection Rate (Recall)** | **100.0%** (`20 / 20` planted AI errors caught, `0` missed) |
| **Precision** | **95.2%** (`20 TP`, `1 FP`, `0 FN`, `19 TN`) |
| **Specificity (Valid Acceptance)** | **95.0%** (`19 / 20` valid cases passed cleanly) |
| **F1 Score** | **97.6%** |
| **Total Benchmark Runtime** | **32.6 s** (40 cases, including live Lean 4 compilation & `pymatgen` XRD) |

#### Per-Domain Breakdown

| Domain | Cases | Faults Caught | False Positives | Domain Accuracy | Avg Latency / Case |
|---|---|---|---|---|---|
| **Math & Derivations** | 10 (5 valid, 5 flawed) | 5 / 5 | 0 | **100.0%** | 170.9 ms |
| **Physics & Invariants** | 6 (3 valid, 3 flawed) | 3 / 3 | 0 | **100.0%** | 2.0 ms |
| **Materials Science** | 10 (5 valid, 5 flawed) | 5 / 5 | 0 | **100.0%** | 804.9 ms |
| **Formal Proofs & Tensors** | 4 (2 valid, 2 flawed) | 2 / 2 | 0 | **100.0%** | 5568.8 ms |
| **Stats, ML & Literature** | 10 (5 valid, 5 flawed) | 5 / 5 | 1 *(conservative `partial_match`)* | **90.0%** | 57.8 ms |

Reproduce these exact numbers locally:
```bash
uv run python scripts/benchmark_suite.py
```

### 2. Automated Test Suite & CI Matrix
- **Offline & Stdio JSON-RPC Test Suite (`pytest -m "not live"`)**: **95 passed, 0 failed** (covering unit tests, `spglib`/`pymatgen` crystal checks, `Z3` SMT proofs & counterexamples, `MACE` MLIP relaxation, `Lean 4` compilation/cheat rejection, mocked literature APIs, installer config merging, and end-to-end `stdio` / `streamable-http` protocol tests).
- **Static Quality & Type Safety**: `ruff check src tests` (**0 issues**) and `mypy src` (**41 source files, 0 errors**).
- **GitHub Actions CI Matrix**: Verified across `ubuntu-latest` and `windows-latest` on both **Python 3.11** and **Python 3.12**.

### 3. Example Real Diagnostic Outputs

**A. Catching an Algebraic Sign Error (`check_equation_equivalence`)**
```json
{
  "status": "failed",
  "summary": "Equations are not equivalent. Found concrete numerical counterexample.",
  "details": {
    "counterexample": {
      "sample_point": {"x": 6.57, "y": -9.50},
      "lhs_value": 258.37,
      "rhs_value": 77.77,
      "absolute_difference": 180.60
    }
  }
}
```

**B. Catching Pre-Split ML Data Leakage (`audit_statistical_and_ml_claims`)**
```json
{
  "status": "failed",
  "summary": "Statistical/ML audit flagged 2 critical flaw(s): Line 6: Preprocessor 'scaler' calls .fit_transform() on line 6 before train_test_split() on line 7.",
  "details": {
    "split_overlap_check": {"overlap_count": 1, "overlapping_ids_sample": ["id_3"]}
  }
}
```

**C. Epistemic Trust Certificate (`export_audit_certificate`)**
Every tool call is automatically logged to a persistent SQLite ledger (`~/.cache/sci_verifier_mcp/audit_log.sqlite`). Exporting a certificate stratifies checks into **Formal/Deductive** (Lean 4, Z3), **Symbolic/Analytical** (SymPy, Pint, Stoichiometry), and **Empirical/Proxy** (MLIP, XRD, Stats, Literature) tiers, and explicitly discloses any `unavailable`, `timeout`, or `failed` blind spots.

---

## Architecture & 5-Stage Verification Pipeline

```mermaid
flowchart LR
    Agent[AI Agent / IDE / Desktop Client] <-->|stdio or Streamable HTTP| MCP[FastMCP Server: 26 Tools]
    MCP --> G1[1. Units & Stoichiometry\nPint, Charge Balance]
    G1 --> G2[2. Symbolic, ODE & Derivation\nSymPy, Domain Drift, Limits]
    G2 --> G3[3. Formal & Logic\nLean 4, Z3 SMT, Tensors]
    G3 --> G4[4. Materials & Stats/ML\nspglib, XRD, Born, AST Leakage]
    G4 --> G5[5. Literature & Trust Ledger\nCrossref, OpenAlex, arXiv, SQLite]
```

All 26 tools return a **unified response contract** and never crash the server on malformed inputs, missing API keys, or uninstalled optional binaries:
```json
{
  "status": "verified | failed | partial_match | unavailable | timeout | error",
  "summary": "Concise human-readable verdict",
  "details": {},
  "sources": []
}
```

---

## Complete 26-Tool Reference

### A. Equations, Derivations, Solvers & Invariants (8 Tools)
| Tool | Purpose |
|---|---|
| `check_equation_equivalence` | Symbolic simplification (`simplify`, `expand`, `trigsimp`, `factor`) + randomized domain sampling with counterexamples |
| `audit_derivation_chain` | Step-by-step transition auditing (`simplify`, `differentiate`, `integrate`, `substitute`) + denominator/log/root domain-drift tracking |
| `check_dimensional_analysis` | Multi-term dimensional consistency across SI, natural units ($\hbar=c=1$), and materials units (`eV`, `GPa`, `angstrom`, `S/cm`) |
| `check_smt_claim` | Proves or refutes inequalities, domain constraints, and logical implications via AST-safe `Z3` (`unsat` negation / counterexample model) |
| `solve_symbolic_math` | Safe bounded `SymPy` solver for algebraic equations/systems, ODEs (`dsolve`), integrals, derivatives, and Taylor/Laurent series |
| `solve_smt_constraints` | Finds concrete satisfying models or optimizes objectives (`z3.Optimize`) subject to structured SMT constraints |
| `verify_ode_pde_solution` | Verifies candidate ODE/PDE solutions and initial/boundary conditions symbolically and numerically |
| `check_limiting_cases` | Evaluates symbolic asymptotic/boundary limits and checks expected physical scaling |
| `verify_simulation_invariants` | Audits trajectories for conservation drift, probability normalization, Hermitian/PSD/unitary matrices, and convergence order |

### B. Formal Proofs, Premises & Tensors (3 Tools)
| Tool | Purpose |
|---|---|
| `verify_lean4_proof` | Sandboxed `lake env lean` / `lean` verification with static rejection of `sorry`, `admit`, and undeclared `axiom`s + tactic goal extraction |
| `search_lean_premises` | Searches Mathlib4 and PhysLib theorems/lemmas via Loogle (type patterns) or LeanSearch (natural language) |
| `simplify_tensor_expr` | Cadabra2 tensor algebra runner with pure-Python `SymPy` `tensor` canonicalization fallback when Cadabra2 is absent |

### C. Materials Science & Crystallography (7 Tools)
| Tool | Purpose |
|---|---|
| `validate_crystal_structure` | CIF/POSCAR parsing (`pymatgen`/`ase`/fallback), $< 0.7\text{ \AA}$ atom overlap rejection, density sanity, BVS, and `spglib` space-group verification |
| `audit_crystal_chemistry_and_synthesis` | Local coordination numbers (`MinimumDistanceNN`), Wyckoff site simplicity, simulated powder XRD ($\text{Cu } K_\alpha = 1.5406\text{ \AA}$), and precursor reaction balance |
| `check_stoichiometry_and_valence` | Validates chemical formulas for plausible oxidation-state electroneutrality and balances chemical reactions |
| `verify_material_properties` | Cross-checks band gap, formation energy, $E_{\text{hull}}$, and stability against the Materials Project API (`MP_API_KEY`) |
| `check_novel_structure_prior_art` | Federated OPTIMADE search across Materials Project, COD, and AFLOW to test crystal novelty claims |
| `check_elastic_and_phonon_stability` | Verifies Born mechanical stability ($6\times 6$ Voigt $C_{ij}$ eigenvalues) and phonon stability (no imaginary modes) |
| `relax_and_score_mlip` | Evaluates forces and relaxation energy delta via MACE or CHGNet (graceful `unavailable` fallback if uninstalled) |

### D. Statistics, ML Reproducibility, Literature & Provenance (8 Tools)
| Tool | Purpose |
|---|---|
| `audit_statistical_and_ml_claims` | Cross-checks `scipy.stats` $p$-values, GRIM granularity, Benjamini–Hochberg FDR, confusion matrices, train/test ID overlap, and AST data leakage |
| `verify_citation` | Cross-checks DOIs and arXiv IDs against Crossref, OpenAlex, and arXiv, flagging fabricated or retracted papers |
| `audit_bibliography` | Concurrently audits BibTeX strings or citation lists with bounded rate limiting |
| `find_similar_papers` | Multi-database prior-art search across Semantic Scholar, OpenAlex, arXiv (`cond-mat.mtrl-sci`, `math`, `hep`), and INSPIRE-HEP |
| `verify_claim_against_paper` | Checks claim-to-abstract semantic alignment and flags paper-mill "tortured phrases" |
| `track_recent_discoveries` | Queries arXiv/OpenAlex feeds for recent preprints in a given domain |
| `export_audit_certificate` | Exports a Markdown/JSON provenance certificate from the SQLite ledger with **Epistemic Trust Stratification** & **Blind-Spot Disclosure** |

*(Plus the built-in `audit_derivation` MCP prompt and companion [`SKILL.md`](SKILL.md) researcher workflow.)*

---

## Installation & Setup

> **Complete Setup, Dependency Matrix & AI Agent Prompt:** See **[SETUP_AND_AGENT_PROMPT.md](SETUP_AND_AGENT_PROMPT.md)** for the full Python/system requirements matrix, optional scientific engines (Lean 4, Cadabra2, MLIPs), a copy-paste setup prompt for AI coding agents, and step-by-step connection guides for **Claude Desktop**, **Gemini CLI / Antigravity**, **ChatGPT Desktop** (via Streamable HTTP + tunnel), **VS Code**, **Cursor**, **Windsurf**, **Cline**, **OpenCode**, and **Zed**.

### Requirements
- Python 3.11+
- [`uv`](https://github.com/astral-sh/uv) (recommended) or `pip`

### Install with uv
```bash
git clone https://github.com/rishibagale/sci_verifier_mcp.git
cd sci_verifier_mcp

uv venv .venv
uv pip install -e ".[dev]"
# On Windows inside OneDrive-synced folders, pass --link-mode=copy:
# uv pip install --link-mode=copy -e ".[dev]"
```

---

## Environment Variables

All API keys are optional. When unset, corresponding online tools gracefully degrade to `status: "unavailable"` with setup instructions while all local tools continue functioning.

| Variable | Description |
|---|---|
| `MP_API_KEY` | Materials Project API key for `verify_material_properties` ([Get Key](https://next-gen.materialsproject.org/api)) |
| `CROSSREF_MAILTO` | Contact email for Crossref polite pool access (defaults to `sci-verifier@example.com`) |
| `SEMANTIC_SCHOLAR_API_KEY` | Optional API key for higher Semantic Scholar rate limits |
| `OPENALEX_API_KEY` | Optional API key for OpenAlex API |
| `CACHE_DB_PATH` | Path to persistent SQLite cache database (defaults to `~/.cache/sci_verifier_mcp/cache.db`) |
| `AUDIT_DB_PATH` | Path to persistent SQLite provenance ledger (defaults to `~/.cache/sci_verifier_mcp/audit_log.sqlite`) |

---

## Universal Client & Agent Configurations

Configure SciVerifier for desktop apps, CLI agents, and IDEs automatically or via JSON snippets (see [SETUP_AND_AGENT_PROMPT.md](SETUP_AND_AGENT_PROMPT.md) for OS-specific paths):

### Automatic One-Command Setup
```bash
# Auto-detect and configure all installed agents (creates .bak backups, preserves existing servers)
sci-verifier-config --all

# Configure a specific client
sci-verifier-config --target gemini
sci-verifier-config --target antigravity
sci-verifier-config --target vscode

# Print configuration (or ChatGPT HTTP connector setup) without modifying files
sci-verifier-config --target cline --print
sci-verifier-config --target chatgpt --print
```

### Zero-Install Remote Execution (via `uvx`)
```json
{
  "command": "uvx",
  "args": ["--from", "git+https://github.com/rishibagale/sci_verifier_mcp.git", "sci-verifier-mcp"]
}
```

### Client-Specific Configurations

<details>
<summary>Click to expand JSON snippets for Cline, OpenCode, Cursor, Windsurf, Zed, Claude Desktop, and Continue.dev</summary>

#### 1. Cline & Roo Code (`cline_mcp_settings.json`)
```json
{
  "mcpServers": {
    "sci-verifier": {
      "command": "uv",
      "args": ["--directory", "/path/to/sci-verifier-mcp", "run", "sci-verifier-mcp"],
      "env": { "MP_API_KEY": "" },
      "disabled": false,
      "autoApprove": [
        "check_equation_equivalence",
        "check_dimensional_analysis",
        "validate_crystal_structure",
        "check_stoichiometry_and_valence",
        "verify_citation"
      ]
    }
  }
}
```

#### 2. OpenCode (`opencode.json` or `~/.config/opencode/mcp.json`)
```json
{
  "mcp": {
    "servers": {
      "sci-verifier": {
        "command": "uv",
        "args": ["--directory", "/path/to/sci-verifier-mcp", "run", "sci-verifier-mcp"],
        "env": { "MP_API_KEY": "" }
      }
    }
  }
}
```

#### 3. Cursor IDE (in-repo [`.cursor/mcp.json`](.cursor/mcp.json) or `~/.cursor/mcp.json`)
```json
{
  "mcpServers": {
    "sci-verifier": {
      "command": "uv",
      "args": ["--directory", "/path/to/sci-verifier-mcp", "run", "sci-verifier-mcp"],
      "env": { "MP_API_KEY": "" }
    }
  }
}
```

#### 4. Windsurf (`~/.codeium/windsurf/mcp_config.json`)
```json
{
  "mcpServers": {
    "sci-verifier": {
      "command": "uv",
      "args": ["--directory", "/path/to/sci-verifier-mcp", "run", "sci-verifier-mcp"],
      "env": { "MP_API_KEY": "" }
    }
  }
}
```

#### 5. Zed Editor (`settings.json` / `.zed/settings.json`)
```json
{
  "context_servers": {
    "sci-verifier": {
      "command": {
        "path": "uv",
        "args": ["--directory", "/path/to/sci-verifier-mcp", "run", "sci-verifier-mcp"],
        "env": { "MP_API_KEY": "" }
      }
    }
  }
}
```

#### 6. Claude Desktop (`claude_desktop_config.json`)
```json
{
  "mcpServers": {
    "sci-verifier": {
      "command": "uv",
      "args": ["--directory", "/path/to/sci-verifier-mcp", "run", "sci-verifier-mcp"],
      "env": { "MP_API_KEY": "" }
    }
  }
}
```

#### 7. Continue.dev (`~/.continue/config.json`)
```json
{
  "mcpServers": [
    {
      "name": "sci-verifier",
      "command": "uv",
      "args": ["--directory", "/path/to/sci-verifier-mcp", "run", "sci-verifier-mcp"]
    }
  ]
}
```

</details>

---

## Python Multi-Agent Frameworks (LangGraph, CrewAI, AutoGen)

```python
from sci_verifier_mcp.frameworks import get_all_tools, get_langchain_tools

# 1. Raw Python callable dictionary (all 26 tools)
tools = get_all_tools()
result = tools["check_equation_equivalence"](lhs="E", rhs="m * c**2")

# 2. LangChain / LangGraph / CrewAI tools
langchain_tools = get_langchain_tools()
```

---

## Transports & Automated Checks

```bash
# Default stdio transport
uv run sci-verifier-mcp

# Local Streamable HTTP transport
uv run sci-verifier-mcp --transport streamable-http --host 127.0.0.1 --port 8000

# Streamable HTTP behind an HTTPS tunnel (e.g. cloudflared/ngrok for ChatGPT Desktop)
uv run sci-verifier-mcp --transport streamable-http --port 8000 --allowed-hosts "*" --stateless

# Run 40-case accuracy benchmark
uv run python scripts/benchmark_suite.py

# Run offline test suite, live API checks, lint, and type-check
uv run pytest -m "not live" -v
uv run pytest -m live -v
uv run ruff check src tests scripts
uv run mypy src
```

---

## License

[MIT License](LICENSE).
