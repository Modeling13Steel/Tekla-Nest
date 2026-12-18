"""M2: nest_dialogs — QFileDialog-mocked smoke tests."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from tekla_nest.views import nest_dialogs


@pytest.fixture
def fake_file_dialog(monkeypatch):
    open_calls: list[tuple] = []
    save_calls: list[tuple] = []

    def fake_open(parent, title, default, file_filter):
        open_calls.append((title, file_filter))
        return ("/tmp/pretend.csv", "")

    def fake_save(parent, title, default, file_filter):
        save_calls.append((title, file_filter))
        return ("/tmp/pretend.out", "")

    monkeypatch.setattr(nest_dialogs.QFileDialog, "getOpenFileName", fake_open)
    monkeypatch.setattr(nest_dialogs.QFileDialog, "getSaveFileName", fake_save)
    monkeypatch.setattr(nest_dialogs.QMessageBox, "information", lambda *a, **k: None)
    monkeypatch.setattr(nest_dialogs.QInputDialog, "getText", lambda *a, **k: ("RC1", True))
    monkeypatch.setattr(
        nest_dialogs.QDialog, "exec", lambda self: nest_dialogs.QDialog.DialogCode.Accepted
    )
    return open_calls, save_calls


def test_prompt_load_parts_csv_invokes_presenter(qtbot, fake_file_dialog):
    presenter = MagicMock()
    nest_dialogs.prompt_load_parts_csv(None, presenter)
    presenter.load_parts_from_csv.assert_called_once_with("/tmp/pretend.csv")


def test_prompt_load_stock_csv_invokes_presenter(qtbot, fake_file_dialog):
    presenter = MagicMock()
    nest_dialogs.prompt_load_stock_csv(None, presenter)
    presenter.load_client_stock_csv.assert_called_once_with("/tmp/pretend.csv")


def test_prompt_load_image_returns_path(qtbot, fake_file_dialog):
    assert nest_dialogs.prompt_load_image(None) == "/tmp/pretend.csv"


def test_prompt_export_pdf_returns_path_on_success(qtbot, fake_file_dialog):
    presenter = MagicMock()
    presenter.export_pdf.return_value = True
    assert nest_dialogs.prompt_export_pdf(None, presenter) == "/tmp/pretend.out"


def test_prompt_export_pdf_returns_empty_on_failure(qtbot, fake_file_dialog):
    presenter = MagicMock()
    presenter.export_pdf.return_value = False
    assert nest_dialogs.prompt_export_pdf(None, presenter) == ""


def test_prompt_export_excel_returns_path_on_success(qtbot, fake_file_dialog):
    presenter = MagicMock()
    presenter.milestone = ""
    presenter.export_excel.return_value = True
    assert nest_dialogs.prompt_export_excel(None, presenter) == "/tmp/pretend.out"


def test_prompt_export_csv_returns_path_on_success(qtbot, fake_file_dialog):
    presenter = MagicMock()
    presenter.export_csv.return_value = True
    assert nest_dialogs.prompt_export_csv(None, presenter) == "/tmp/pretend.out"


def test_prompt_handles_cancel(qtbot, monkeypatch):
    monkeypatch.setattr(
        nest_dialogs.QFileDialog, "getOpenFileName", lambda *a, **k: ("", "")
    )
    monkeypatch.setattr(
        nest_dialogs.QFileDialog, "getSaveFileName", lambda *a, **k: ("", "")
    )
    monkeypatch.setattr(
        nest_dialogs.QInputDialog, "getText", lambda *a, **k: ("", True)
    )
    monkeypatch.setattr(
        nest_dialogs.QDialog, "exec", lambda self: nest_dialogs.QDialog.DialogCode.Accepted
    )
    presenter = MagicMock()
    presenter.milestone = ""
    nest_dialogs.prompt_load_parts_csv(None, presenter)
    nest_dialogs.prompt_load_stock_csv(None, presenter)
    assert presenter.load_parts_from_csv.call_count == 0
    assert nest_dialogs.prompt_load_image(None) == ""
    assert nest_dialogs.prompt_export_pdf(None, presenter) == ""
    assert nest_dialogs.prompt_export_excel(None, presenter) == ""
    assert nest_dialogs.prompt_export_csv(None, presenter) == ""


def test_prompt_export_excel_purchase_only_tickbox(qtbot, fake_file_dialog, monkeypatch):
    """The Excel dialog carries a 'purchase list only' tickbox; ticking it
    reaches the presenter."""
    from PySide6.QtWidgets import QCheckBox

    def tick_and_accept(dlg):
        dlg.findChild(QCheckBox, "purchaseOnlyCheck").setChecked(True)
        return nest_dialogs.QDialog.DialogCode.Accepted

    monkeypatch.setattr(nest_dialogs.QDialog, "exec", tick_and_accept)
    presenter = MagicMock()
    presenter.milestone = ""
    presenter.export_excel.return_value = True
    assert nest_dialogs.prompt_export_excel(None, presenter) == "/tmp/pretend.out"
    assert presenter.export_excel.call_args.kwargs["purchase_only"] is True


# --- Default export names: <tekla-project-id>-Nesting-<Report|Purchase>-<milestone>.<ext>
# (owner spec; supersedes the old '<project name> - <milestone>' format)


def _p(number="", milestone=""):
    return MagicMock(project_number=number, milestone=milestone, _last_result=None)


@pytest.mark.parametrize(
    "number, milestone, op, ext, expected",
    [
        ("12345", "RC1", "Report", "pdf", "12345-Nesting-Report-RC1.pdf"),
        ("12345", "RC1", "Report", "xlsx", "12345-Nesting-Report-RC1.xlsx"),
        ("12345", "RC1", "Report", "csv", "12345-Nesting-Report-RC1.csv"),
        ("12345", "RC1", "Purchase", "xlsx", "12345-Nesting-Purchase-RC1.xlsx"),
        ("12345", "", "Report", "pdf", "12345-Nesting-Report.pdf"),
        ("", "RC1", "Report", "pdf", "Nesting-Report-RC1.pdf"),
        ("", "", "Report", "pdf", "Nesting-Report.pdf"),
        ("  ", "   ", "Purchase", "xlsx", "Nesting-Purchase.xlsx"),
        ("../../etc", "RC1", "Report", "pdf", "_.._etc-Nesting-Report-RC1.pdf"),
        ("CON", "", "Report", "pdf", "_CON-Nesting-Report.pdf"),
    ],
)
def test_default_filename_scheme(number, milestone, op, ext, expected):
    assert nest_dialogs._default_filename(_p(number, milestone), ext, op) == expected


def test_default_filename_tolerates_missing_or_non_str_project_number():
    class Bare:
        milestone = "M2"

    assert nest_dialogs._default_filename(Bare(), "pdf") == "Nesting-Report-M2.pdf"
    # A MagicMock attribute (or None) must not leak into the name.
    assert nest_dialogs._default_filename(MagicMock(milestone=None), "csv") == "Nesting-Report.csv"


def test_default_filename_stem_is_capped():
    name = nest_dialogs._default_filename(_p("9" * 500, "m" * 500), "xlsx", "Purchase")
    stem = name.removesuffix(".xlsx")
    assert name.endswith(".xlsx")
    assert len(stem) <= nest_dialogs._MAX_STEM
    assert "-Nesting-Purchase-" in stem


@pytest.mark.parametrize(
    "raw, expected",
    [
        (None, ""),
        ("", ""),
        ("   \t\n ", ""),
        ("Obra Ação Norte", "Obra Ação Norte"),
        ('a<b>c:d"e/f\\g|h?i*j', "a_b_c_d_e_f_g_h_i_j"),
        ("a\x00b\x1fc\x7fd", "a_b_c_d"),
        ("a   b\t\tc", "a b c"),
        (" .-RC1-. ", "RC1"),
        ("...", ""),
        ("con", "_con"),
        ("Nul", "_Nul"),
        ("COM1", "_COM1"),
        ("lpt9", "_lpt9"),
        ("con.txt", "_con.txt"),
        ("COM10", "COM10"),
        ("console", "console"),
    ],
)
def test_safe_filename_segment(raw, expected):
    assert nest_dialogs.safe_filename_segment(raw) == expected


@pytest.mark.parametrize(
    "hostile",
    ["..\\..\\Windows\\x", "../../etc", "/abs/path", "C:\\Windows", "..", "a/../../b"],
)
def test_safe_filename_segment_blocks_traversal(hostile):
    out = nest_dialogs.safe_filename_segment(hostile)
    assert "/" not in out and "\\" not in out and ":" not in out
    assert not out.startswith("..")


def test_safe_filename_segment_length_cap():
    assert len(nest_dialogs.safe_filename_segment("x" * 1000)) == nest_dialogs._MAX_SEGMENT
    # Truncation must not leave a trailing dot/space/dash.
    out = nest_dialogs.safe_filename_segment("a" * 59 + " " + "b" * 10)
    assert out == "a" * 59


def _capture_save(monkeypatch):
    names: list[str] = []

    def fake_save(parent, title, default, file_filter):
        names.append(default)
        return ("/tmp/pretend.out", "")

    monkeypatch.setattr(nest_dialogs.QFileDialog, "getSaveFileName", fake_save)
    return names


def test_export_pdf_passes_default_name(qtbot, fake_file_dialog, monkeypatch):
    names = _capture_save(monkeypatch)
    presenter = _p("12345")  # milestone typed in dialog = "RC1" (fixture)
    nest_dialogs.prompt_export_pdf(None, presenter)
    assert names == ["12345-Nesting-Report-RC1.pdf"]


def test_export_excel_passes_report_name(qtbot, fake_file_dialog, monkeypatch):
    names = _capture_save(monkeypatch)
    nest_dialogs.prompt_export_excel(None, _p("12345", "M3"))
    assert names == ["12345-Nesting-Report-M3.xlsx"]


def test_export_excel_purchase_only_passes_purchase_name(qtbot, fake_file_dialog, monkeypatch):
    from PySide6.QtWidgets import QCheckBox

    def tick_and_accept(dlg):
        dlg.findChild(QCheckBox, "purchaseOnlyCheck").setChecked(True)
        return nest_dialogs.QDialog.DialogCode.Accepted

    monkeypatch.setattr(nest_dialogs.QDialog, "exec", tick_and_accept)
    names = _capture_save(monkeypatch)
    nest_dialogs.prompt_export_excel(None, _p("12345", "M3"))
    assert names == ["12345-Nesting-Purchase-M3.xlsx"]


def test_export_csv_passes_default_name(qtbot, fake_file_dialog, monkeypatch):
    names = _capture_save(monkeypatch)
    nest_dialogs.prompt_export_csv(None, _p("12345", "M3"))
    assert names == ["12345-Nesting-Report-M3.csv"]


def test_export_name_never_contains_directory(qtbot, fake_file_dialog, monkeypatch):
    names = _capture_save(monkeypatch)
    nest_dialogs.prompt_export_csv(None, _p("..\\..\\Windows\\x", "../../etc"))
    assert "/" not in names[0] and "\\" not in names[0]
