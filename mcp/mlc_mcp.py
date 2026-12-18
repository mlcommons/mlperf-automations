"""General MCP server for mlcflow (MLC) automation repos, e.g. mlperf-automations.

Explains how mlcflow works (concepts, conventions, live `mlc`/`mlcr --help`), and discovers, builds,
launches and tracks `mlcr`/`mlcre` runs for scripts in a repo and its meta.yaml dependency repos.
Other repos can extend it (import this module, add tools on `mcp`, append to ON_CONFIGURE).

    python mlc_mcp.py stdio [--repo <MLC repo>]        # local, per-user; runs execute as you
    python mlc_mcp.py add-token <user>                 # bearer token for the shared HTTP server
    python mlc_mcp.py serve --host 127.0.0.1 --port 8765 [--repo <MLC repo>]
"""
import argparse
import contextvars
import hmac
import ipaddress
import json
import os
import pwd
import re
import secrets
import shlex
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import uvicorn
import yaml
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations

def _env(name, default=""):
    return os.environ.get(f"MLC_MCP_{name}", os.environ.get(f"AOCC_MCP_{name}", default))


CORE_REPO = Path(__file__).resolve().parent.parent
REPO = Path(_env("REPO", str(CORE_REPO)))
MLC_REPOS = Path(os.environ.get("MLC_REPOS", Path.home() / "MLC" / "repos"))
# Comma-separated extra repo paths; by default dependencies come from the repo's meta.yaml deps via MLC repos.json.
DEP_REPOS_OVERRIDE = _env("DEP_REPOS")
SCRIPT_CACHE_SECS = 60
MLC_BIN = Path(_env("MLC_BIN", str(Path.home() / "mlcflow" / "bin")))
RUNS_DIR = Path(_env("RUNS_DIR", str(Path.home() / ".mlc-mcp" / "runs")))
TOKENS_FILE = Path(_env("TOKENS_FILE", str(Path.home() / ".mlc-mcp" / "tokens.json")))
# Hosts allowed as mlcre --remote_host (empty: remote runs disabled).
REMOTE_HOSTS = [h for h in _env("REMOTE_HOSTS").split(",") if h]
# Concurrent mlcre launches to one host as one user race on save,system,state's tmp-state.json.
REMOTE_STAGGER_SECS = int(_env("REMOTE_STAGGER_SECS", "180"))
CONFIRM_TTL_SECS = 600
# When set, runs execute as the requesting (token) user via `sudo -u <user> <helper>`; see mlc-mcp-exec.
RUN_AS_HELPER = _env("RUN_AS_HELPER")
SERVER_USER = pwd.getpwuid(os.getuid()).pw_name

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+-]{0,127}$")
INPUT_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
ENV_KEY_RE = re.compile(r"^env\.[A-Z][A-Z0-9_]{0,127}$")
USER_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,252}$")
RUN_ID_RE = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{6}$")
GENERIC_INPUTS = {"quiet", "fake_run", "v", "outdir", "new", "rerun"}

CURRENT_USER = contextvars.ContextVar("mlc_mcp_user", default="anonymous")
_pending = {}
_pending_lock = threading.Lock()
_launch_lock = threading.Lock()

GENERAL_INSTRUCTIONS = (
    "Start with mlc_guide() for how mlcflow works (actions/targets, scripts, variations, caching, deps, "
    "conventions), mlc_help() for live CLI help, and describe_script/mlc_help(script=...) for one script. "
    "Build commands with build_command; launch with launch_run (two-step: call without confirm_token to get a "
    "preview, show it to the user, then call again with the token); track with run_status/run_log. "
    "Never remove caches or repos on the user's behalf."
)
mcp = MCPServer(name="mlcflow", instructions=GENERAL_INSTRUCTIONS)
# Extensions set these before main(): IDENTITY overrides name/instructions; ON_CONFIGURE hooks run with the repo alias.
IDENTITY = {}
ON_CONFIGURE = []
READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=True)


