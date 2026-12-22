from printxen.ui import style


def test_theme_palettes_have_matching_keys():
    assert set(style.DARK) == set(style.LIGHT)
    assert style.normalize_theme("light") == "light"
    assert style.normalize_theme("dark") == "dark"
    assert style.normalize_theme("unknown") == "dark"


def test_theme_tokens_are_used_for_flet_theme():
    dark = style.flet_theme("dark")
    light = style.flet_theme("light")
    assert dark.color_scheme.primary == style.DARK.accent
    assert light.color_scheme.primary == style.LIGHT.accent
    assert dark.scaffold_bgcolor == style.DARK.bg
    assert light.scaffold_bgcolor == style.LIGHT.bg
    assert style.theme_mode("light").name == "LIGHT"
    assert style.theme_mode("dark").name == "DARK"
    assert style.theme_mode("weird").name == "DARK"


def test_brand_accent_colors_present():
    # Neon accents requested for the icon / design language.
    assert style.DARK.accent == "#16D46C"
    assert style.DARK.accent_2 == "#7CF2A9"
