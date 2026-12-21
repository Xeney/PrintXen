from printxen.i18n import LANGUAGES, TRANSLATIONS, normalize_language, tr


def test_translation_tables_have_same_keys():
    ru = set(TRANSLATIONS["ru"])
    en = set(TRANSLATIONS["en"])
    assert ru == en


def test_format_placeholders_match_between_languages():
    import re

    placeholder = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)(?::[^}]*)?\}")
    for key in TRANSLATIONS["ru"]:
        ru_fields = sorted(set(placeholder.findall(TRANSLATIONS["ru"][key])))
        en_fields = sorted(set(placeholder.findall(TRANSLATIONS["en"][key])))
        assert ru_fields == en_fields, key


def test_tr_formats_and_falls_back():
    assert tr("ru", "nav.print") == "Печать"
    assert tr("en", "nav.print") == "Print Studio"
    assert tr("en", "preview.info.px", w=384, h=512) == "384 × 512 px"
    assert tr("de", "nav.print") == "Печать"
    assert tr("en", "missing.key") == "missing.key"


def test_normalize_language():
    assert normalize_language("ru-RU") == "ru"
    assert normalize_language("EN") == "en"
    assert normalize_language(None) == "ru"
    assert normalize_language("xx") == "ru"
    assert set(LANGUAGES) == {"ru", "en"}
