from pathlib import Path

from symcheck import (
    NATIVE_TYPES,
    check,
    extract_symbols,
    metatype_symbol,
    native_type_symbols,
)

ROOT = Path(__file__).resolve().parents[2]


def test_extracts_hook_and_dlsym():
    src = '''{ .sym = "_ZN17ReadingController9setVolumeERK6VolumeRK8Bookmark", .sym_new = "x" },
             { .name = "_ZNK7Content5getIdEv", .out = y },'''
    assert extract_symbols(src) == [
        ("hook", "_ZN17ReadingController9setVolumeERK6VolumeRK8Bookmark"),
        ("dlsym", "_ZNK7Content5getIdEv"),
    ]


def test_real_source_has_all_entries():
    src = (ROOT / "hook/src/nickelstorygraph.cc").read_text(encoding="utf-8")
    syms = extract_symbols(src)
    assert len([s for s in syms if s[0] == "hook"]) == 5
    assert len([s for s in syms if s[0] == "dlsym"]) == 53


def test_ignores_plugin_info_name():
    assert extract_symbols('{ .name = "NickelStorygraph", .desc = "x" }') == []


def test_missing_symbol_lists_candidates_by_class_and_method():
    exported = {"_ZN18ConfirmationDialog7setTextERK7QStringb", "_ZN18ConfirmationDialog8setTitleERK7QString"}
    demangled = {
        "_ZN18ConfirmationDialog7setTextERK7QStringb": "ConfirmationDialog::setText(QString const&, bool)",
        "_ZN18ConfirmationDialog8setTitleERK7QString": "ConfirmationDialog::setTitle(QString const&)",
        "_ZN18ConfirmationDialog7setTextERK7QString": "ConfirmationDialog::setText(QString const&)",
    }
    [r] = check([("dlsym", "_ZN18ConfirmationDialog7setTextERK7QString")], exported, demangled)
    assert r.found is False
    assert r.candidates == ["_ZN18ConfirmationDialog7setTextERK7QStringb"]


def test_found_symbol_has_no_candidates():
    exported = {"_ZNK7Content5getIdEv"}
    [r] = check([("dlsym", "_ZNK7Content5getIdEv")], exported, {"_ZNK7Content5getIdEv": "Content::getId() const"})
    assert r.found is True
    assert r.candidates == []


def test_metatype_symbol_matches_nickelmenu_native_h():
    assert metatype_symbol("MainNavButton") == "_ZN9QtPrivate25QMetaTypeInterfaceWrapperI13MainNavButtonE8metaTypeE"


def test_native_types_cover_all_calloc_sites():
    assert NATIVE_TYPES == [
        "TouchLabel",
        "N3ButtonLabel",
        "TouchCheckBox",
        "NickelTouchMenu",
        "MenuTextItem",
        "KeyboardReceiver",
        "TouchLineEdit",
        "SettingContainer",
        "TouchTextEdit",
        "PowerTimer",
        "MainNavButton",
    ]
    assert [k for k, _ in native_type_symbols()] == ["size"] * 11
