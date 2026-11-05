from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

import ppagent_common as common
from ppagent_common import PpagentError


@pytest.mark.parametrize(
    ("ref", "expected"),
    [
        ("2606.01075", ("2606.01075", None)),
        ("2606.01075v2", ("2606.01075", "v2")),
        ("arXiv:2606.01075", ("2606.01075", None)),
        ("ARXIV: 2401.10020", ("2401.10020", None)),
        ("https://arxiv.org/abs/2606.01075", ("2606.01075", None)),
        ("https://arxiv.org/pdf/2606.01075v3.pdf", ("2606.01075", "v3")),
        ("https://arxiv.org/html/2606.01075v1/", ("2606.01075", "v1")),
        ("https://huggingface.co/papers/2606.01075", ("2606.01075", None)),
        ("https://www.alphaxiv.org/abs/2606.01075", ("2606.01075", None)),
        ("https://doi.org/10.48550/arXiv.2606.01075", ("2606.01075", None)),
        ("<https://arxiv.org/abs/1706.03762>", ("1706.03762", None)),
        ("hep-th/9901001", ("hep-th/9901001", None)),
        ("https://arxiv.org/abs/math.GT/0309136v2", ("math.GT/0309136", "v2")),
    ],
)
def test_parse_paper_ref(ref: str, expected: tuple) -> None:
    assert common.parse_paper_ref(ref) == expected


@pytest.mark.parametrize("ref", ["", "attention is all you need", "https://example.com/paper"])
def test_parse_paper_ref_rejects_non_ids(ref: str) -> None:
    with pytest.raises(PpagentError, match="search_papers.py"):
        common.parse_paper_ref(ref)


def test_id_month() -> None:
    assert common.id_month("2606.01075") == datetime(2026, 6, 1)
    assert common.id_month("1706.03762") == datetime(2017, 6, 1)
    assert common.id_month("2613.00001") is None
    assert common.id_month("hep-th/9901001") is None


def test_safe_dirname_keeps_the_ppagent_0x_scheme() -> None:
    assert common.safe_dirname("Attention Is All You Need!", datetime(2017, 6, 12)) == "17-06-Attention-Is-All-You-Need"
    assert common.safe_dirname("  ", None) == "untitled"
    assert common.safe_dirname("A: B -- C_d", None) == "A-B-C-d"
    assert len(common.safe_dirname("word " * 100, None)) <= 200


def test_settings_defaults(isolated_env: Path) -> None:
    settings, sources = common.load_settings()
    assert settings["mode"] == "auto"
    assert settings["deep_read_types"] == ["method", "analysis", "empirical"]
    assert sources == ["defaults"]


def test_settings_precedence(isolated_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    user = common.user_config_path()
    user.write_text(json.dumps({"language": "Chinese", "daily": {"limit": 10}, "output_dir": "reports"}))
    project_dir = isolated_env / "proj"
    (project_dir / "sub").mkdir(parents=True)
    (project_dir / ".ppagent.json").write_text(json.dumps({"mode": "deep", "output_dir": "out"}))
    monkeypatch.chdir(project_dir / "sub")

    settings, sources = common.load_settings()
    assert settings["language"] == "Chinese"
    assert settings["daily"] == {**common.DEFAULT_SETTINGS["daily"], "limit": 10}
    assert settings["mode"] == "deep"
    # Relative paths in a project config resolve against that config's folder.
    assert settings["output_dir"] == str(project_dir / "out")
    assert len(sources) == 3

    monkeypatch.setenv("PPAGENT_LANGUAGE", "Japanese")
    assert common.load_settings()[0]["language"] == "Japanese"


def test_user_config_output_dir_stays_workspace_relative(isolated_env: Path) -> None:
    common.user_config_path().write_text(json.dumps({"output_dir": "reports"}))
    settings, _ = common.load_settings()
    assert settings["output_dir"] == "reports"
    assert common.output_root(settings) == (isolated_env / "reports").resolve()


def test_invalid_config_is_a_clear_error(isolated_env: Path) -> None:
    common.user_config_path().write_text("{not json")
    with pytest.raises(PpagentError, match="not valid JSON"):
        common.load_settings()


def test_find_report_dir_reads_new_and_legacy_metadata(isolated_env: Path) -> None:
    root = isolated_env / "reports"
    new = root / "26-06-New-Paper"
    legacy = root / "25-01-Old-Paper"
    new.mkdir(parents=True)
    legacy.mkdir()
    (new / "paper.json").write_text(json.dumps({"id": "2606.01075"}))
    (legacy / "metadata.json").write_text(json.dumps({"paper": {"id": "2501.00001"}}))
    (legacy / "report.html").write_text("<html></html>")

    assert common.find_report_dir(root, "2606.01075") == new
    assert common.find_report_dir(root, "2501.00001") == legacy
    assert common.find_report_dir(root, "2401.99999") is None
    assert common.existing_report_ids(root) == {"2501.00001": legacy}


def test_refuses_to_write_inside_the_plugin() -> None:
    with pytest.raises(PpagentError, match="plugin directory"):
        common.ensure_outside_plugin(common.SKILL_DIR / "paper-reports")
    common.ensure_outside_plugin(Path.cwd() / "paper-reports")


def test_truncate() -> None:
    assert common.truncate("a  b\n c", 10) == "a b c"
    assert common.truncate("abcdefghij", 5) == "abcd…"


class _FakeResponse:
    def __init__(self, body: bytes, url: str) -> None:
        self.body, self.url = body, url

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def read(self) -> bytes:
        return self.body

    def geturl(self) -> str:
        return self.url


def test_http_get_retries_rate_limits_with_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    import email.message
    import urllib.error

    calls: list[str] = []
    sleeps: list[float] = []

    def fake_urlopen(request, timeout):  # noqa: ANN001
        calls.append(request.full_url)
        if len(calls) == 1:
            headers = email.message.Message()
            headers["Retry-After"] = "7"
            raise urllib.error.HTTPError(request.full_url, 429, "Too Many Requests", headers, None)
        return _FakeResponse(b"ok", request.full_url)

    monkeypatch.setattr(common.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(common.time, "sleep", sleeps.append)
    assert common.http_get("https://example.org/x", retries=2, backoff=1.0) == (b"ok", "https://example.org/x")
    assert len(calls) == 2 and sleeps == [7]


def test_arxiv_api_calls_are_spaced(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    stamp = tmp_path / "stamp"
    stamp.touch()
    sleeps: list[float] = []
    monkeypatch.setattr(common, "_ARXIV_STAMP", stamp)
    monkeypatch.setattr(common.time, "sleep", sleeps.append)
    monkeypatch.setattr(common, "http_get", lambda url, **kw: (b"feed", url))
    assert common.arxiv_api_get("https://export.arxiv.org/api/query?id_list=1") == (b"feed", "https://export.arxiv.org/api/query?id_list=1")
    assert len(sleeps) == 1 and 0 < sleeps[0] <= common.ARXIV_API_INTERVAL
