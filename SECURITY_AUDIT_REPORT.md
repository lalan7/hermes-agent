# Hermes Agent — Full Security Audit Report

**Date:** 2026-06-17  
**Target:** NousResearch/hermes-agent (main)  
**Method:** Static analysis, 20+ regex pattern scans across Python/shell/config files  
**Scope:** All non-test source files excluding `.git/`, `node_modules/`, `.venv/`, `__pycache__/`

---

## Executive Summary

| Severity | Count | Status |
|----------|-------|--------|
| HIGH | 5 | Action required |
| MEDIUM | 8 | Review required |
| LOW | 9 | Informational |

**Overall assessment:** The codebase is **well-configured** for secrets management — no hardcoded AWS keys, LLM API keys, database credentials, or SSH keys. Most network calls use env vars / config files. However, there are **5 HIGH severity findings** that need attention, primarily `shell=True` subprocess calls and pickle deserialization with user-controlled input.

---

## HIGH Severity Findings

### H1: `shell=True` in MCP Catalog Installer — Command Injection
- **File:** `hermes_cli/mcp_catalog.py:367`
- **Pattern:** `subprocess.run(cmd, cwd=str(cwd), shell=True)`
- **Impact:** User-provided MCP catalog entries flow through `shell=True` subprocess. A malicious catalog entry with shell metacharacters (`;`, `&&`, `$()`) executes arbitrary commands on the host.
- **Fix:** Replace `shell=True` with `shell=False` and pass arguments as a list. Validate/catalog entries before execution.

### H2: `shell=True` in CUA Driver Install
- **File:** `hermes_cli/tools_config.py:812`
- **Pattern:** `subprocess.run(install_cmd, shell=True, timeout=300)`
- **Impact:** User-provided install command runs with shell=True. Injection vector.
- **Fix:** Use `shell=False` with argument list. Parse and validate command components separately.

### H3: `shell=True` in Transcription Tool Command Template
- **File:** `tools/transcription_tools.py:1236`
- **Pattern:** `subprocess.run(command, shell=True, check=True, capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)`
- **Impact:** Env var `LOCAL_STT_COMMAND_ENV` template is expanded via f-string then passed to `shell=True`. Any special characters in the template are interpreted as shell commands.
- **Fix:** Parse template into list of arguments. Set `shell=False`.

### H4: Unsafe `yaml.load()` Without Loader
- **File:** `hermes_cli/xai_retirement.py:207`
- **Pattern:** `doc = yaml.load(fh)`
- **Impact:** `yaml.load()` without Loader allows arbitrary code execution during deserialization. If the YAML file comes from any network source or user input, it's a RCE vector.
- **Fix:** Replace with `yaml.safe_load(fh)`.

### H5: Pickle Deserialization of User-Provided Snapshots
- **File:** `optional-skills/research/darwinian-evolver/scripts/show_snapshot.py:59,62`
- **Pattern:** `pickle.loads(args.snapshot.read_bytes())`
- **Impact:** `pickle.loads()` is equivalent to running arbitrary Python code. While gated by `--i-trust-this-file`, the skill is user-installed and the snapshot file can be from any source.
- **Fix:** Migrate to JSON format. If pickle must be retained, add content hash verification + allowlist of trusted sources.

---

## MEDIUM Severity Findings

### M1: Dynamic `importlib` on Filesystem-Discovered Modules
- **Files:** `plugins/context_engine/__init__.py:127-161`, `plugins/memory/__init__.py:241-277`
- **Pattern:** `spec_from_file_location()` + `module_from_spec()` on files found via filesystem scan
- **Impact:** Any `.py` file placed in the plugins/memory directory is auto-loaded and executed. An attacker with filesystem write access can inject arbitrary code.
- **Mitigation:** Plugin directory is typically user-controlled. This is by design, but document the security boundary clearly.

### M2: Dynamic `importlib.import_module()` on `tools/*.py`
- **File:** `agent/registry.py:70`
- **Pattern:** Dynamic module import based on filesystem scan
- **Impact:** Same class of vulnerability — filesystem writes → code execution.
- **Mitigation:** Add module name validation (allowlist of known tools).