# ---------------------------------------------------------------- script index

def _repo_alias(path):
    try:
        return (yaml.safe_load((Path(path) / "meta.yaml").read_text()) or {}).get("alias", Path(path).name)
    except (OSError, yaml.YAMLError):
        return Path(path).name


def _registered_repos():
    try:
        return [Path(p) for p in json.loads((MLC_REPOS / "repos.json").read_text())]
    except (OSError, ValueError):
        return []


def _repo_chain():
    """[(alias, path)] for REPO followed by its meta.yaml dependency repos (recursively), resolved via MLC repos.json."""
    if DEP_REPOS_OVERRIDE:
        extra = [Path(p) for p in DEP_REPOS_OVERRIDE.split(",") if p]
        return [(_repo_alias(p), p) for p in [REPO, *extra]]
    by_alias = {}
    for path in _registered_repos():
        by_alias.setdefault(_repo_alias(path), path)
    chain, seen, queue = [], set(), [REPO]
    while queue:
        path = queue.pop(0)
        alias = _repo_alias(path)
        if alias in seen:
            continue
        seen.add(alias)
        chain.append((alias, path))
        try:
            deps = (yaml.safe_load((path / "meta.yaml").read_text()) or {}).get("deps") or []
        except (OSError, yaml.YAMLError):
            deps = []
        for dep in deps:
            dep_path = by_alias.get(str(dep.get("url", "")))
            if dep_path:
                queue.append(dep_path)
    return chain


_script_cache = {"at": 0.0, "data": None}


def _load_scripts():
    """alias -> meta (with '_repo' set). Earlier repos in the chain win on alias clashes."""
    if _script_cache["data"] is not None and time.time() - _script_cache["at"] < SCRIPT_CACHE_SECS:
        return _script_cache["data"]
    scripts = {}
    for repo_alias, repo_path in _repo_chain():
        for meta_path in sorted((repo_path / "script").glob("*/meta.yaml")):
            try:
                meta = yaml.safe_load(meta_path.read_text()) or {}
            except yaml.YAMLError:
                continue
            if "alias" in meta and meta["alias"] not in scripts:
                meta["_repo"] = repo_alias
                scripts[meta["alias"]] = meta
    _script_cache.update(at=time.time(), data=scripts)
    return scripts


def _resolve_script(name):
    scripts = _load_scripts()
    if name in scripts:
        return name, scripts[name]
    wanted = {t.strip() for t in name.split(",") if t.strip()}
    matches = [a for a, m in scripts.items() if wanted and wanted <= set(m.get("tags", []))]
    if len(matches) == 1:
        return matches[0], scripts[matches[0]]
    if not matches:
        raise ToolError(f"No script with alias or tags '{name}'")
    raise ToolError(f"Tags '{name}' are ambiguous: {', '.join(matches)}")


def _variation_names(meta):
    return [k for k in meta.get("variations", {}) if "," not in k]


def _valid_variation(meta, var):
    for key in _variation_names(meta):
        if key == var or (key.endswith(".#") and var.startswith(key[:-1]) and len(var) > len(key) - 1):
            return True
    return False


