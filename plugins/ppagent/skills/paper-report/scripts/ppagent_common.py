"""Shared helpers for the ppagent skill scripts.

Standard library only, Python 3.9+. Every script in this folder imports this
module, so it must stay dependency-free: the scripts run inside whatever Python
the coding agent finds on PATH.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, NoReturn, Optional

VERSION = "2.0.0"
USER_AGENT = f"ppagent/{VERSION} (+https://github.com/AutoPhd-org/your-paper-reading-agent)"

SCRIPTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPTS_DIR.parent
ASSETS_DIR = SKILL_DIR / "assets"
PLUGIN_ROOT = SKILL_DIR.parent.parent

PAPER_TYPES = (
    "method",
    "analysis",
    "empirical",
    "benchmark",
    "survey",
    "framework",
    "position",
    "application",
)
MODES = ("deep", "standard")

PROJECT_CONFIG_NAME = ".ppagent.json"

DEFAULT_SETTINGS: dict[str, Any] = {
    # Where reports go. Relative paths resolve against the working directory
    # (or against the directory of the .ppagent.json that sets them).
    "output_dir": "paper-reports",
    "language": "English",
    # auto: route by paper type (deep_read_types get the 12-question deep read).
    "mode": "auto",
    "deep_read_types": ["method", "analysis", "empirical"],
    # How many figure images fetch_paper.py downloads per paper.
    "max_figures": 12,
    "profile": "~/.config/ppagent/profile.md",
    "daily": {
        # "trending" = Hugging Face trending papers; "date" = one day's list.
        "sort": "trending",
        "limit": 50,
        "max_reports": 5,
        "min_score": 0.6,
    },
    "github_pages": {
        "repo_path": "",
        "branch": "main",
        "remote": "origin",
        "subdir": "papers",
        "site_url": "",
        "site_title": "Paper Readings",
    },
}

# Keys holding filesystem paths, resolved relative to the config file that sets them.
_PATH_KEYS = (("output_dir",), ("profile",), ("github_pages", "repo_path"))

_ENV_OVERRIDES = {
    "PPAGENT_OUTPUT_DIR": "output_dir",
    "PPAGENT_LANGUAGE": "language",
    "PPAGENT_MODE": "mode",
}


class PpagentError(Exception):
    """An error with a message meant for the agent or user, not a traceback."""


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


def user_config_path() -> Path:
    explicit = os.environ.get("PPAGENT_CONFIG")
    if explicit:
        return Path(explicit).expanduser()
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base).expanduser() / "ppagent" / "config.json"


def project_config_path(start: Optional[Path] = None) -> Optional[Path]:
    """Return the nearest .ppagent.json in ``start`` or its parents."""
    current = (start or Path.cwd()).resolve()
    for directory in (current, *current.parents):
        candidate = directory / PROJECT_CONFIG_NAME
        if candidate.is_file():
            return candidate
    return None


def read_json_file(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PpagentError(f"{path} is not valid JSON: {exc}") from exc


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            deep_merge(base[key], value)
        else:
            base[key] = copy.deepcopy(value)
    return base


def _absolutize_paths(data: dict[str, Any], base_dir: Path, *, skip_output: bool) -> None:
    for key_path in _PATH_KEYS:
        if skip_output and key_path == ("output_dir",):
            continue
        holder: Any = data
        for key in key_path[:-1]:
            holder = holder.get(key) if isinstance(holder, dict) else None
        if not isinstance(holder, dict):
            continue
        value = holder.get(key_path[-1])
        if isinstance(value, str) and value:
            expanded = Path(value).expanduser()
            if not expanded.is_absolute():
                holder[key_path[-1]] = str(base_dir / expanded)


def load_settings(cwd: Optional[Path] = None) -> tuple[dict[str, Any], list[str]]:
    """Merge defaults < user config < project config < environment.

    Returns the settings and the list of sources that contributed.
    """
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    sources = ["defaults"]

    user_path = user_config_path()
    if user_path.is_file():
        data = read_json_file(user_path)
        if not isinstance(data, dict):
            raise PpagentError(f"{user_path} must contain a JSON object")
        # output_dir in the user config stays relative to each workspace.
        _absolutize_paths(data, user_path.parent, skip_output=True)
        deep_merge(settings, data)
        sources.append(str(user_path))

    project_path = project_config_path(cwd)
    if project_path and project_path.resolve() != user_path.resolve():
        data = read_json_file(project_path)
        if not isinstance(data, dict):
            raise PpagentError(f"{project_path} must contain a JSON object")
        _absolutize_paths(data, project_path.parent, skip_output=False)
        deep_merge(settings, data)
        sources.append(str(project_path))

    for env_name, key in _ENV_OVERRIDES.items():
        value = os.environ.get(env_name)
        if value:
            settings[key] = value
            sources.append(f"${env_name}")
    return settings, sources


def output_root(settings: dict[str, Any], override: Optional[str] = None) -> Path:
    raw = override or settings.get("output_dir") or DEFAULT_SETTINGS["output_dir"]
    return Path(raw).expanduser().resolve()


def ensure_outside_plugin(path: Path) -> None:
    """Refuse to write into the installed plugin (often read-only, always wrong)."""
    resolved = path.resolve()
    try:
        resolved.relative_to(PLUGIN_ROOT)
    except ValueError:
        return
    raise PpagentError(
        f"refusing to write into the plugin directory ({resolved}). Run the script "
        "from the user's workspace with its full path, or pass --out."
    )


# ---------------------------------------------------------------------------
# Paper ids and directory names
# ---------------------------------------------------------------------------

_NEW_ID_RE = re.compile(r"(?<![\w.])(\d{4}\.\d{4,5})(v\d+)?(?![\d])")
_OLD_ID_RE = re.compile(r"(?<![\w-])([a-z][a-z-]*(?:\.[A-Z]{2})?/\d{7})(v\d+)?(?!\d)")


def parse_paper_ref(ref: str) -> tuple[str, Optional[str]]:
    """Extract (arxiv_id, version) from an id, arXiv/HF/alphaXiv URL or DOI.

    >>> parse_paper_ref("https://arxiv.org/pdf/2606.01075v2.pdf")
    ('2606.01075', 'v2')
    """
    text = ref.strip().strip("<>\"'")
    text = re.sub(r"(?i)^arxiv:\s*", "", text)
    text = re.sub(r"(?i)arxiv\.(?=\d{4}\.\d)", "", text)  # DOI 10.48550/arXiv.2606.01075
    match = _NEW_ID_RE.search(text)
    if match:
        return match.group(1), match.group(2)
    match = _OLD_ID_RE.search(text)
    if match:
        return match.group(1), match.group(2)
    raise PpagentError(
        f"could not find an arXiv id in {ref!r}. Pass an id like 2606.01075 or an "
        "arxiv.org / huggingface.co/papers URL. For a paper title, find its id with "
        "search_papers.py first."
    )


def normalize_paper_id(ref: str) -> str:
    return parse_paper_ref(ref)[0]


def id_month(paper_id: str) -> Optional[datetime]:
    """The submission month encoded in a new-style id (2606.01075 -> 2026-06)."""
    match = re.match(r"^(\d{2})(\d{2})\.\d{4,5}$", paper_id)
    if not match:
        return None
    year, month = 2000 + int(match.group(1)), int(match.group(2))
    if 1 <= month <= 12:
        return datetime(year, month, 1)
    return None


def safe_dirname(title: str, published: Optional[datetime] = None) -> str:
    """Report folder name: ``YY-MM-Title-Words`` (same scheme as ppagent 0.x)."""
    name = re.sub(r"[^\w\s-]", "", title)
    name = re.sub(r"[\s_]+", "-", name.strip())
    name = re.sub(r"-{2,}", "-", name)
    name = name[:200].strip("-") or "untitled"
    if published:
        return f"{published.strftime('%y-%m')}-{name}"
    return name


def parse_date(value: Any) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        pass
    try:
        return datetime.strptime(text[:10], "%Y-%m-%d")
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Existing reports
# ---------------------------------------------------------------------------


def report_dirs(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    return sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))


def report_paper_id(directory: Path) -> Optional[str]:
    """The arXiv id a report folder belongs to (new paper.json or 0.x metadata.json)."""
    paper_json = directory / "paper.json"
    if paper_json.is_file():
        try:
            data = json.loads(paper_json.read_text(encoding="utf-8"))
            return str(data.get("id") or "") or None
        except (OSError, json.JSONDecodeError):
            return None
    legacy = directory / "metadata.json"
    if legacy.is_file():
        try:
            data = json.loads(legacy.read_text(encoding="utf-8"))
            return str((data.get("paper") or {}).get("id") or "") or None
        except (OSError, json.JSONDecodeError):
            return None
    return None


def find_report_dir(root: Path, paper_id: str) -> Optional[Path]:
    for directory in report_dirs(root):
        found = report_paper_id(directory)
        if found and normalize_or_none(found) == paper_id:
            return directory
    return None


def normalize_or_none(ref: str) -> Optional[str]:
    try:
        return normalize_paper_id(ref)
    except PpagentError:
        return None


def existing_report_ids(root: Path) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for directory in report_dirs(root):
        pid = report_paper_id(directory)
        if pid:
            norm = normalize_or_none(pid)
            if norm and (directory / "report.html").is_file():
                found[norm] = directory
    return found


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------


def _is_cert_error(exc: BaseException) -> bool:
    reason = getattr(exc, "reason", exc)
    return isinstance(reason, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in str(
        reason
    )


def _curl_get(url: str, timeout: float) -> tuple[bytes, str]:
    """Fallback for Pythons without a CA bundle (common with python.org builds)."""
    curl = shutil.which("curl")
    if not curl:
        raise PpagentError(
            f"TLS certificate verification failed for {url} and curl is not available. "
            "Install certificates for this Python (macOS: run 'Install Certificates.command')."
        )
    proc = subprocess.run(
        [curl, "-fsSL", "--max-time", str(int(timeout)), "-A", USER_AGENT,
         "-w", "\n%{url_effective}", url],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise PpagentError(f"curl failed for {url}: {proc.stderr.decode(errors='replace').strip()}")
    body, _, final_url = proc.stdout.rpartition(b"\n")
    return body, final_url.decode(errors="replace") or url


def http_get(
    url: str,
    *,
    timeout: float = 60.0,
    retries: int = 2,
    backoff: float = 3.0,
    accept: Optional[str] = None,
) -> tuple[bytes, str]:
    """GET ``url`` and return (body, final_url).

    Retries transient failures with a growing delay; rate limiting (429) waits
    longer and honors a numeric Retry-After header.
    """
    headers = {"User-Agent": USER_AGENT}
    if accept:
        headers["Accept"] = accept
    attempt = 0
    while True:
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read(), response.geturl()
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                attempt += 1
                delay = backoff * attempt * (3 if exc.code == 429 else 1)
                retry_after = (exc.headers.get("Retry-After") if exc.headers else None) or ""
                if retry_after.strip().isdigit():
                    delay = max(delay, int(retry_after.strip()))
                time.sleep(min(delay, 60))
                continue
            raise
        except (urllib.error.URLError, OSError) as exc:
            if _is_cert_error(exc):
                return _curl_get(url, timeout)
            if attempt < retries:
                attempt += 1
                time.sleep(backoff * attempt)
                continue
            raise


# arXiv's API terms ask for one request every 3 seconds. Agents fire searches in
# quick succession (and in parallel subagents), so space calls across processes.
_ARXIV_STAMP = Path(tempfile.gettempdir()) / "ppagent-arxiv-api.stamp"
ARXIV_API_INTERVAL = 3.0


def arxiv_api_get(url: str, *, timeout: float = 30.0) -> tuple[bytes, str]:
    """GET an export.arxiv.org API URL, politely spaced and patient with 429s."""
    try:
        wait = ARXIV_API_INTERVAL - (time.time() - _ARXIV_STAMP.stat().st_mtime)
        if 0 < wait <= ARXIV_API_INTERVAL:
            time.sleep(wait)
    except OSError:
        pass
    try:
        _ARXIV_STAMP.touch()
    except OSError:
        pass
    return http_get(url, timeout=timeout, retries=3, backoff=5.0)


def http_get_json(url: str, *, timeout: float = 60.0, retries: int = 2) -> Any:
    body, _ = http_get(url, timeout=timeout, retries=retries, accept="application/json")
    return json.loads(body.decode("utf-8"))


def describe_http_error(exc: BaseException) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTP {exc.code}"
    reason = getattr(exc, "reason", None)
    text = str(reason or exc)
    if "nodename nor servname" in text or "Name or service not known" in text or "Temporary failure in name resolution" in text:
        return (
            f"network unavailable ({text}). If your agent runs commands in a sandbox, "
            "allow network access for this script and retry"
        )
    return text


# ---------------------------------------------------------------------------
# Small output helpers
# ---------------------------------------------------------------------------


def truncate(text: str, limit: int) -> str:
    text = " ".join((text or "").split())
    if limit <= 0 or len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def fail(message: str, code: int = 1) -> NoReturn:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(code)


def run_main(main: Any) -> None:
    """Run a script's main(), turning PpagentError into a clean message."""
    try:
        code = main()
    except PpagentError as exc:
        fail(str(exc))
    except KeyboardInterrupt:
        fail("interrupted", 130)
    raise SystemExit(code or 0)
