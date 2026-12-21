from printxen.ui import style


def test_theme_palettes_have_matching_keys():
    assert set(style.DARK) == set(style.LIGHT)
    assert style.normalize_theme("light") == "light"
    assert style.normalize_theme("dark") == "dark"
    assert style.normalize_theme("unknown") == "dark"


def test_stylesheet_uses_theme_tokens():
    dark_css = style.build_stylesheet("dark")
    light_css = style.build_stylesheet("light")
    assert dark_css != light_css
    assert style.DARK.bg in dark_css
    assert style.LIGHT.bg in light_css
    assert style.LIGHT.arrow_image in light_css
    assert style.DARK.arrow_image in dark_css