def _flatten_desc(desc):
    if isinstance(desc, dict):
        return desc.get("desc", "")
    return str(desc or "")


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def list_scripts(query: str = "", repo: str = "") -> list[dict[str, Any]]:
    """List MLC scripts from the served repo and its dependency repos.
    Optional case-insensitive substring filter on alias/tags, and repo alias filter."""
    q = query.lower()
    out = []
    for alias, meta in _load_scripts().items():
        tags = meta.get("tags", [])
        if q and q not in alias.lower() and not any(q in t.lower() for t in tags):
            continue
        if repo and meta["_repo"] != repo:
            continue
        out.append({"alias": alias, "tags": tags, "category": meta.get("category", ""), "repo": meta["_repo"]})
    return out


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def list_repos() -> list[dict[str, Any]]:
    """MLC repos served here: the main repo first, then its dependency repos, with script counts."""
    counts = {}
    for meta in _load_scripts().values():
        counts[meta["_repo"]] = counts.get(meta["_repo"], 0) + 1
    out = []
    for alias, path in _repo_chain():
        try:
            branch = subprocess.run(["git", "-C", str(path), "branch", "--show-current"], capture_output=True,
                                    text=True, timeout=10).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            branch = ""
        out.append({"alias": alias, "path": str(path), "branch": branch, "scripts": counts.get(alias, 0)})
    return out


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def describe_script(script: str) -> dict[str, Any]:
    """Inputs (CLI flags, env var, description), variations (group/default) and default env of a script, by alias or comma-separated tags."""
    alias, meta = _resolve_script(script)
    descs = meta.get("input_description", {}) or {}
    inputs = [{"flag": f"--{k}", "env": v, "desc": _flatten_desc(descs.get(k))}
              for k, v in sorted((meta.get("input_mapping") or {}).items())]
    variations = []
    for name in _variation_names(meta):
        v = meta["variations"][name] or {}
        variations.append({k: val for k, val in {
            "name": name, "group": v.get("group"), "default": v.get("default"),
            "alias_of": v.get("alias"), "base": v.get("base"),
        }.items() if val})
    return {"alias": alias, "repo": meta["_repo"], "tags": meta.get("tags", []), "inputs": inputs,
            "variations": variations, "default_env": meta.get("default_env", {})}


# ---------------------------------------------------------------- command building

def _build_argv(script, variations, inputs, remote_host):
    alias, meta = _resolve_script(script)
    variations = variations or []
    inputs = inputs or {}
    for var in variations:
        var = var.lstrip("_")
        if not NAME_RE.match(var) or not _valid_variation(meta, var):
            raise ToolError(f"Unknown variation '{var}' for {alias}")
    mapping = meta.get("input_mapping") or {}
    opts = []
    for key, val in inputs.items():
        if not (ENV_KEY_RE.match(key) or (INPUT_KEY_RE.match(key) and (key in mapping or key in GENERIC_INPUTS))):
            raise ToolError(f"Unknown input '{key}' for {alias} (see describe_script)")
        if key == "remote_host":
            raise ToolError("Pass remote_host as its own argument")
        if isinstance(val, bool):
            opts.append(f"--{key}" if val else f"--{key}=no")
            continue
        sval = str(val)
        if len(sval) > 4000 or any(c in sval for c in "\n\r\x00"):
            raise ToolError(f"Invalid value for '{key}'")
        opts.append(f"--{key}={sval}")
    tag_str = ",".join(meta.get("tags", []) + [f"_{v.lstrip('_')}" for v in variations])
    if remote_host:
        if not HOST_RE.match(remote_host) or remote_host not in REMOTE_HOSTS:
            raise ToolError(f"remote_host must be one of: {', '.join(REMOTE_HOSTS)}")
        return alias, "mlcre", [tag_str, *opts, f"--remote_host={remote_host}"]
    return alias, "mlcr", [tag_str, *opts]


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def build_command(script: str, variations: list[str] | None = None, inputs: dict | None = None,
                  remote_host: str | None = None) -> dict[str, Any]:
    """Validate and render an mlcr (or mlcre when remote_host is set) command. Does not run anything.
    inputs maps flag names without '--' (e.g. {"version": "3.12", "quiet": true}) to values; use "env.MLC_X" keys for --env.MLC_X."""
    _, tool, args = _build_argv(script, variations, inputs, remote_host)
    return {"argv": [tool, *args], "command": shlex.join([tool, *args])}


# ---------------------------------------------------------------- runs

def _run_dir(run_id):
    if not RUN_ID_RE.match(run_id):
        raise ToolError("Invalid run_id")
    path = RUNS_DIR / run_id
    if not (path / "run.json").is_file():
        raise ToolError(f"No run {run_id}")
    return path