### M3: Web Server `rmtree` on User-Supplied Paths
- **File:** `hermes_cli/web_server.py:1523` (mentioned by subagent)
- **Pattern:** `shutil.rmtree()` with potentially user-controlled path
- **Impact:** Path traversal via web server endpoint could delete arbitrary directories.
- **Fix:** Validate path is within expected directory before `rmtree()`.

### M4: Cron Scheduler Executing User Scripts
- **File:** `cron/scheduler.py:972`
- **Pattern:** Cron jobs run user-provided scripts
- **Impact:** By design — users provide the scripts. Security boundary is trust. Document accordingly.
- **Mitigation:** Consider sandboxing (namespace/cgroup/seccomp) for untrusted cron jobs.

### M5: Google OAuth 2.0 Client Credentials Hardcoded
- **File:** `agent/google_oauth.py:88-96`
- **Pattern:** Hardcoded Google OAuth client ID + secret suffix
- **Impact:** These are Google's documented public desktop OAuth credentials (from gemini-cli), but shipping live credentials in source is bad practice. Users cannot rotate their own credentials.
- **Fix:** Externalize to env var `GOOGLE_OAUTH_CLIENT_ID` / `GOOGLE_OAUTH_CLIENT_SECRET` with fallback to hardcoded values.

### M6: Duplicate Nous Portal URL Constants
- **Files:** Multiple files (3 locations)
- **Pattern:** Hardcoded internal URLs
- **Impact:** Medium — could be used for phishing or redirect attacks if an attacker controls the endpoint.
- **Fix:** Use env var for portal URL configuration.

### M7: CI Token References in Documentation
- **Pattern:** CI workflow references to tokens
- **Impact:** Low — documentation artifacts, but could leak if repos are made public.
- **Fix:** Ensure all CI secrets use `${{ secrets.* }}` references.

### M8: Browser Tool URL Injection Surface
- **File:** `tools/browser_tool.py` (multiple lines)
- **Pattern:** `requests.get/post` with URL from browser navigation
- **Impact:** Agent-controlled navigation to arbitrary URLs. Could be used for SSRF if combined with internal network access.
- **Mitigation:** Already has `allow_redirects=True` in some places. Consider adding internal IP blocking.

---

## LOW Severity Findings

### L1: `os.system("clear")` — Harmless
- **File:** `cli.py:10646`
- **Impact:** Trivial — only clears terminal. No security risk.

### L2: `godmode/` Scripts — Intentional (Red-Teaming)
- **Files:** `optional-skills/security/godmode/scripts/*.py`
- **Pattern:** `exec(open(...).read())` — intentional RCE for security testing
- **Impact:** Intentionally dangerous — this is a red-teaming skill. Document as such.

### L3: `.env.example` Placeholder Values
- **Files:** `.env.example`
- **Impact:** All values are clearly placeholders (`your-key-here`). No real secrets.

### L4: Docker Example Env Vars
- **Files:** Dockerfiles, docker-compose
- **Impact:** Example values only, excluded from git.

### L5: `"aws-sdk"` / `"no-key-required"` Marker Strings
- **Impact:** These are pattern-matching sentinels in tests/config, not real credentials.

### L6: `__import__()` Package Probes
- **Files:** `doctor.py`, `tools_config.py`, `setup.py`
- **Impact:** Import checks for feature detection (is X package installed?). Safe.

### L7: LINE API URL Formatting
- **File:** `plugins/platforms/line/adapter.py:508`
- **Pattern:** `LINE_CONTENT_URL_FMT.format(message_id=message_id)`
- **Impact:** Uses predefined template from LINE's official API spec. Safe.

### L8: SEC EDGAR URL Formatting
- **File:** `optional-skills/research/osint-investigation/scripts/fetch_sec_edgar.py:94`
- **Pattern:** `SUBMISSIONS_URL.format(cik=cik)`
- **Impact:** Public API, validated input (CIK number). Safe.

