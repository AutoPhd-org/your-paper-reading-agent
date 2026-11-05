from __future__ import annotations

import json
import sys
import urllib.error
from pathlib import Path

import pytest

import list_daily_papers
import ppagent_common as common
import search_papers
import settings as settings_cli
from conftest import run_script

# --- settings.py ------------------------------------------------------------


def test_set_init_show(isolated_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    assert run_script(settings_cli, ["set", "language", "Chinese"], monkeypatch) == 0
    assert run_script(settings_cli, ["set", "daily.max_reports", "3"], monkeypatch) == 0
    assert run_script(settings_cli, ["set", "deep_read_types", '["method", "survey"]', "--project"], monkeypatch) == 0
    user = json.loads(common.user_config_path().read_text())
    assert user == {"language": "Chinese", "daily": {"max_reports": 3}}
    assert json.loads((isolated_env / ".ppagent.json").read_text()) == {"deep_read_types": ["method", "survey"]}

    capsys.readouterr()
    run_script(settings_cli, ["show"], monkeypatch)
    out = capsys.readouterr().out
    assert '"language": "Chinese"' in out and '"survey"' in out

    with pytest.raises(common.PpagentError, match="already exists"):
        run_script(settings_cli, ["init"], monkeypatch)


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [("colour", "blue", "unknown setting"), ("mode", "fast", "mode must be"),
     ("deep_read_types", '["method", "novel"]', "deep_read_types must be")],
)
def test_set_validates(key: str, value: str, message: str, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(common.PpagentError, match=message):
        run_script(settings_cli, ["set", key, value], monkeypatch)


def test_migrate_legacy_mapping(isolated_env: Path) -> None:
    old = {
        "llms": {"text": {"api_key": "sk-secret", "model": "gpt"}},
        "search": {"sort": "trending", "default_limit": 40, "max_reports_per_run": 4,
                   "relevance_threshold": 0.7, "profile_path": "config/profile.md"},
        "report": {"output_dir": "output", "language": "English", "max_figures": 8},
        "publish": {"github_pages": {"enabled": True, "username": "SergiuDM", "repo": "paper-reading",
                                     "repo_path": "/blog", "branch": "main", "posts_subdir": "papers"}},
    }
    assert settings_cli.migrate_legacy(old) == {
        "output_dir": "output",
        "language": "English",
        "daily": {"sort": "trending", "limit": 40, "max_reports": 4, "min_score": 0.7},
        "github_pages": {"repo_path": "/blog", "branch": "main", "subdir": "papers",
                         "site_url": "https://sergiudm.github.io/paper-reading/"},
    }


@pytest.mark.skipif(sys.version_info < (3, 11), reason="tomllib needs Python 3.11")
def test_migrate_command(isolated_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    old = isolated_env / "settings.toml"
    old.write_text('[report]\nlanguage = "Chinese"\n[llms.text]\napi_key = "sk-secret"\n')
    assert run_script(settings_cli, ["migrate", "--from", str(old)], monkeypatch) == 0
    text = common.user_config_path().read_text()
    assert json.loads(text) == {"language": "Chinese"}
    assert "sk-secret" not in text


# --- list_daily_papers.py ---------------------------------------------------

DAILY = [
    {"paper": {"id": "2611.00001", "title": "Low", "summary": "s1", "upvotes": 3, "ai_keywords": ["k"]}},
    {"paper": {"id": "2611.00002", "title": "High", "summary": "s2", "upvotes": 90, "githubRepo": "https://github.com/x/y"}},
    {"paper": {"id": "not-an-id", "title": "Bad"}},
]


def test_daily_by_date_sorts_and_marks_existing(isolated_env: Path, monkeypatch: pytest.MonkeyPatch,
                                                capsys: pytest.CaptureFixture) -> None:
    seen: list[str] = []
    monkeypatch.setattr(list_daily_papers, "http_get_json", lambda url, **_: seen.append(url) or DAILY)
    done = isolated_env / "paper-reports" / "26-11-Low"
    done.mkdir(parents=True)
    (done / "paper.json").write_text(json.dumps({"id": "2611.00001"}))
    (done / "report.html").write_text("<html></html>")

    assert run_script(list_daily_papers, ["--date", "2026-11-04", "--limit", "5"], monkeypatch) == 0
    out = capsys.readouterr().out
    assert "date=2026-11-04" in seen[0] and "limit=5" in seen[0]
    assert out.index("[1] 2611.00002") < out.index("[2] 2611.00001")
    assert "REPORT EXISTS" in out and "code: https://github.com/x/y" in out
    assert "not-an-id" not in out


def test_daily_trending_json(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    seen: list[str] = []
    monkeypatch.setattr(list_daily_papers, "http_get_json", lambda url, **_: seen.append(url) or DAILY)
    run_script(list_daily_papers, ["--trending", "--json"], monkeypatch)
    data = json.loads(capsys.readouterr().out)
    assert "sort=trending" in seen[0]
    assert [p["id"] for p in data["papers"]] == ["2611.00001", "2611.00002"]  # trending keeps API order
    assert data["profile_exists"] is False


def test_daily_rejects_bad_dates(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(common.PpagentError, match="--date must be"):
        run_script(list_daily_papers, ["--date", "11/04/2026"], monkeypatch)


# --- search_papers.py -------------------------------------------------------

ATOM = """<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2305.18290v3</id>
<title>Direct Preference Optimization</title><published>2023-05-29T00:00:00Z</published>
<summary>DPO abstract.</summary><author><name>R. Rafailov</name></author></entry></feed>"""


def test_search_merges_sources(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(search_papers, "arxiv_api_get", lambda url, **_: (ATOM.encode(), url))
    monkeypatch.setattr(search_papers, "http_get_json", lambda url, **_: [
        {"paper": {"id": "2305.18290", "title": "Direct Preference Optimization", "githubRepo": "https://github.com/e/dpo"}},
        {"paper": {"id": "2401.10020", "title": "Self-Rewarding Language Models"}},
    ])
    assert run_script(search_papers, ["direct", "preference", "optimization", "--json"], monkeypatch) == 0
    results = json.loads(capsys.readouterr().out)
    assert [r["id"] for r in results] == ["2305.18290", "2401.10020"]
    assert results[0]["sources"] == ["arxiv", "hf"] and results[0]["code"] == "https://github.com/e/dpo"


def test_search_by_id_skips_hf(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    urls: list[str] = []
    monkeypatch.setattr(search_papers, "arxiv_api_get", lambda url, **_: (urls.append(url) or ATOM.encode(), url))

    def no_hf(url: str, **_: object):
        raise AssertionError("HF search must not run for an id lookup")

    monkeypatch.setattr(search_papers, "http_get_json", no_hf)
    run_script(search_papers, ["https://arxiv.org/abs/2305.18290", "--abstract-chars", "0"], monkeypatch)
    assert "id_list=2305.18290" in urls[0]
    out = capsys.readouterr().out
    assert "2305.18290   2023  Direct Preference Optimization  [arXiv]" in out
    assert "DPO abstract." in out


def test_search_reports_network_errors(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    def offline(url: str, **_: object):
        raise urllib.error.URLError("Temporary failure in name resolution")

    monkeypatch.setattr(search_papers, "arxiv_api_get", offline)
    monkeypatch.setattr(search_papers, "http_get_json", offline)
    assert run_script(search_papers, ["anything"], monkeypatch) == 2
    out = capsys.readouterr().out
    assert out.startswith("WARNING: arXiv:") and "allow network access" in out


def test_partial_failure_is_flagged_first(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    def rate_limited(url: str, **_: object):
        raise urllib.error.HTTPError(url, 429, "Too Many Requests", None, None)  # type: ignore[arg-type]

    monkeypatch.setattr(search_papers, "arxiv_api_get", rate_limited)
    monkeypatch.setattr(search_papers, "http_get_json", lambda url, **_: [{"paper": {"id": "2401.10020", "title": "Hit"}}])
    assert run_script(search_papers, ["self rewarding"], monkeypatch) == 2
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("WARNING: arXiv: HTTP 429")
    assert "[HF]" in out[1]
