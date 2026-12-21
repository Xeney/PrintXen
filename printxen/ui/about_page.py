"""About page with feature highlights and credits."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..i18n import tr
from . import style as ui_style
from .style import ASSETS_DIR
from .widgets import Card, svg_icon


class AboutPage(QWidget):
    def __init__(self, language: str = "ru", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.lang = language
        self._feature_labels: list[tuple[QLabel, QLabel, str, str]] = []
        self._badges: list[tuple[QLabel, str]] = []
        self._build_ui()
        self.retranslate(language)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 10, 6)
        layout.setSpacing(16)
        scroll.setWidget(container)
        root.addWidget(scroll)

        # Hero card
        hero = QFrame()
        hero.setObjectName("CardAccent")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(28, 26, 28, 26)
        hero_layout.setSpacing(24)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(116, 116)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = QPixmap(str(ASSETS_DIR / "icon_rounded.png"))
        if not pixmap.isNull():
            self.icon_label.setPixmap(
                pixmap.scaled(
                    116,
                    116,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        hero_layout.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignTop)
        hero_text = QVBoxLayout()
        hero_text.setContentsMargins(0, 0, 0, 0)
        hero_text.setSpacing(6)
        self.hero_title = QLabel("")
        self.hero_title.setObjectName("PageTitle")
        hero_text.addWidget(self.hero_title)
        self.hero_subtitle = QLabel("")
        self.hero_subtitle.setObjectName("BrandLink")
        hero_text.addWidget(self.hero_subtitle)
        self.hero_desc = QLabel("")
        self.hero_desc.setObjectName("Muted")
        self.hero_desc.setWordWrap(True)
        self.hero_desc.setMaximumWidth(680)
        hero_text.addWidget(self.hero_desc)
        self.hero_version = QLabel("")
        self.hero_version.setObjectName("Tiny")
        hero_text.addWidget(self.hero_version)
        hero_layout.addLayout(hero_text, 1)
        layout.addWidget(hero)

        # Features
        self.features_title = QLabel("")
        self.features_title.setObjectName("SectionTitle")
        layout.addWidget(self.features_title)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)
        features = [
            ("sparkles", "about.feature.preview.title", "about.feature.preview.text"),
            ("globe", "about.feature.lang.title", "about.feature.lang.text"),
            ("sliders", "about.feature.settings.title", "about.feature.settings.text"),
            ("printer", "about.feature.models.title", "about.feature.models.text"),
            ("shield", "about.feature.offline.title", "about.feature.offline.text"),
        ]
        for index, (icon_name, title_key, text_key) in enumerate(features):
            card = Card(soft=True)
            header = QHBoxLayout()
            header.setContentsMargins(0, 0, 0, 0)
            header.setSpacing(10)
            badge = QLabel()
            badge.setFixedSize(34, 34)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            title = QLabel("")
            title.setObjectName("SectionTitle")
            header.addWidget(badge)
            header.addWidget(title, 1)
            card.body.addLayout(header)
            text = QLabel("")
            text.setObjectName("Muted")
            text.setWordWrap(True)
            card.body.addWidget(text)
            grid.addWidget(card, index // 3, index % 3)
            self._feature_labels.append((title, text, title_key, text_key))
            self._badges.append((badge, icon_name))
            self._style_badge(badge, icon_name)
        for column in range(3):
            grid.setColumnStretch(column, 1)
        layout.addLayout(grid)

        # Credits
        self.credits_card = Card()
        self.credits_title = QLabel("")
        self.credits_title.setObjectName("SectionTitle")
        self.credits_card.body.addWidget(self.credits_title)
        self.credits_text = QLabel("")
        self.credits_text.setObjectName("Muted")
        self.credits_text.setWordWrap(True)
        self.credits_card.body.addWidget(self.credits_text)
        self.made_label = QLabel("")
        self.made_label.setObjectName("Tiny")
        self.credits_card.body.addWidget(self.made_label)
        layout.addWidget(self.credits_card)
        layout.addStretch(1)

    @staticmethod
    def _style_badge(badge: QLabel, icon_name: str) -> None:
        palette = ui_style.current_palette()
        badge.setPixmap(svg_icon(icon_name, palette.check_icon, 18).pixmap(18, 18))
        badge.setStyleSheet(
            f"background-color: {palette.icon_badge_bg}; "
            f"border: 1px solid {palette.icon_badge_border}; border-radius: 10px;"
        )

    def on_theme_changed(self) -> None:
        for badge, icon_name in self._badges:
            self._style_badge(badge, icon_name)

    def retranslate(self, language: str) -> None:
        self.lang = language
        t = lambda key, **kw: tr(language, key, **kw)
        self.hero_title.setText(t("about.hero.title"))
        self.hero_subtitle.setText(t("about.hero.subtitle"))
        self.hero_desc.setText(t("about.hero.desc"))
        self.hero_version.setText(t("about.version", version=__version__))
        self.features_title.setText(t("about.features.title"))
        for title, text, title_key, text_key in self._feature_labels:
            title.setText(t(title_key))
            text.setText(t(text_key))
        self.credits_title.setText(t("about.credits.title"))
        self.credits_text.setText(t("about.credits.text"))
        self.made_label.setText(t("about.made"))