def _read_meta(path):
    return json.loads((path / "run.json").read_text())


def _write_meta(path, meta):
    tmp = path / "run.json.tmp"
    tmp.write_text(json.dumps(meta, indent=2))
    tmp.replace(path / "run.json")


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _run_as_user():
    """Unix user runs execute as: the token user in run-as mode, else the server's own user."""
    if not RUN_AS_HELPER:
        return SERVER_USER
    user = CURRENT_USER.get()
    try:
        ok = USER_RE.match(user) and pwd.getpwnam(user).pw_uid >= 1000
    except KeyError:
        ok = False
    if not ok:
        raise ToolError(f"Token user '{user}' is not a local login on this host; runs must execute as a real user")
    return user


def _helper(user, *args, timeout=60):
    res = subprocess.run(["sudo", "-n", "-H", "-u", user, RUN_AS_HELPER, *args],
                         capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    if res.returncode != 0:
        raise ToolError((res.stderr or res.stdout).strip()[-500:] or f"helper exited {res.returncode}")
    return res.stdout


def _recent_remote_launch(host, run_as):
    if not RUNS_DIR.is_dir():
        return None
    now = time.time()
    for path in RUNS_DIR.iterdir():
        try:
            meta = _read_meta(path)
        except (OSError, ValueError):
            continue
        if (meta.get("remote_host") == host and meta.get("run_as", SERVER_USER) == run_as
                and now - meta.get("started_epoch", 0) < REMOTE_STAGGER_SECS):
            return int(REMOTE_STAGGER_SECS - (now - meta["started_epoch"]))
    return None


def _start(tool, args, remote_host, user, run_as):
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)
    if RUN_AS_HELPER:
        argv = ["sudo", "-n", "-H", "-u", run_as, RUN_AS_HELPER, "run", run_id, tool, *args]
    else:
        argv = [str(MLC_BIN / tool), *args]
    path = RUNS_DIR / run_id
    path.mkdir(parents=True)
    env = dict(os.environ)
    env["PATH"] = f"{MLC_BIN}{os.pathsep}{env.get('PATH', '')}"
    env["VIRTUAL_ENV"] = str(MLC_BIN.parent)
    log = open(path / "output.log", "wb")
    proc = subprocess.Popen(argv, cwd=path, stdout=log, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, env=env, start_new_session=True)
    log.close()
    meta = {"run_id": run_id, "argv": argv, "command": shlex.join([tool, *args]), "user": user, "run_as": run_as,
            "remote_host": remote_host, "pid": proc.pid, "started": datetime.now(timezone.utc).isoformat(),
            "started_epoch": time.time(), "exit_code": None}
    _write_meta(path, meta)

    def _wait():
        rc = proc.wait()
        m = _read_meta(path)
        m["exit_code"] = rc
        m["finished"] = datetime.now(timezone.utc).isoformat()
        _write_meta(path, m)

    threading.Thread(target=_wait, daemon=True).start()
    return meta


def _issue_confirmation(action, payload, preview):
    token = secrets.token_urlsafe(16)
    with _pending_lock:
        now = time.time()
        for t in [t for t, p in _pending.items() if p["expires"] < now]:
            del _pending[t]
        _pending[token] = {"action": action, "payload": payload, "user": CURRENT_USER.get(),
                           "expires": now + CONFIRM_TTL_SECS}
    return {"status": "confirmation_required", "preview": preview, "confirm_token": token,
            "expires_in_secs": CONFIRM_TTL_SECS,
            "next_step": "Show the preview to the user; if they approve, call again with confirm_token."}


