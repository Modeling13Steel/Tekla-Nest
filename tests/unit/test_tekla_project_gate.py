"""Increment 1 — Tekla project-number gate, loaded-project banner, plumbing.

AC-1  Import loads only when the field matches the open model's number
      (strip / collapsed whitespace / casefold).
AC-2  Empty field -> blocked, modal warning, parts untouched.
AC-3  Model without a project number -> blocked, warning says how to set it.
AC-4  Mismatch -> blocked, warning shows both values + model name, parts untouched.
AC-5  presenter.project_number is the loaded number; "" after CSV load / clear.
AC-6  Banner text after a Tekla import; cleared by CSV load / clear.
AC-7  Banner label renders plain text (no HTML interpretation).
AC-8  Subprocess JSON carries project_number; missing key -> "" (back-compat).
AC-9  get_project_number defensive (error / None -> "").
AC-10 HTML report escapes a hostile project name.
AC-11 Project-number field persists via preferences store.
"""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import Qt

from tekla_nest.config.app_config import load_config, reset_config
from tekla_nest.i18n import set_language
from tekla_nest.models import PartEntry
from tekla_nest.presenters.nest_presenter import NestPresenter


@pytest.fixture(autouse=True)
def _cfg():
    reset_config()
    load_config()
    set_language("en")
    yield
    reset_config()


@pytest.fixture(autouse=True)
def _prefs(tmp_path, monkeypatch):
    from tekla_nest.services import preferences_store
    monkeypatch.setattr(preferences_store, "_PREFS_PATH", tmp_path / "prefs.json")


_OLD = [PartEntry(quantity=1, length=1000.0, reference="OLD", profile="IPE200", material="S275")]
_NEW = [
    PartEntry(quantity=3, length=3000.0, reference="N1", profile="HEA240", material="S275"),
    PartEntry(quantity=2, length=2000.0, reference="N2", profile="HEA240", material="S275"),
]


class _FakeTekla:
    def __init__(self, number: str, name: str = "Ponte Norte") -> None:
        self.project_number = ""
        self.project_name = ""
        self._number, self._name = number, name

    def get_parts(self):
        self.project_number, self.project_name = self._number, self._name
        return list(_NEW)


def _presenter(model_number: str, field: str, name: str = "Ponte Norte"):
    pres = NestPresenter(part_provider=_FakeTekla(model_number, name))
    pres.set_parts(list(_OLD))
    pres.expected_project_number = field
    errors: list[tuple[str, str]] = []
    pres.csv_error_occurred.connect(lambda t, d: errors.append((t, d)))
    return pres, errors


@pytest.mark.parametrize("field,model", [
    ("P-1234", "P-1234"),
    ("  p-1234 ", "P-1234"),
    ("obra  12 a", "OBRA 12\tA"),
])
def test_gate_match_loads(qtbot, field, model):
    pres, errors = _presenter(model, field)
    pres.load_parts_from_provider()
    assert errors == []
    assert [p.reference for p in pres._parts] == ["N1", "N2"]
    assert pres.project_number == model
    assert pres.project_name == "Ponte Norte"


def _assert_blocked(pres, errors):
    assert [p.reference for p in pres._parts] == ["OLD"]
    assert pres.project_number == ""
    assert pres.tekla_banner_text == ""
    assert len(errors) == 1
    return errors[0][1]


def test_gate_empty_field_blocks(qtbot):
    pres, errors = _presenter("P-1", "   ")
    pres.load_parts_from_provider()
    assert "Enter the Tekla project number first" in _assert_blocked(pres, errors)
    # Provider never queried when the field is empty.
    assert pres._part_provider.project_number == ""


def test_gate_model_without_number_blocks(qtbot):
    pres, errors = _presenter("", "P-1")
    pres.load_parts_from_provider()
    msg = _assert_blocked(pres, errors)
    assert "no project number" in msg.lower()
    assert "Project properties" in msg


def test_gate_mismatch_blocks_and_shows_both(qtbot):
    pres, errors = _presenter("P-999", "P-1", name="Ponte Norte")
    pres.load_parts_from_provider()
    msg = _assert_blocked(pres, errors)
    assert '"P-1"' in msg and '"P-999"' in msg and "Ponte Norte" in msg


def test_gate_mismatch_portuguese(qtbot):
    set_language("pt")
    pres, errors = _presenter("P-999", "P-1")
    pres.load_parts_from_provider()
    msg = _assert_blocked(pres, errors)
    assert "P-999" in msg and "Enter the" not in msg


def test_gate_failure_keeps_previous_project(qtbot):
    pres, errors = _presenter("P-1", "P-1")
    pres.load_parts_from_provider()
    pres._part_provider._number = "P-2"
    pres.load_parts_from_provider()
    assert len(errors) == 1
    assert pres.project_number == "P-1"
    assert [p.reference for p in pres._parts] == ["N1", "N2"]


def test_banner_after_import_and_cleared(qtbot, tmp_path):
    pres, _ = _presenter("P-1", "p-1")
    pres.load_parts_from_provider()
    text = pres.tekla_banner_text
    assert "Ponte Norte" in text and "#P-1" in text and "5 parts" in text
    csv = tmp_path / "parts.csv"
    csv.write_text("Quantidade;comprimento;referencia;perfil;material\n3;2500;C1;HEA240;S275JR\n",
                   encoding="utf-8")
    pres.load_parts_from_csv(str(csv))
    assert pres.tekla_banner_text == "" and pres.project_number == ""

    pres.load_parts_from_provider()
    assert pres.tekla_banner_text
    pres.clear_parts()
    assert pres.tekla_banner_text == "" and pres.project_number == ""