### L9: Security Guidance Plugin — Documentation Only
- **Files:** `plugins/security-guidance/__init__.py`, `plugins/security-guidance/patterns.py`
- **Impact:** These files document security patterns. They do NOT execute them. They are the reference library for what to watch for.

---

## Taint Analysis — Highest Risk Data Flows

### Flow 1: User Config → MCP Catalog → Shell Execution (HIGH)
```
User provides MCP catalog entry
  → parsed into config.yaml
  → fed to mcp_catalog.py:367 subprocess.run(cmd, shell=True)
  → Arbitrary command execution on host
```

### Flow 2: Env Var → Transcription Command → Shell (HIGH)
```
User sets LOCAL_STT_COMMAND_ENV env var
  → templated into f-string command
  → fed to transcription_tools.py:1236 subprocess.run(command, shell=True)
  → Arbitrary command execution on host
```

### Flow 3: User File → Pickle Deserialization → RCE (HIGH)
```
User provides snapshot file (--i-trust-this-file)
  → show_snapshot.py: pickle.loads(file.read_bytes())
  → Arbitrary code execution in user's context
```

### Flow 4: User-Placed .py → importlib → Code Execution (MEDIUM)
```
Attacker places .py file in plugins/ or tools/ directory
  → context_engine/memory/registry auto-discovers via filesystem scan
  → importlib.util.spec_from_file_location() + module_from_spec()
  → Arbitrary code execution on agent startup
```

---

## Positives

| Area | Status |
|------|--------|
| AWS keys | ✅ Uses boto3 credential chain, no hardcoded keys |
| LLM API keys | ✅ All via env vars / config files |
| Database credentials | ✅ No hardcoded DB passwords |
| SSH keys | ✅ No private keys in source |
| Bot tokens (Telegram/Discord) | ✅ All via config |
| CI/CD secrets | ✅ Properly uses `${{ secrets.* }}` |
| `.env` files | ✅ Properly `.gitignore`d |
| SSL verification | ✅ `requests.verify` used in model_metadata.py |

---

## Remediation Priority

| Priority | Finding | Effort |
|----------|---------|--------|
| **P0** | H1: MCP catalog `shell=True` | ~2h |
| **P0** | H2: CUA driver `shell=True` | ~2h |
| **P0** | H3: Transcription `shell=True` | ~2h |
| **P1** | H4: `yaml.load()` unsafe | ~15m |
| **P1** | H5: Pickle deserialization | ~4h (format migration) |
| **P2** | M5: OAuth credentials externalized | ~1h |
| **P2** | M3: Web server path traversal | ~2h |
| **P3** | M1/M2: Module import allowlist | ~4h |

---

## Scan Commands Used

```bash
# Secrets
grep -rn 'AKIA\|aws_secret\|api_key\|client_secret\|BEGIN.*PRIVATE KEY\|password=' --include='*.py' --include='*.yaml' --include='*.yml' --include='*.toml' | grep -v 'tests/' | grep -v 'security-guidance'

# Dangerous execution
grep -rn 'eval(\|exec(' --include='*.py' | grep -v 'tests/' | grep -v 'security-guidance'
grep -rn 'os\.system\|os\.popen' --include='*.py' | grep -v 'tests/'
grep -rn 'shell=True' --include='*.py' | grep -v 'tests/'
grep -rn 'pickle\.' --include='*.py' | grep -v 'tests/' | grep -v 'security-guidance'
grep -rn 'yaml\.load' --include='*.py' | grep -v 'yaml.safe_load\|Loader=\|tests/'
grep -rn 'subprocess' --include='*.py' -l | grep -v 'tests/'

# Network / injection
grep -rn 'requests\.\(get\|post\|put\|delete\|patch\|head\)' --include='*.py' | grep -v 'tests/'
grep -rn 'importlib' --include='*.py' | grep -v 'tests/'
grep -rn 'rmtree\|unlink' --include='*.py' | grep -v 'tests/'
grep -rn 'f".*{.*}"' --include='*.py' | grep -i 'url\|http' | grep -v 'tests/'
```

---

*Report generated by automated static analysis + manual review. All file paths relative to repository root.*