def _consume_confirmation(token, action, payload):
    with _pending_lock:
        pending = _pending.pop(token, None)
    if (not pending or pending["expires"] < time.time() or pending["action"] != action
            or pending["payload"] != payload or pending["user"] != CURRENT_USER.get()):
        raise ToolError("Invalid or expired confirm_token, or the request changed since the preview")


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True, open_world_hint=True), structured_output=True)
def launch_run(script: str, variations: list[str] | None = None, inputs: dict | None = None,
               remote_host: str | None = None, confirm_token: str | None = None) -> dict[str, Any]:
    """Launch an mlcr/mlcre run in the background on the MCP host (as the requesting user in run-as mode).
    Two-step: without confirm_token returns a preview and token; call again with identical arguments plus the token to launch."""
    alias, tool, args = _build_argv(script, variations, inputs, remote_host)
    run_as = _run_as_user()
    if confirm_token is None:
        if RUN_AS_HELPER:
            _helper(run_as, "check", _repo_alias(REPO))
        preview = {"script": alias, "command": shlex.join([tool, *args]), "remote_host": remote_host,
                   "requested_by": CURRENT_USER.get(), "runs_as": run_as}
        return _issue_confirmation("launch", [tool, *args], preview)
    _consume_confirmation(confirm_token, "launch", [tool, *args])
    with _launch_lock:
        if remote_host:
            wait = _recent_remote_launch(remote_host, run_as)
            if wait:
                raise ToolError(f"Another run was launched to {remote_host} recently; retry in ~{wait}s "
                                 "(concurrent mlcre launches race on tmp-state.json)")
        meta = _start(tool, args, remote_host, CURRENT_USER.get(), run_as)
    return {"status": "launched", "run_id": meta["run_id"], "pid": meta["pid"], "runs_as": run_as,
            "command": meta["command"]}


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True), structured_output=True)
def cancel_run(run_id: str, confirm_token: str | None = None) -> dict[str, Any]:
    """Stop a run launched by this server (SIGTERM to its process group). Two-step like launch_run."""
    path = _run_dir(run_id)
    meta = _read_meta(path)
    if meta.get("exit_code") is not None or not _alive(meta["pid"]):
        return {"status": "not_running", "run_id": run_id}
    run_as = meta.get("run_as", SERVER_USER)
    if run_as != SERVER_USER and CURRENT_USER.get() != meta.get("user"):
        raise ToolError(f"Only {meta.get('user')} can cancel this run")
    if confirm_token is None:
        return _issue_confirmation("cancel", run_id, {"run_id": run_id, "command": meta["command"],
                                                      "launched_by": meta.get("user")})
    _consume_confirmation(confirm_token, "cancel", run_id)
    if run_as != SERVER_USER:
        _helper(run_as, "kill", str(meta["pid"]))
    else:
        os.killpg(meta["pid"], signal.SIGTERM)
    return {"status": "signalled", "run_id": run_id,
            "note": "Remote SLURM jobs may keep running; check squeue and scancel if needed."}


