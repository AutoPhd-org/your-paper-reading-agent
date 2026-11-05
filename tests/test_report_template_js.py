"""Run the report template's math protection in Node, when Node is available."""

from __future__ import annotations

import json
import re
import shutil
import subprocess

import pytest

from conftest import SKILLS

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")

TEMPLATE = (SKILLS / "paper-report" / "assets" / "report-template.html").read_text(encoding="utf-8")


def _extract(name: str) -> str:
    match = re.search(rf"\n  function {name}\(.*?\n  }}\n", TEMPLATE, re.DOTALL)
    assert match, f"function {name} not found in the template"
    return match.group(0)


def _constant(name: str) -> str:
    match = re.search(rf"\n  var {name} = .*?;\n", TEMPLATE)
    assert match, f"constant {name} not found"
    return match.group(0)


def node(expression: str) -> dict:
    """Evaluate a JS expression with the template's helpers in scope."""
    script = "".join(
        [_constant("CODE_RE"), _constant("MATH_RE"), _constant("PLACEHOLDER_RE"), _extract("escapeHtml"),
         _extract("protectMath"), _extract("restoreMath"), f"\nconsole.log(JSON.stringify({expression}));\n"]
    )
    result = subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def run(markdown: str) -> dict:
    return node(f"(() => {{ const o = protectMath({json.dumps(markdown)}); "
                "return {text: o.text, math: o.math, restored: restoreMath(o.text, o.math)}; })()")


def test_inline_and_display_math_are_protected() -> None:
    out = run("Loss $\\mathcal{L}_{\\text{DPO}}$ and\n\n$$a_i = b_i$$\n")
    assert out["math"] == ["$\\mathcal{L}_{\\text{DPO}}$", "$$a_i = b_i$$"]
    assert "_" not in out["text"]
    assert '<span class="tex2jax_process">$$a_i = b_i$$</span>' in out["restored"]


def test_prices_and_escaped_dollars_stay_text() -> None:
    assert run("It costs $5 and $10. Escaped \\$x\\$ too.")["math"] == []


def test_code_is_left_alone() -> None:
    assert run("Use `$HOME` here.\n\n```bash\necho $PATH $x$\n```\n")["math"] == []


def test_math_in_attributes_is_restored_without_markup() -> None:
    html = node('restoreMath(\'<img alt="Fig %%MATH0%%" src="a.png"><p>%%MATH0%%</p>\', ["$\\\\alpha<1$"])')
    assert html == '<img alt="Fig $\\alpha&lt;1$" src="a.png"><p><span class="tex2jax_process">$\\alpha&lt;1$</span></p>'
