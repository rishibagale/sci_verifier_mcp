# SciVerifier MCP Server — Complete Setup, Dependency Matrix & Agent Prompt Guide

**SciVerifier MCP Server (`sci-verifier-mcp`)** provides **21 scientific verification tools** and the **`audit_derivation` prompt** across Mathematics, Theoretical Physics, Materials Science, Formal Proofs (Lean 4), Literature Auditing, and Provenance Certificates over `stdio` and `streamable-http` transports.

This standalone guide covers:
1. [System & Runtime Requirements Matrix](#1-system--runtime-requirements-matrix)
2. [Copy-Paste Prompt for Any AI Coding Agent](#2-copy-paste-prompt-for-any-ai-coding-agent)
3. [Desktop & App-Specific Connection Guides](#3-desktop--app-specific-connection-guides)

---

## 1. System & Runtime Requirements Matrix

### 1.1 Operating Systems & Runtimes

| Category | Supported Targets | Notes & CI Coverage |
|---|---|---|
| **Windows** | Windows 10 / 11 (PowerShell 5.1+, CMD) | Tested in GitHub Actions CI (`windows-latest`). **OneDrive-synced paths:** pass `--link-mode=copy` to `uv pip install` to avoid `os error 396` hardlink failures. In PowerShell 5.1, chain commands with `; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE };` instead of `&&`. |
| **macOS** | Apple Silicon (`arm64`) & Intel (`x86_64`) | Full local `stdio` and `streamable-http` support across Claude Desktop, Gemini CLI, Antigravity, VS Code, Cursor, Windsurf, and Zed. |
| **Linux** | Ubuntu / Debian / Fedora / Arch | Tested in GitHub Actions CI (`ubuntu-latest`). |
| **Python Runtime** | `>=3.11` (`requires-python = ">=3.11"`) | Python `3.11` and `3.12` are continuously verified in GitHub Actions CI. |
| **Package Manager** | [`uv`](https://github.com/astral-sh/uv) (recommended) or `pip` | `uv` enables both local `.venv` installs and zero-install `uvx` execution. |

---

### 1.2 Core Python Dependencies (`pyproject.toml`)

All core dependencies below are declared in `[project.dependencies]` in `pyproject.toml`:

| Package | Version Constraint | SciVerifier Tools & Modules Using It |
|---|---|---|
| `mcp` | `>=1.2.0` | MCP server protocol (`FastMCP` / `MCPServer`), `stdio` and `streamable-http` transports (`server.py`) |
| `sympy` | `>=1.13.0` | `check_equation_equivalence`, `verify_ode_pde_solution`, `check_limiting_cases` |
| `pint` | `>=0.24` | `check_dimensional_analysis` (SI, natural units $\hbar=c=1$, and materials units) |
| `z3-solver` | `>=4.13.0` | `check_smt_claim` |
| `httpx` | `>=0.27.0` | `verify_citation`, `audit_bibliography`, `find_similar_papers`, `verify_claim_against_paper`, `track_recent_discoveries`, `check_novel_structure_prior_art`, `search_lean_premises` |
| `bibtexparser` | `>=2.0.0` | `audit_bibliography` (BibTeX parsing) |
| `antlr4-python3-runtime` | `>=4.11,<4.12` | SymPy LaTeX parser (`parse_latex`) in `check_equation_equivalence` and `check_limiting_cases` (pinned `<4.12` for SymPy compatibility) |
| `pydantic` | `>=2.7.0` | Typed verification payloads & MCP tool schemas (`core/schemas.py`, `mcp`) |
| `spglib` | `>=2.0.0` | `validate_crystal_structure` (space group & symmetry detection) |
| `pymatgen` | `>=2024.1.1` | `validate_crystal_structure`, `check_stoichiometry_and_valence` (CIF/POSCAR parsing, oxidation states, BVS) |
| `ase` | `>=3.22.0` | `validate_crystal_structure`, `relax_and_score_mlip` (crystal I/O & BFGS optimizer) |
| `mp-api` | `>=0.40.0` | `verify_material_properties` (Materials Project Next-Gen API) |

---

### 1.3 Dev & Verification Dependencies (`pyproject.toml`)

Declared under `[project.optional-dependencies].dev` (installed via `uv pip install -e ".[dev]"`):

| Package | Version Constraint | Purpose |
|---|---|---|
| `pytest` | `>=8.0.0` | Offline (`-m "not live"`) and opt-in live (`-m live`) test suite (`pythonpath = ["src"]`) |
| `pytest-asyncio` | `>=0.24.0` | Async test execution (`asyncio_mode = "auto"`) |
| `respx` | `>=0.21.0` | HTTPX mocking for offline citation, OPTIMADE, and premise search tests |
| `ruff` | `>=0.8.0` | Linting (`E`, `F`, `I`, `UP`, `B`, `SIM`, `line-length = 120`, `target-version = "py311"`) |
| `mypy` | `>=1.13.0` | Static type checking (`python_version = "3.11"`, `check_untyped_defs = true`) |

---

### 1.4 Optional External Scientific Engines & Tunnel Tools

SciVerifier starts cleanly and keeps all core tools active even when optional external engines are absent. Missing optional binaries or API keys degrade **only** their corresponding tool to `status: "unavailable"` with remediation instructions:

| Engine / Tool | Binaries / Packages | Affected Tool(s) | Behavior When Absent |
|---|---|---|---|
| **Lean 4 Toolchain** | `elan`, `lean`, `lake` ([leanprover-community.github.io/get_started.html](https://leanprover-community.github.io/get_started.html)) | `verify_lean4_proof` | Cheat-tactic scanning (`sorry`, `admit`, `axiom`) still runs; compiler execution returns `status: "unavailable"`. |
| **Cadabra2** | `cadabra2` or `cadabra2-cli` ([cadabra.science](https://cadabra.science)) | `simplify_tensor_expr` | Returns `status: "unavailable"` with install instructions. |
| **ML Interatomic Potentials (MLIPs)** | `mace-torch` or `chgnet` (alongside core `ase`) | `relax_and_score_mlip` | Returns `status: "unavailable"` if neither MACE nor CHGNet is installed in the environment. |
| **HTTPS Tunnel CLI** | `cloudflared` or `ngrok` | ChatGPT Desktop / Web custom MCP connector | Only needed when exposing local `--transport streamable-http` over public HTTPS. Local `stdio` and local `http://127.0.0.1:8000/mcp` clients do not require a tunnel. |

---

### 1.5 Optional Environment Variables (`src/sci_verifier_mcp/core/config.py` & `server.py`)

All environment variables are optional:

| Variable | Type / Format | Default Value | Description |
|---|---|---|---|
| `MP_API_KEY` | `str` | `""` | Materials Project API key for `verify_material_properties` ([Get Key](https://next-gen.materialsproject.org/api)). Returns `unavailable` when unset. |
| `CROSSREF_MAILTO` | `str` | `"sci-verifier@example.com"` | Contact email sent to Crossref polite pool for higher reliability. |
| `SEMANTIC_SCHOLAR_API_KEY` | `str` | `""` | Optional API key for higher Semantic Scholar rate limits. |
| `OPENALEX_API_KEY` | `str` | `""` | Optional API key for OpenAlex API requests. |
| `CACHE_DB_PATH` | `Path` | `~/.cache/sci_verifier_mcp/cache.db` | SQLite cache database path for API lookups. |
| `AUDIT_DB_PATH` | `Path` | `~/.cache/sci_verifier_mcp/audit_log.sqlite` | SQLite provenance ledger path used by `export_audit_certificate`. |
| `SCI_VERIFIER_ALLOWED_HOSTS` | Comma-separated `str` | `""` | Default value for `--allowed-hosts` in `--transport streamable-http` (e.g. `"*"` or `"your-subdomain.trycloudflare.com"`). |
| `DEFAULT_HTTP_TIMEOUT` | `float` (seconds) | `15.0` | HTTP request timeout for literature, OPTIMADE, and Loogle/LeanSearch clients. |
| `DEFAULT_LEAN_TIMEOUT` | `int` (seconds) | `30` | Default subprocess timeout for `verify_lean4_proof`. |
| `DEFAULT_SMT_TIMEOUT_MS` | `int` (ms) | `5000` | Default Z3 solver timeout in milliseconds for `check_smt_claim`. |
| `DEFAULT_SYMBOLIC_TIMEOUT` | `float` (seconds) | `10.0` | Wall-clock timeout for SymPy symbolic simplification. |
| `DEFAULT_CONCURRENCY` | `int` | `5` | Maximum concurrent requests in `audit_bibliography`. |
| `DEFAULT_RATE_LIMIT_INTERVAL` | `float` (seconds) | `0.2` | Minimum interval between rate-limited external API calls. |
| `DEFAULT_MAX_RETRIES` | `int` | `3` | Retry count for transient HTTP failures. |

---

## 2. Copy-Paste Prompt for Any AI Coding Agent

Paste the prompt below into **Claude Code**, **Antigravity**, **Gemini CLI**, **Cursor**, **Windsurf**, **Cline**, or **OpenAI Codex** to automate installation, client configuration, and verification:

```text
Set up and connect the SciVerifier MCP Server (`sci-verifier-mcp`) on this machine by following these steps carefully:

1. Check System Prerequisites:
   - Check the operating system (Windows PowerShell/CMD, macOS, or Linux) and verify Python >= 3.11 is installed.
   - Check whether `uv` is installed (`uv --version`). If missing, install `uv` using the official Astral installer for this OS (`irm https://astral.sh/uv/install.ps1 | iex` on Windows PowerShell, or `curl -LsSf https://astral.sh/uv/install.sh | sh` on macOS/Linux) and ensure it is on PATH.

2. Repository & Environment Setup (ask me if I prefer a local editable clone or zero-install `uvx` mode):
   - If I want a local installation and the repo is not already cloned in the current directory, clone `https://github.com/rishibagale/sci_verifier_mcp.git` and `cd` into it.
   - Create a `.venv` with Python >= 3.11 (`uv venv .venv --python 3.11` or system Python >= 3.11) and install dependencies:
     - On macOS/Linux or non-OneDrive Windows folders: `uv pip install --python .venv -e ".[dev]"`
     - On Windows inside OneDrive-synced folders: `uv pip install --python .venv --link-mode=copy -e ".[dev]"`
     - Note: in Windows PowerShell 5.1, chain commands with `; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE };` rather than `&&`.
   - If I prefer zero-install `uvx` mode instead of a local venv, use `--mode uvx` in step 3.

3. Detect & Configure Desktop / IDE MCP Clients:
   - Run `uv run sci-verifier-config` (or `.venv/Scripts/sci-verifier-config` / `.venv/bin/sci-verifier-config`) to inspect detected clients.
   - Configure all detected desktop/IDE clients automatically without overwriting existing servers (`sci-verifier-config` creates `.bak` backups before editing):
     - Local mode: `uv run sci-verifier-config --all`
     - Zero-install `uvx` mode: `uv run sci-verifier-config --all --mode uvx`
   - If I ask for specific clients, run target-specific configuration as needed:
     - `--target claude`, `--target gemini`, `--target antigravity`, `--target vscode`, `--target cursor`, `--target windsurf`, `--target cline`, `--target roo`, `--target opencode`, `--target zed`, `--target continue`
     - For ChatGPT Desktop / Web, run `uv run sci-verifier-config --target chatgpt --print` and explain the Streamable HTTP + `cloudflared` tunnel steps without writing any local file.

4. Handle Optional API Keys Safely:
   - Ask me if I have an optional Materials Project API key (`MP_API_KEY`, or `SEMANTIC_SCHOLAR_API_KEY` / `OPENALEX_API_KEY` / `CROSSREF_MAILTO`).
   - NEVER hardcode secrets into git-tracked files (such as `.cursor/mcp.json`, `.cline/mcp.json`, `.vscode/mcp.json`, `.zed/settings.json`, or `opencode.json`), and NEVER commit secrets. Only place user-provided keys in user-level config files or local shell environment variables if I explicitly provide them.

5. Run Verification & Smoke Checks:
   - Run linter: `uv run --no-sync ruff check src tests`
   - Run offline test suite: `uv run --no-sync pytest -m "not live" -q`
   - Run CLI/stdio smoke check: `uv run --no-sync sci-verifier-mcp --help` and verify `sci-verifier-mcp` starts over `stdio` without crashing (or test an MCP `initialize` handshake).
   - Check whether optional scientific binaries (`lean`, `cadabra2`, `mace`/`chgnet`, `cloudflared`) are present, and clearly report:
     (a) which MCP clients were configured and their config file paths,
     (b) test/lint/smoke-check results, and
     (c) any optional engines that are absent (noting they gracefully return `status: "unavailable"` while all core tools remain operational).
```

---

## 3. Desktop & App-Specific Connection Guides

You can inspect or apply configurations automatically at any time with `sci-verifier-config`:

```bash
# Inspect detected clients on this machine
sci-verifier-config

# Auto-configure all detected clients (local uv mode, creates .bak backups)
sci-verifier-config --all

# Auto-configure all detected clients using zero-install uvx mode
sci-verifier-config --all --mode uvx

# Print a snippet for any client without modifying files
sci-verifier-config --target <client> --print
```

Supported `--target` values: `claude`, `gemini`, `antigravity`, `vscode`, `chatgpt`, `cursor`, `windsurf`, `cline`, `roo`, `opencode`, `zed`, `continue`.

---

### 3.1 Claude Desktop

- **Config file locations**:
  - **macOS**: `~/Library/Application Support/Claude/claude_desktop_config.json`
  - **Windows**: `%APPDATA%\Claude\claude_desktop_config.json`
  - **Linux**: `~/.config/Claude/claude_desktop_config.json`
- **Automatic setup**:
  ```bash
  sci-verifier-config --target claude
  # Or zero-install uvx mode:
  sci-verifier-config --target claude --mode uvx
  ```
- **Manual JSON snippet (local `uv`)**:
  ```json
  {
    "mcpServers": {
      "sci-verifier": {
        "command": "uv",
        "args": ["--directory", "/path/to/sci_verifier_mcp", "run", "sci-verifier-mcp"],
        "env": {
          "MP_API_KEY": "",
          "CROSSREF_MAILTO": "sci-verifier@example.com"
        }
      }
    }
  }
  ```
- **Manual JSON snippet (zero-install `uvx`)**:
  ```json
  {
    "mcpServers": {
      "sci-verifier": {
        "command": "uvx",
        "args": ["--from", "git+https://github.com/rishibagale/sci_verifier_mcp.git", "sci-verifier-mcp"],
        "env": {
          "MP_API_KEY": "",
          "CROSSREF_MAILTO": "sci-verifier@example.com"
        }
      }
    }
  }
  ```
- Restart Claude Desktop after saving.

---

### 3.2 Gemini (Gemini CLI & Antigravity Desktop)

> **Important Note on Gemini Web / Mobile vs. Developer Clients:** Consumer Gemini web (`gemini.google.com`) and mobile apps do **not** attach arbitrary local `stdio` MCP processes. **Gemini CLI**, **Antigravity Desktop**, and **Gemini Code Assist** support standard local MCP servers via `mcpServers`.

#### Gemini CLI
- **Config file**: `~/.gemini/settings.json`
- **Automatic setup**:
  ```bash
  sci-verifier-config --target gemini
  ```
- **Manual JSON snippet**:
  ```json
  {
    "mcpServers": {
      "sci-verifier": {
        "command": "uv",
        "args": ["--directory", "/path/to/sci_verifier_mcp", "run", "sci-verifier-mcp"],
        "env": {
          "MP_API_KEY": "",
          "CROSSREF_MAILTO": "sci-verifier@example.com"
        }
      }
    }
  }
  ```
- **Verify inside Gemini CLI**: run `/mcp list` and confirm `sci-verifier` and its 21 tools appear.

#### Antigravity Desktop
- **Config file**: `~/.gemini/antigravity/mcp_config.json`
- **Automatic setup**:
  ```bash
  sci-verifier-config --target antigravity
  ```
- **Manual JSON snippet**: uses the same `"mcpServers"` schema shown above. Reload MCP servers in Antigravity to connect.

---

### 3.3 ChatGPT Desktop / Web (Developer Mode + Streamable HTTP Tunnel)

ChatGPT Desktop and ChatGPT Web connect to local MCP servers over a **remote HTTPS Streamable HTTP connector** (`https://<tunnel-url>/mcp`), not a local JSON config file.

- **Print the exact connector payload & instructions**:
  ```bash
  sci-verifier-config --target chatgpt --print
  ```

- **Step 1 — Start SciVerifier over Streamable HTTP**:
  ```bash
  sci-verifier-mcp --transport streamable-http --port 8000 --allowed-hosts "*.trycloudflare.com,*.ngrok-free.app"
  ```
  *(Or with `uv run`: `uv run sci-verifier-mcp --transport streamable-http --host 127.0.0.1 --port 8000 --allowed-hosts "*"`)*

  > **Important `mcp>=2` `TransportSecurityMiddleware` Note:**
  > Under `mcp>=2` (e.g. `mcp==2.3.0`), `TransportSecurityMiddleware` checks **exact hostnames** and **`host:*` port wildcards** rather than `*.domain` subdomain globs:
  > - **For ephemeral quick tunnels** (whose random subdomain changes every time you launch `cloudflared` or `ngrok`), pass `--allowed-hosts "*"` (or set `SCI_VERIFIER_ALLOWED_HOSTS="*"`), which sets `enable_dns_rebinding_protection=False` so any tunnel `Host` header is accepted.
  > - **For strict Host pinning**, start the tunnel first, note the assigned hostname (e.g. `demo.trycloudflare.com`), and pass `--allowed-hosts "demo.trycloudflare.com"`.
  > - Add `--stateless` (`stateless_http=True`) if your tunnel or proxy does not preserve stateful MCP sessions across requests.

- **Step 2 — Expose port `8000` over HTTPS**:
  - Using Cloudflare Tunnel (`cloudflared`):
    ```bash
    cloudflared tunnel --url http://127.0.0.1:8000
    ```
  - Or using ngrok:
    ```bash
    ngrok http 8000
    ```
  Copy the HTTPS URL printed by the tunnel (for example, `https://example-name.trycloudflare.com`).

- **Step 3 — Connect in ChatGPT Desktop / Web**:
  1. Open **Settings → Connectors / Apps → Advanced** and enable **Developer Mode**.
  2. Click **Create / Add custom MCP connector**.
  3. Set the MCP endpoint URL to `https://<tunnel-url>/mcp` (include the `/mcp` suffix).
  4. Save and verify the 21 SciVerifier tools appear in the connector.

---

### 3.4 VS Code (GitHub Copilot MCP)

VS Code uses a top-level **`"servers"`** key (not `"mcpServers"`) with **`"type": "stdio"`**.

- **Config file locations**:
  - **Windows (User)**: `%APPDATA%\Code\User\mcp.json`
  - **macOS (User)**: `~/Library/Application Support/Code/User/mcp.json`
  - **Linux (User)**: `~/.config/Code/User/mcp.json`
  - **Workspace**: `.vscode/mcp.json`
- **Automatic setup**:
  ```bash
  sci-verifier-config --target vscode
  ```
- **Manual JSON snippet**:
  ```json
  {
    "servers": {
      "sci-verifier": {
        "type": "stdio",
        "command": "uv",
        "args": ["--directory", "/path/to/sci_verifier_mcp", "run", "sci-verifier-mcp"],
        "env": {
          "MP_API_KEY": "",
          "CROSSREF_MAILTO": "sci-verifier@example.com"
        }
      }
    }
  }
  ```

---

### 3.5 Cursor, Windsurf, Cline, Roo Code, OpenCode, Zed & Continue.dev

| Client | Exact Config Path(s) | JSON Key / Schema | CLI Command |
|---|---|---|---|
| **Cursor** | `~/.cursor/mcp.json`, `<repo>/.cursor/mcp.json` | `"mcpServers"` dict (`{"command", "args", "env"}`) | `sci-verifier-config --target cursor` |
| **Windsurf** | `~/.codeium/windsurf/mcp_config.json` | `"mcpServers"` dict (`{"command", "args", "env"}`) | `sci-verifier-config --target windsurf` |
| **Cline** | Win: `%APPDATA%\Code\User\globalStorage\saoudrizwan.claude-dev\settings\cline_mcp_settings.json`<br>macOS: `~/Library/Application Support/Code/User/globalStorage/saoudrizwan.claude-dev/settings/cline_mcp_settings.json`<br>Linux: `~/.config/Code/User/globalStorage/saoudrizwan.claude-dev/settings/cline_mcp_settings.json`<br>Workspace: `.cline/mcp.json` | `"mcpServers"` dict (`{"command", "args", "env", "disabled": false, "autoApprove": [...]}`) | `sci-verifier-config --target cline` |
| **Roo Code** | Win: `%APPDATA%\Code\User\globalStorage\rooveterinaryinc.roo-cline\settings\cline_mcp_settings.json`<br>macOS: `~/Library/Application Support/Code/User/globalStorage/rooveterinaryinc.roo-cline/settings/cline_mcp_settings.json`<br>Linux: `~/.config/Code/User/globalStorage/rooveterinaryinc.roo-cline/settings/cline_mcp_settings.json` | `"mcpServers"` dict (`{"command", "args", "env", "disabled": false, "autoApprove": [...]}`) | `sci-verifier-config --target roo` |
| **OpenCode** | `~/.config/opencode/mcp.json`, `<repo>/opencode.json` | `"mcp.servers"` dict (if `"mcp"` exists) or `"mcpServers"` dict | `sci-verifier-config --target opencode` |
| **Zed** | Win: `%APPDATA%\Zed\settings.json`<br>macOS: `~/Library/Application Support/Zed/settings.json`<br>Linux: `~/.config/zed/settings.json`<br>Workspace: `.zed/settings.json` | `"context_servers"` dict (`{"command": {"path", "args", "env"}}`) | `sci-verifier-config --target zed` |
| **Continue.dev** | `~/.continue/config.json` | `"mcpServers"` list (`[{"name": "sci-verifier", "command", "args", "env"}]`) | `sci-verifier-config --target continue` |