def _summarize_log(text):
    lines = text.splitlines()
    dashboards = sorted(set(re.findall(r"Dashboard URL:\s*(\S+)", text)))
    errors = [l for l in lines if ("ERROR]" in l or l.startswith("Error")) and "[sudo] password" not in l]
    table = [l for l in lines if l.startswith("|") or l.startswith("+")]
    return {"dashboard_urls": dashboards, "errors": errors[-10:], "result_table": table[-60:]}


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def run_status(run_id: str) -> dict[str, Any]:
    """State of a launched run: running/finished/unknown, exit code, dashboard URLs, recent errors and result table."""
    path = _run_dir(run_id)
    meta = _read_meta(path)
    if meta.get("exit_code") is not None:
        state = "finished" if meta["exit_code"] == 0 else "failed"
    elif _alive(meta["pid"]):
        state = "running"
    else:
        state = "unknown (process gone; server restarted before it finished)"
    log = (path / "output.log")
    text = log.read_text(errors="replace") if log.exists() else ""
    return {"run_id": run_id, "state": state, **{k: meta.get(k) for k in
            ("command", "user", "remote_host", "started", "finished", "exit_code")}, **_summarize_log(text)}


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def list_runs(limit: int = 20) -> list[dict[str, Any]]:
    """Most recent runs launched through this server."""
    if not RUNS_DIR.is_dir():
        return []
    out = []
    for path in sorted(RUNS_DIR.iterdir(), reverse=True)[:max(1, min(limit, 200))]:
        try:
            meta = _read_meta(path)
        except (OSError, ValueError):
            continue
        running = meta.get("exit_code") is None and _alive(meta["pid"])
        out.append({"run_id": meta["run_id"], "user": meta.get("user"), "started": meta.get("started"),
                    "exit_code": meta.get("exit_code"), "running": running, "command": meta["command"]})
    return out


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def run_log(run_id: str, tail: int = 100, contains: str = "") -> dict[str, Any]:
    """Last lines of a run's console log, optionally only lines containing a substring (case-insensitive)."""
    path = _run_dir(run_id)
    lines = (path / "output.log").read_text(errors="replace").splitlines()
    if contains:
        lines = [l for l in lines if contains.lower() in l.lower()]
    tail = max(1, min(tail, 2000))
    return {"run_id": run_id, "total_lines": len(lines), "lines": [l[:2000] for l in lines[-tail:]]}


# ---------------------------------------------------------------- mlcflow knowledge

HELP_TARGETS = {"script", "cache", "repo"}
# Only read-only actions: --help on mutating actions (rm, pull, add, mv, cp, prune) is not offered.
HELP_ACTIONS = {"run", "find", "search", "show", "list", "docker", "apptainer"}
CACHE_TAGS_RE = re.compile(r"^[A-Za-z0-9_.,+-]{1,300}$")
GUIDE_FILES = {"agents": "AGENTS.md", "getting-started": "docs/getting-started.md", "flow": "flow.md",
               "readme": "README.md"}
_LOG_PREFIX_RE = re.compile(r"^\[\d{4}-\d\d-\d\d [\d:,]+ [\w.]+\s*:\s*\d+ (INFO|WARN|WARNING) \] - ")