def test_banner_sanitises_hostile_name(qtbot):
    hostile = "<b>x</b>\u202e\n" + "A" * 500
    pres, _ = _presenter("P-1", "P-1", name=hostile)
    pres.load_parts_from_provider()
    text = pres.tekla_banner_text
    assert "\u202e" not in text and "\n" not in text
    assert len(text) < 250


def test_banner_label_is_plain_text(qtbot):
    from tekla_nest.views.nest_window import NestWindow

    pres, _ = _presenter("P-1", "P-1", name="<b>bold</b>")
    window = NestWindow(pres)
    qtbot.addWidget(window)
    window._chrome.project_input.setText("P-1")
    pres.load_parts_from_provider()
    label = window._project_banner
    assert label.textFormat() == Qt.TextFormat.PlainText
    assert "<b>bold</b>" in label.text()
    assert not label.isHidden()
    pres.clear_parts()
    assert label.isHidden()


def test_field_persists_and_feeds_presenter(qtbot):
    from tekla_nest.services.preferences_store import get_preference
    from tekla_nest.views.nest_window import NestWindow

    pres = NestPresenter()
    window = NestWindow(pres)
    qtbot.addWidget(window)
    window._chrome.project_input.setText("P-77")
    assert pres.expected_project_number == "P-77"
    assert get_preference("tekla_project_number") == "P-77"

    pres2 = NestPresenter()
    window2 = NestWindow(pres2)
    qtbot.addWidget(window2)
    assert window2._chrome.project_input.text() == "P-77"
    assert pres2.expected_project_number == "P-77"


def _run_subprocess(payload):
    from tekla_nest.providers.tekla_provider import TeklaPartProvider

    provider = TeklaPartProvider()
    proc = MagicMock(returncode=0, stdout=json.dumps(payload))
    with patch("tekla_nest.providers.tekla_provider._find_bundled_python", return_value=None), \
         patch("tekla_nest.providers.tekla_provider._find_system_python", return_value="py"), \
         patch("tekla_nest.providers.tekla_provider._find_helper_script", return_value="x.py"), \
         patch("subprocess.run", return_value=proc):
        provider._load_via_subprocess("/fake/bin")
    return provider


def test_subprocess_json_with_project_number():
    p = _run_subprocess({"parts": [], "project_name": "N", "project_number": "P-42"})
    assert p.project_number == "P-42"


@pytest.mark.parametrize("payload", [
    {"parts": [], "project_name": "N"},
    {"parts": [], "project_number": None},
    [],
])
def test_subprocess_json_without_project_number(payload):
    assert _run_subprocess(payload).project_number == ""


def test_get_project_number_defensive():
    from tekla_nest.services.tekla_api import get_project_number

    class _Bad:
        def GetProjectInfo(self):  # noqa: N802
            raise RuntimeError("boom")

    class _Info:
        ProjectNumber = None

    class _NoneModel:
        def GetProjectInfo(self):  # noqa: N802
            return _Info()

    class _Ok:
        def GetProjectInfo(self):  # noqa: N802
            return type("I", (), {"ProjectNumber": "  P-7 "})()

    assert get_project_number(_Bad()) == ""
    assert get_project_number(_NoneModel()) == ""
    assert get_project_number(object()) == ""
    assert get_project_number(_Ok()) == "P-7"


def test_html_report_escapes_project_name():
    from tekla_nest.models import NestResult
    from tekla_nest.services.pdf_report import render_report_html

    html = render_report_html(NestResult(), project_name="<img src=x onerror=alert(1)>")
    assert "<img src=x" not in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html


def test_error_dialog_is_plain_text(qtbot, monkeypatch):
    """Tekla strings in the gate warning must never render as rich text."""
    from PySide6.QtWidgets import QMessageBox

    from tekla_nest.views.nest_window import NestWindow

    seen = []
    monkeypatch.setattr(QMessageBox, "exec", lambda self: seen.append(self.textFormat()) or 0)
    pres, _ = _presenter("<b>X</b>", "P-1", name='<img src="file:///x">')
    window = NestWindow(pres)
    qtbot.addWidget(window)
    window._chrome.project_input.setText("P-1")
    pres.load_parts_from_provider()
    assert seen == [Qt.TextFormat.PlainText]


def test_csv_load_forgets_tekla_project_name(qtbot, tmp_path):
    """A CSV job must not carry the previous Tekla project name into its reports."""
    pres, _ = _presenter("P-1", "P-1")
    pres.load_parts_from_provider()
    assert pres.project_name == "Ponte Norte"
    csv = tmp_path / "parts.csv"
    csv.write_text("Quantidade;comprimento;referencia;perfil;material\n3;2500;C1;HEA240;S275JR\n",
                   encoding="utf-8")
    pres.load_parts_from_csv(str(csv))
    assert pres.project_name == ""


@pytest.mark.parametrize("lang,text", [("en", "All profiles"), ("pt", "Todos os perfis")])
def test_report_filter_label_translated(lang, text):
    """'report:' was defined twice per language file; the second hid report.filter."""
    from tekla_nest.i18n import set_language, tr

    set_language(lang)
    try:
        assert tr("report.filter.all") == text
        assert tr("report.title") != "report.title"
    finally:
        set_language("en")
