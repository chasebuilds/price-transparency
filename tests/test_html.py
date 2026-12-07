import re

import pytest
from helpers import Builder

from price_transparency.analysis import analyze
from price_transparency.html_report import to_html
from price_transparency.model import Policy
from price_transparency.quality import RULES


@pytest.fixture(scope="module")
def html():
    a, c = Builder("a<b>"), Builder("c")
    a.many([100, 120, 140, 160, 200], payer="P&Q", description="Item <script>x</script>")
    a.add(gross=None, description="Z", codes=(("99214", "CPT"),))
    c.many([150, 170, 190, 210, 250])
    return to_html(analyze([a.dataset(), c.dataset()],
                           Policy(org_name="Test <b>&Co", shoppable=(("CPT", "99213"),))))


def test_document_shell(html):
    assert html.startswith("<!doctype html>") and '<html lang="en">' in html
    assert "<title>Price transparency: Test &lt;b&gt;&amp;Co</title>" in html
    assert 'name="viewport"' in html


def test_self_contained_no_external_references(html):
    assert not re.search(r"<script[^>]+src=", html)
    assert "<link" not in html and "@import" not in html
    assert not re.search(r"""(src|href)\s*=\s*["']https?:""", html)
    assert "url(http" not in html
    assert set(re.findall(r"https?://[^\s\"'<>)]+", html)) <= {"http://www.w3.org/2000/svg"}


def test_text_is_escaped(html):
    assert "Test &lt;b&gt;&amp;Co" in html and "<b>&Co" not in html
    assert "<script>x" not in html and "Item &lt;script&gt;x" in html
    assert "P&amp;Q" not in html or "P&Q" not in html


@pytest.mark.parametrize("section", ["overview", "spread", "compare", "shoppable", "flags"])
def test_sections_and_nav(html, section):
    assert f'id="{section}"' in html and f'href="#{section}"' in html


@pytest.mark.parametrize("rule", list(RULES))
def test_rule_table_and_filter_buttons(html, rule):
    assert f"<td class=\"id\">{rule}</td>" in html and f'data-k="{rule}"' in html


def test_spread_filter_buttons(html):
    assert 'data-k="all"' in html and 'data-k="c"' in html


def test_filters_wired(html):
    assert "wire('#hfilter'" in html and "wire('#rfilter'" in html


def test_chart_present(html):
    assert html.count("<svg") == 1 and "Widest max over min" in html


def test_dark_mode_theme_toggle_and_glass(html):
    assert "prefers-color-scheme:dark" in html and 'id="theme"' in html
    assert "backdrop-filter:blur" in html


def test_notices(html):
    assert "Synthetic data only" in html and "does not certify compliance" in html
    assert "Illustrative list" in html and "Not affiliated with CMS" in html


def test_flag_ids_present(html):
    assert "PT006-001" in html


def test_html_is_deterministic():
    b = Builder()
    b.add()
    an = analyze([b.dataset()])
    assert to_html(an) == to_html(an)


def test_single_file_compare_message():
    b = Builder()
    b.add()
    assert "Needs at least two files" in to_html(analyze([b.dataset()]))


def test_html_with_no_priced_codes():
    b = Builder()
    b.add(codes=())
    out = to_html(analyze([b.dataset()]))
    assert "<svg" not in out and "PT004-001" in out


def test_accessibility_basics(html):
    assert len(re.findall(r"<th[ >]", html)) == html.count('<th scope="col"')
    assert 'role="img"' in html and 'aria-label="Widest max over min' in html
    assert '<div class="scroll"><svg class="chart"' in html
    assert 'aria-pressed="true">all</button>' in html and 'aria-pressed="false"' in html


def test_setting_column_in_spread_compare_and_shoppable(html):
    assert html.count('<th scope="col">Setting</th>') == 3