def _mlc(argv, timeout=120):
    env = dict(os.environ)
    env["PATH"] = f"{MLC_BIN}{os.pathsep}{env.get('PATH', '')}"
    with tempfile.TemporaryDirectory(prefix="mlc-mcp-") as tmp:
        res = subprocess.run([str(MLC_BIN / argv[0]), *argv[1:]], cwd=tmp, env=env, capture_output=True,
                             text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    lines = [_LOG_PREFIX_RE.sub("", l) for l in (res.stdout + res.stderr).splitlines()
             if "Tip: Run 'mlc pull repo'" not in l and "has local changes" not in l]
    return res.returncode, "\n".join(lines).strip()


def _guide_sections():
    """[(doc, title, text)] for each '## ' section of the guide files in the general (mlperf-automations) repo."""
    out = []
    for doc, rel in GUIDE_FILES.items():
        path = CORE_REPO / rel
        if not path.is_file():
            continue
        text = path.read_text(errors="replace")
        parts = re.split(r"(?m)^## ", text)
        if len(parts) == 1:
            out.append((doc, doc, text))
            continue
        for part in parts[1:]:
            title, _, body = part.partition("\n")
            out.append((doc, title.strip(), "## " + part))
    return out


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def mlc_guide(section: str = "") -> dict[str, Any]:
    """How mlcflow works: architecture, execution lifecycle, script anatomy (meta.yaml, customize.py, run.sh),
    environment variables, commands and run options, conventions, pitfalls. Without 'section' lists the sections;
    'section' matches a section title (case-insensitive substring), e.g. 'Commands', 'Conventions', 'pitfalls'."""
    sections = _guide_sections()
    if not sections:
        raise ToolError(f"No guide files found in {CORE_REPO}")
    if not section:
        return {"repo": str(CORE_REPO), "sections": [f"{d}: {t}" for d, t, _ in sections]}
    want = section.lower().split(":", 1)[-1].strip()
    hits = [(d, t, x) for d, t, x in sections if want in t.lower()]
    if not hits:
        raise ToolError(f"No section matching '{section}'; call mlc_guide() to list them")
    return {"matches": [{"doc": d, "section": t, "content": x[:60000]} for d, t, x in hits[:3]]}


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def mlc_help(target: str = "", action: str = "", script: str = "") -> dict[str, Any]:
    """Live mlcflow CLI help. No args: `mlc --help` (actions and targets). target (script|cache|repo):
    `mlc <target> --help`; plus action (run|find|search|show|list|docker|apptainer): `mlc <action> <target> --help`,
    e.g. action='run', target='script' lists generic run options. script (alias or tags): `mlcr <tags> --help`
    with that script's run command, inputs and variations."""
    if script:
        alias, meta = _resolve_script(script)
        argv = ["mlcr", ",".join(meta.get("tags", [alias])), "--help"]
    elif target:
        if target not in HELP_TARGETS:
            raise ToolError(f"target must be one of {sorted(HELP_TARGETS)}")
        if action and action not in HELP_ACTIONS:
            raise ToolError(f"action must be one of {sorted(HELP_ACTIONS)}")
        argv = ["mlc", action, target, "--help"] if action else ["mlc", target, "--help"]
    else:
        if action:
            raise ToolError("action needs a target")
        argv = ["mlc", "--help"]
    rc, out = _mlc(argv)
    return {"command": shlex.join(argv), "exit_code": rc, "help": out[:100000]}


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def find_cache(tags: str) -> dict[str, Any]:
    """Read-only `mlc find cache --tags=<tags>`: cached script outputs (installed tools, downloads) matching tags."""
    if not CACHE_TAGS_RE.match(tags):
        raise ToolError("tags must be comma-separated tag names, e.g. get,gcc")
    rc, out = _mlc(["mlc", "find", "cache", f"--tags={tags}"])
    paths = [l.split("Item path:", 1)[1].strip() for l in out.splitlines() if "Item path:" in l]
    return {"tags": tags, "entries": paths, "note": "" if paths else out[-500:]}


@mcp.resource("mlcflow://guide/agents", mime_type="text/markdown",
              description="mlcflow / mlperf-automations reference: architecture, script anatomy, commands, conventions")
def agents_guide_resource() -> str:
    path = CORE_REPO / "AGENTS.md"
    return path.read_text(errors="replace") if path.is_file() else "AGENTS.md not found"


@mcp.prompt(description="Find and run an MLC script the right way")
def mlc_task(goal: str) -> str:
    return (f"Goal: {goal}\n\nSteps: 1) mlc_guide('Commands') and mlc_guide('Conventions') if unsure how mlcflow "
            "works; 2) list_scripts(query=...) to find candidate scripts; 3) describe_script or "
            "mlc_help(script=...) for inputs and variations; 4) build_command and show it to the user; "
            "5) only after the user agrees, launch_run, show the preview, then confirm with the returned token; "
            "6) track with run_status/run_log. Use find_cache to see what is already installed. "
            "Never remove caches or repos.")


# ---------------------------------------------------------------- HTTP + auth

def _load_tokens():
    if not TOKENS_FILE.exists():
        return {}
    mode = TOKENS_FILE.stat().st_mode
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        sys.exit(f"{TOKENS_FILE} must not be group/other accessible (chmod 600)")
    users = json.loads(TOKENS_FILE.read_text())
    return {tok: user for user, tok in users.items()}


class BearerAuth:
    def __init__(self, app, tokens):
        self.app, self.tokens = app, tokens

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or self.tokens is None:
            return await self.app(scope, receive, send)
        header = dict(scope.get("headers") or []).get(b"authorization", b"").decode("latin-1")
        presented = header[7:].strip() if header.lower().startswith("bearer ") else ""
        user = None
        for tok, name in self.tokens.items():
            if presented and hmac.compare_digest(presented, tok):
                user = name
        if user is None:
            await send({"type": "http.response.start", "status": 401,
                        "headers": [(b"content-type", b"application/json"), (b"www-authenticate", b"Bearer")]})
            await send({"type": "http.response.body", "body": b'{"error":"unauthorized"}'})
            return
        token = CURRENT_USER.set(user)
        try:
            await self.app(scope, receive, send)
        finally:
            CURRENT_USER.reset(token)


def _is_loopback(host):
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host == "localhost"


def cmd_add_token(args):
    if not USER_RE.match(args.user):
        sys.exit("Invalid user name")
    TOKENS_FILE.parent.mkdir(parents=True, exist_ok=True)
    users = json.loads(TOKENS_FILE.read_text()) if TOKENS_FILE.exists() else {}
    users[args.user] = secrets.token_urlsafe(32)
    fd = os.open(TOKENS_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(users, f, indent=2)
    os.chmod(TOKENS_FILE, 0o600)
    print(users[args.user])


def cmd_serve(args):
    _configure_for_repo(args.repo)
    tokens = _load_tokens()
    if not tokens:
        if not args.allow_no_auth or not _is_loopback(args.host):
            sys.exit(f"No tokens in {TOKENS_FILE}. Run 'add-token <user>' (--allow-no-auth only works on loopback).")
        tokens = None
    allowed = [h for h in (args.allowed_hosts or "").split(",") if h]
    security = TransportSecuritySettings(enable_dns_rebinding_protection=bool(allowed),
                                         allowed_hosts=allowed, allowed_origins=[])
    app = mcp.streamable_http_app(stateless_http=True, json_response=True,
                                  transport_security=security, host=args.host)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    uvicorn.run(BearerAuth(app, tokens), host=args.host, port=args.port,
                ssl_certfile=args.ssl_certfile, ssl_keyfile=args.ssl_keyfile)


def _configure_for_repo(repo_arg):
    global REPO
    if repo_arg:
        REPO = Path(repo_arg).expanduser().resolve()
    if not (REPO / "meta.yaml").is_file():
        sys.exit(f"{REPO} is not an MLC repo (no meta.yaml)")
    alias = _repo_alias(REPO)
    deps = ", ".join(a for a, _ in _repo_chain()[1:]) or "none"
    mcp._lowlevel_server.name = IDENTITY.get("name", alias)
    mcp._lowlevel_server.instructions = IDENTITY.get(
        "instructions", f"Tools for the {alias} MLC repo (dependency repos: {deps}). " + GENERAL_INSTRUCTIONS)
    for hook in ON_CONFIGURE:
        hook(alias)


def cmd_stdio(args):
    if RUN_AS_HELPER:
        sys.exit("MLC_MCP_RUN_AS_HELPER is for the shared HTTP server; unset it for stdio")
    _configure_for_repo(args.repo)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    CURRENT_USER.set(SERVER_USER)
    mcp.run("stdio")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("stdio", help="run over stdio for a single local user (no auth)")
    p.add_argument("--repo", default="", help="MLC repo to serve (default: the repo containing this file)")
    p.set_defaults(func=cmd_stdio)
    p = sub.add_parser("add-token", help="create/rotate a bearer token for a user")
    p.add_argument("user")
    p.set_defaults(func=cmd_add_token)
    p = sub.add_parser("serve", help="run the streamable HTTP server")
    p.add_argument("--repo", default="", help="MLC repo to serve (default: the repo containing this file)")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--allowed-hosts", default="", help="comma-separated Host header values (enables DNS-rebinding protection)")
    p.add_argument("--allow-no-auth", action="store_true", help="loopback only")
    p.add_argument("--ssl-certfile")
    p.add_argument("--ssl-keyfile")
    p.set_defaults(func=cmd_serve)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
