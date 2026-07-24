"""Enterprise visual system for the HIL Test Case Converter."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import darkdetect
import qdarktheme
from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

# Pulsemo brand accent — electric cyan (site --accent: hsl(180 100% 45%)).
# Used sparingly on black/near-black surfaces.
DEFAULT_ACCENT = "#00D6D8"
PRODUCT_NAME = "Conversion Studio"
COMPANY_NAME = "Pulsemo"


@dataclass(frozen=True, slots=True)
class ThemeTokens:
    background: str
    surface: str
    surface_alt: str
    surface_raised: str
    sidebar: str
    sidebar_hover: str
    sidebar_active: str
    border: str
    border_strong: str
    text: str
    text_muted: str
    text_faint: str
    canvas_tint: str
    success: str = "#1F8A4C"
    warning: str = "#B7791F"
    danger: str = "#C53030"
    info: str = "#2B6CB0"


# Light mode mirrors pulsemo.com content sections (soft gray + deep navy).
LIGHT_TOKENS = ThemeTokens(
    background="#F8F9FA",
    surface="#FFFFFF",
    surface_alt="#F1F4F7",
    surface_raised="#FFFFFF",
    sidebar="#000000",
    sidebar_hover="#0A121C",
    sidebar_active="#001933",
    border="#CDD8E4",
    border_strong="#B5C4D4",
    text="#001933",
    text_muted="#3D5570",
    text_faint="#6B8299",
    canvas_tint="#E8EEF4",
    success="#157A3F",
    warning="#9A6700",
    danger="#B42318",
    info="#00264C",
)

# Dark mode: unified near-black family (no cold grey canvas fighting pure black).
DARK_TOKENS = ThemeTokens(
    background="#070809",
    surface="#0C0D10",
    surface_alt="#101114",
    surface_raised="#15171C",
    sidebar="#070809",
    sidebar_hover="#12141A",
    sidebar_active="#171A22",
    border="#22252C",
    border_strong="#2E323C",
    text="#F2F4F7",
    text_muted="#A0A8B4",
    text_faint="#6F7682",
    canvas_tint="#070809",
    success="#3DBE6E",
    warning="#E3A008",
    danger="#F04438",
    info="#4DB8FF",
)


def _font_dir() -> Path:
    from hil_test_case_converter.ui.assets import fonts_dir

    resolved = fonts_dir()
    if resolved is not None and resolved.is_dir():
        return resolved
    return Path.cwd() / "assets" / "fonts"


def register_application_fonts() -> str:
    """Load bundled IBM Plex and return the family name for QSS."""

    import logging

    font_dir = _font_dir()
    loaded_families: list[str] = []
    missing = 0
    for filename in (
        "IBMPlexSans-Regular.otf",
        "IBMPlexSans-Text.otf",
        "IBMPlexSans-Medium.otf",
        "IBMPlexSans-SemiBold.otf",
        "IBMPlexSans-Bold.otf",
        "IBMPlexMono-Regular.otf",
        "IBMPlexMono-Medium.otf",
    ):
        path = font_dir / filename
        if not path.is_file():
            missing += 1
            continue
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id >= 0:
            loaded_families.extend(QFontDatabase.applicationFontFamilies(font_id))
    if any("IBM Plex Sans" in family for family in loaded_families):
        return "IBM Plex Sans"
    logging.getLogger(__name__).warning(
        "IBM Plex fonts unavailable from %s (%s file(s) missing); using Segoe UI.",
        font_dir,
        missing,
    )
    return "Segoe UI"


class ThemeManager(QObject):
    """Owns theme persistence and the application-wide semantic stylesheet."""

    changed = Signal(str, str)

    def __init__(self, app: QApplication, settings: QSettings) -> None:
        super().__init__()
        self._app = app
        self._settings = settings
        self._font_family = register_application_fonts()
        self.mode = str(settings.value("appearance/theme", "dark"))
        self.accent = str(settings.value("appearance/accent", DEFAULT_ACCENT))
        if self.mode not in {"system", "dark", "light"}:
            self.mode = "dark"
        if not QColor(self.accent).isValid():
            self.accent = DEFAULT_ACCENT
        # Migrate prior default accents to Pulsemo cyan.
        if self.accent.upper() in {"#2F6FED", "#0C6B7A", "#0E7490"}:
            self.accent = DEFAULT_ACCENT

    @property
    def effective_mode(self) -> str:
        if self.mode != "system":
            return self.mode
        return "dark" if darkdetect.isDark() else "light"

    @property
    def tokens(self) -> ThemeTokens:
        return DARK_TOKENS if self.effective_mode == "dark" else LIGHT_TOKENS

    def apply(self, mode: str | None = None, accent: str | None = None) -> None:
        if mode is not None:
            normalized = mode.lower()
            if normalized not in {"system", "dark", "light"}:
                raise ValueError(f"Unsupported theme mode: {mode}")
            self.mode = normalized
        if accent is not None:
            if not QColor(accent).isValid():
                raise ValueError(f"Invalid accent color: {accent}")
            self.accent = QColor(accent).name().upper()

        effective = self.effective_mode
        tokens = self.tokens
        app_font = QFont(self._font_family, 12)
        app_font.setStyleHint(QFont.StyleHint.SansSerif)
        self._app.setFont(app_font)
        # Override qdarktheme's default dark canvas (#202124 cold grey) with our
        # Pulsemo near-black / light surfaces — additional_qss alone does not
        # cover every inherited panel/table/input background.
        qdarktheme.setup_theme(
            effective,
            custom_colors={
                "primary": self.accent,
                "[dark]": {
                    # Replace qdarktheme default #202124 cold grey canvas.
                    "background": DARK_TOKENS.background,
                    "background>panel": DARK_TOKENS.surface,
                    "background>table": DARK_TOKENS.surface,
                    "background>textarea": DARK_TOKENS.surface,
                    "background>popup": DARK_TOKENS.surface_raised,
                    "background>title": DARK_TOKENS.background,
                    "foreground": DARK_TOKENS.text,
                    "border": DARK_TOKENS.border_strong,
                    "input.background": DARK_TOKENS.surface_alt,
                    "statusBar.background": DARK_TOKENS.surface,
                    "toolbar.background": DARK_TOKENS.surface,
                    "tableSectionHeader.background": DARK_TOKENS.surface_alt,
                    "primary": self.accent,
                },
                "[light]": {
                    "background": LIGHT_TOKENS.background,
                    "background>panel": LIGHT_TOKENS.surface,
                    "background>table": LIGHT_TOKENS.surface,
                    "background>textarea": LIGHT_TOKENS.surface,
                    "background>popup": LIGHT_TOKENS.surface_raised,
                    "background>title": LIGHT_TOKENS.background,
                    "foreground": LIGHT_TOKENS.text,
                    "border": LIGHT_TOKENS.border_strong,
                    "input.background": LIGHT_TOKENS.surface_alt,
                    "statusBar.background": LIGHT_TOKENS.surface,
                    "toolbar.background": LIGHT_TOKENS.surface,
                    "tableSectionHeader.background": LIGHT_TOKENS.surface_alt,
                    "primary": self.accent,
                },
            },
            additional_qss=self._build_qss(tokens, self.accent, self._font_family),
        )
        self._settings.setValue("appearance/theme", self.mode)
        self._settings.setValue("appearance/accent", self.accent)

        palette = self._app.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(tokens.background))
        palette.setColor(QPalette.ColorRole.Base, QColor(tokens.surface))
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor(tokens.surface_alt))
        palette.setColor(QPalette.ColorRole.WindowText, QColor(tokens.text))
        palette.setColor(QPalette.ColorRole.Text, QColor(tokens.text))
        palette.setColor(QPalette.ColorRole.Button, QColor(tokens.surface))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor(tokens.text))
        palette.setColor(QPalette.ColorRole.Link, QColor(self.accent))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(self.accent))
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(tokens.text_faint))
        self._app.setPalette(palette)
        self._sync_windows_chrome(effective == "dark")
        self.changed.emit(self.mode, self.accent)

    def _sync_windows_chrome(self, dark: bool) -> None:
        from hil_test_case_converter.ui.windows_chrome import apply_windows_title_bar_theme

        for widget in self._app.topLevelWidgets():
            if widget.isWindow() and widget.winId():
                apply_windows_title_bar_theme(widget, dark=dark)

    @staticmethod
    def _build_qss(t: ThemeTokens, accent: str, font_family: str) -> str:
        accent_soft = QColor(accent)
        accent_soft.setAlpha(22)
        accent_soft_rgba = (
            f"rgba({accent_soft.red()}, {accent_soft.green()}, "
            f"{accent_soft.blue()}, {accent_soft.alpha()})"
        )
        # Primary buttons stay deep navy so cyan never floods the UI.
        primary_fill = "#00264C"
        primary_hover = "#00366A"
        primary_pressed = "#001933"
        success_soft = "rgba(31, 138, 76, 0.12)"
        warning_soft = "rgba(183, 121, 31, 0.14)"
        danger_soft = "rgba(197, 48, 48, 0.12)"
        info_soft = "rgba(43, 108, 176, 0.12)"
        monospace = '"IBM Plex Mono", "Cascadia Mono", "Consolas", "Courier New", monospace'
        return f"""
        * {{
            font-family: "{font_family}";
        }}
        QWidget {{
            font-size: 12.5px;
            color: {t.text};
        }}
        QMainWindow, QWidget#appRoot, QWidget[role="page"],
        QWidget[role="pageCanvas"], QWidget[page="true"],
        QStackedWidget {{
            background-color: {t.background};
            color: {t.text};
        }}
        QTabWidget::pane {{
            background-color: {t.background};
            border: 1px solid {t.border};
            border-radius: 8px;
        }}
        QDialog#productGuideDialog {{
            background-color: {t.background};
            color: {t.text};
        }}
        QWidget[role="guideCanvas"] {{
            background-color: {t.background};
        }}
        QScrollArea {{
            border: none;
            background: transparent;
        }}
        QScrollArea > QWidget > QWidget {{
            background: transparent;
        }}
        QFrame#sidebar {{
            background-color: {t.sidebar};
            border: none;
            border-right: 1px solid rgba(255, 255, 255, 0.06);
        }}
        /* Keep the rail seamless — no grey panels behind brand chrome. */
        QWidget#brandBlock,
        QWidget#sidebarBrandCopy,
        QWidget#sidebarDemoCopy,
        QWidget#workflowHintBox,
        QFrame#sidebar QLabel {{
            background-color: transparent;
            border: none;
        }}
        QFrame#sidebar QPushButton[role="sidebarControl"] {{
            background-color: transparent;
        }}
        QFrame#appHeader {{
            background-color: {t.surface};
            border: none;
            border-bottom: 1px solid {t.border};
        }}
        QFrame#demoModeBanner, QFrame[role="demoBanner"] {{
            background-color: {warning_soft};
            border: none;
            border-bottom: 1px solid rgba(183, 121, 31, 0.28);
        }}
        QFrame#workflowGuide, QFrame[role="workflowGuide"] {{
            background-color: {t.surface};
            border: none;
            border-bottom: 1px solid {t.border};
        }}
        QFrame#globalStatusBar {{
            background-color: {t.surface};
            border: none;
            border-top: 1px solid {t.border};
        }}
        QFrame[role="sidebarSeparator"] {{
            background-color: rgba(255, 255, 255, 0.08);
            border: none;
        }}
        QFrame[role="sidebarDemo"] {{
            background-color: rgba(12, 107, 122, 0.12);
            border: 1px solid rgba(12, 107, 122, 0.28);
            border-radius: 8px;
        }}
        QFrame[role="card"] {{
            background-color: {t.surface};
            border: 1px solid {t.border};
            border-radius: 8px;
        }}
        QFrame[role="softCard"] {{
            background-color: {t.surface_alt};
            border: 1px solid {t.border};
            border-radius: 8px;
        }}
        QFrame[role="hero"] {{
            background-color: {t.surface};
            border: 1px solid {t.border};
            border-left: 3px solid {accent};
            border-radius: 8px;
        }}
        QFrame[role="heroCard"] {{
            background-color: {t.surface};
            border: 1px solid {t.border};
            border-left: 3px solid {accent};
            border-radius: 8px;
        }}
        QFrame[role="heroInset"] {{
            background-color: {accent_soft_rgba};
            border: 1px solid {t.border_strong};
            border-radius: 8px;
        }}
        QFrame[role="inset"], QFrame[role="toolbar"] {{
            background-color: {t.surface_alt};
            border: 1px solid {t.border};
            border-radius: 8px;
        }}
        QFrame[role="dropZone"] {{
            background-color: {t.surface_alt};
            border: 1px dashed {t.border_strong};
            border-radius: 8px;
        }}
        QFrame[role="dropZone"]:hover, QFrame[role="dropZone"][dragActive="true"] {{
            background-color: {accent_soft_rgba};
            border-color: {accent};
            border-style: solid;
        }}
        QFrame[role="metric"] {{
            background-color: {t.surface};
            border: 1px solid {t.border};
            border-radius: 8px;
        }}
        QFrame[role="metric"]:hover {{
            border-color: {t.border_strong};
            background-color: {t.surface_raised};
        }}
        QFrame[role="accentPanel"] {{
            background-color: {accent_soft_rgba};
            border: 1px solid {accent};
            border-radius: 8px;
        }}
        QFrame[role="demoNotice"] {{
            background-color: {warning_soft};
            border: 1px solid rgba(183, 121, 31, 0.30);
            border-radius: 8px;
        }}
        QLabel {{
            color: {t.text};
            background: transparent;
        }}
        QLabel[role="pageTitle"] {{
            font-size: 24px;
            font-weight: 600;
            letter-spacing: -0.25px;
        }}
        QLabel[role="sectionTitle"] {{
            font-size: 14px;
            font-weight: 600;
            letter-spacing: -0.05px;
        }}
        QLabel[role="title"] {{
            font-size: 14px;
            font-weight: 600;
        }}
        QLabel[role="headerTitle"] {{
            color: {t.text};
            font-size: 14px;
            font-weight: 600;
            letter-spacing: -0.1px;
        }}
        QLabel[role="body"] {{
            color: {t.text};
            font-size: 12.5px;
            font-weight: 500;
        }}
        QLabel[role="bodyStrong"] {{
            color: {t.text};
            font-size: 12.5px;
            font-weight: 600;
        }}
        QLabel[role="fieldLabel"] {{
            color: {t.text_muted};
            font-size: 11px;
            font-weight: 600;
            letter-spacing: 0.25px;
        }}
        QLabel[role="eyebrow"] {{
            color: {accent};
            font-size: 10px;
            font-weight: 700;
            letter-spacing: 1.2px;
        }}
        QLabel[role="muted"] {{
            color: {t.text_muted};
            font-size: 12.5px;
            font-weight: 500;
        }}
        QLabel[role="caption"] {{
            color: {t.text_faint};
            font-size: 11px;
            font-weight: 500;
        }}
        QLabel[role="metricValue"] {{
            font-size: 28px;
            font-weight: 600;
            letter-spacing: -0.2px;
        }}
        QLabel[role="metricLabel"] {{
            color: {t.text_muted};
            font-size: 11px;
            font-weight: 600;
            letter-spacing: 0.3px;
        }}
        QLabel[role="mono"] {{
            font-family: {monospace};
            font-size: 11.5px;
        }}
        QLabel[role="sidebarBrand"] {{
            color: #F2F5F8;
            font-size: 13px;
            font-weight: 600;
            letter-spacing: -0.05px;
        }}
        QLabel[role="sidebarCaption"] {{
            color: #8A9AAB;
            font-size: 9px;
            font-weight: 700;
            letter-spacing: 1.5px;
        }}
        QLabel[role="sidebarBody"] {{
            color: #E4EDF6;
            font-size: 12px;
            font-weight: 500;
        }}
        QLabel[role="statusText"] {{
            color: {t.text_muted};
            font-size: 11.5px;
        }}
        QLabel[role="statusMode"] {{
            color: {t.text_faint};
            font-size: 9px;
            font-weight: 700;
            letter-spacing: 0.7px;
        }}
        QLabel[role="demoBannerTitle"] {{
            color: {t.warning};
            font-size: 10px;
            font-weight: 700;
            letter-spacing: 0.7px;
        }}
        QLabel[role="demoBannerBody"] {{
            color: {t.text_muted};
            font-size: 11.5px;
            font-weight: 500;
        }}
        QLabel[role="workflowHint"] {{
            color: {t.text_muted};
            font-size: 11.5px;
            font-weight: 500;
        }}
        QLabel[role="workflowConnector"] {{
            color: {t.text_faint};
            font-size: 16px;
            font-weight: 500;
        }}
        QLabel[role="dialogTitle"] {{
            color: {t.text};
            font-size: 20px;
            font-weight: 600;
            letter-spacing: -0.2px;
        }}
        QLabel[role="guideMark"] {{
            color: #FFFFFF;
            background-color: {accent};
            border-radius: 8px;
            font-size: 16px;
            font-weight: 700;
        }}
        QLabel[role="stepNumber"] {{
            color: {accent};
            background-color: {accent_soft_rgba};
            border: 1px solid {accent};
            border-radius: 12px;
            font-size: 11px;
            font-weight: 700;
        }}
        QLabel[role="capabilityMarker"] {{
            font-size: 13px;
            font-weight: 700;
        }}
        QLabel[role="logo"] {{
            color: #FFFFFF;
            background-color: transparent;
            border-radius: 0px;
            font-size: 12px;
            font-weight: 700;
            letter-spacing: 0.4px;
        }}
        QLabel[role="monogram"] {{
            color: #FFFFFF;
            background-color: transparent;
            border: none;
            border-radius: 0px;
            font-size: 13px;
            font-weight: 700;
            letter-spacing: 0.5px;
        }}
        QLabel[role="dropIcon"] {{
            color: {accent};
            font-size: 26px;
            font-weight: 600;
        }}
        QLabel[role="link"] {{
            color: {accent};
            font-size: 11.5px;
            font-weight: 600;
        }}
        QLabel[role="code"], QLabel[role="codeBlock"] {{
            color: {t.text};
            background-color: {t.surface_alt};
            border: 1px solid {t.border};
            border-radius: 8px;
            padding: 8px;
            font-family: {monospace};
            font-size: 11.5px;
        }}
        QLabel[role="callout"] {{
            color: {t.text_muted};
            background-color: {info_soft};
            border: 1px solid rgba(43, 108, 176, 0.28);
            border-radius: 6px;
            padding: 10px;
            font-size: 11.5px;
        }}
        QLabel[role="emptyState"] {{
            color: {t.text_muted};
            background-color: {t.surface_alt};
            border: 1px solid {t.border};
            border-radius: 6px;
            padding: 14px;
            font-size: 12px;
        }}
        QLabel[role="badge"], QLabel[role="statusBadge"] {{
            border-radius: 6px;
            padding: 3px 9px;
            font-size: 10.5px;
            font-weight: 600;
            letter-spacing: 0.2px;
        }}
        QLabel[role="badge"][status="success"],
        QLabel[role="statusBadge"][status="success"] {{
            color: {t.success};
            background-color: {success_soft};
            border: 1px solid rgba(31, 138, 76, 0.32);
        }}
        QLabel[role="badge"][status="warning"],
        QLabel[role="statusBadge"][status="warning"] {{
            color: {t.warning};
            background-color: {warning_soft};
            border: 1px solid rgba(183, 121, 31, 0.34);
        }}
        QLabel[role="badge"][status="danger"],
        QLabel[role="badge"][status="critical"],
        QLabel[role="statusBadge"][status="danger"],
        QLabel[role="statusBadge"][status="critical"] {{
            color: {t.danger};
            background-color: {danger_soft};
            border: 1px solid rgba(197, 48, 48, 0.34);
        }}
        QLabel[role="badge"][status="info"],
        QLabel[role="statusBadge"][status="info"] {{
            color: {t.info};
            background-color: {info_soft};
            border: 1px solid rgba(43, 108, 176, 0.30);
        }}
        QLabel[role="badge"][status="neutral"],
        QLabel[role="statusBadge"][status="neutral"] {{
            color: {t.text_muted};
            background-color: {t.surface_alt};
            border: 1px solid {t.border};
        }}
        QLabel[status="success"] {{ color: {t.success}; }}
        QLabel[status="warning"] {{ color: {t.warning}; }}
        QLabel[status="danger"], QLabel[status="critical"] {{ color: {t.danger}; }}
        QLabel[status="info"] {{ color: {t.info}; }}
        QPushButton {{
            min-height: 34px;
            border-radius: 8px;
            padding: 0 14px;
            font-size: 12.5px;
            font-weight: 600;
            outline: none;
        }}
        QPushButton[role="primary"] {{
            color: white;
            background-color: {primary_fill};
            border: 1px solid {primary_fill};
        }}
        QPushButton[role="primary"]:hover {{
            background-color: {primary_hover};
            border-color: {accent};
        }}
        QPushButton[role="primary"]:pressed {{
            background-color: {primary_pressed};
        }}
        QPushButton[role="secondary"] {{
            color: {t.text};
            background-color: {t.surface};
            border: 1px solid {t.border_strong};
        }}
        QPushButton[role="secondary"]:hover {{
            border-color: {accent};
            background-color: {accent_soft_rgba};
            color: {t.text};
        }}
        QPushButton[role="ghost"] {{
            color: {t.text_muted};
            background: transparent;
            border: 1px solid transparent;
        }}
        QPushButton[role="ghost"]:hover {{
            color: {t.text};
            background-color: {t.surface_alt};
            border-color: {t.border};
        }}
        QPushButton[role="ghost"]:focus,
        QPushButton[role="compact"]:focus {{
            color: {t.text};
            background-color: {t.surface_alt};
            border: 1px solid {t.border};
        }}
        QPushButton[role="headerAction"] {{
            color: {t.text};
            background-color: {t.surface};
            border: 1px solid {t.border_strong};
            min-height: 32px;
            padding: 0 12px;
        }}
        QPushButton[role="headerAction"]:hover {{
            border-color: {accent};
            background-color: {accent_soft_rgba};
        }}
        QPushButton[role="demoLink"] {{
            color: {t.warning};
            background: transparent;
            border: 1px solid rgba(183, 121, 31, 0.28);
            min-height: 28px;
            padding: 0 10px;
            font-size: 10.5px;
        }}
        QPushButton[role="demoLink"]:hover {{
            color: {t.text};
            background-color: {warning_soft};
            border-color: {t.warning};
        }}
        QPushButton[role="danger"] {{
            color: {t.danger};
            background-color: {danger_soft};
            border: 1px solid rgba(197, 48, 48, 0.40);
        }}
        QPushButton[role="compact"] {{
            min-height: 28px;
            padding: 0 10px;
            font-size: 11.5px;
        }}
        QPushButton[role="nav"] {{
            color: #9AADC2;
            text-align: left;
            background: transparent;
            border: none;
            border-radius: 8px;
            min-height: 36px;
            padding-left: 12px;
            font-size: 12.5px;
            font-weight: 500;
            letter-spacing: 0.01px;
        }}
        QPushButton[role="nav"]:hover {{
            color: #FFFFFF;
            background-color: {t.sidebar_hover};
        }}
        QPushButton[role="nav"]:checked {{
            color: #FFFFFF;
            background-color: {t.sidebar_active};
            border-left: 3px solid {accent};
            border-top-left-radius: 8px;
            border-bottom-left-radius: 8px;
            padding-left: 9px;
            font-weight: 600;
        }}
        QPushButton[role="nav"][collapsed="true"] {{
            text-align: center;
            padding: 0;
        }}
        QPushButton[role="sidebarControl"] {{
            color: #9AADC2;
            background: transparent;
            border: 1px solid transparent;
            border-radius: 8px;
            padding: 0;
        }}
        QPushButton[role="sidebarControl"]:hover {{
            color: #FFFFFF;
            background-color: {t.sidebar_hover};
            border-color: rgba(255, 255, 255, 0.08);
        }}
        QPushButton[role="workflowStep"] {{
            color: {t.text_muted};
            background-color: {t.surface_alt};
            border: 1px solid {t.border};
            border-radius: 8px;
            min-height: 38px;
            max-height: 38px;
            padding: 0 12px;
            text-align: left;
            font-size: 11px;
            font-weight: 600;
        }}
        QPushButton[role="workflowStep"]:hover {{
            color: {t.text};
            border-color: {t.border_strong};
            background-color: {t.surface_raised};
        }}
        QPushButton[role="workflowStep"][state="complete"] {{
            color: {t.success};
            background-color: {success_soft};
            border-color: rgba(31, 138, 76, 0.28);
        }}
        QPushButton[role="workflowStep"][state="current"],
        QPushButton[role="workflowStep"][state="ready"] {{
            color: {accent};
            background-color: {accent_soft_rgba};
            border-color: rgba({accent_soft.red()}, {accent_soft.green()}, {accent_soft.blue()}, 0.40);
        }}
        QPushButton[role="workflowStep"][state="attention"] {{
            color: {t.warning};
            background-color: {warning_soft};
            border-color: rgba(183, 121, 31, 0.34);
        }}
        QPushButton[role="workflowStep"][state="locked"] {{
            color: {t.text_faint};
            background-color: {t.surface_alt};
            border-color: {t.border};
        }}
        QPushButton[role="workflowStep"]:checked {{
            color: {t.text};
            background-color: {accent_soft_rgba};
            border: 1px solid {accent};
            font-weight: 700;
        }}
        QPushButton[role="workflowStep"][compact="true"] {{
            padding: 0 8px;
            font-size: 10.5px;
        }}
        QPushButton[role="guideRoute"] {{
            color: {t.text};
            background-color: {t.surface};
            border: 1px solid {t.border};
            border-radius: 8px;
            min-height: 54px;
            padding: 0;
            text-align: left;
        }}
        QPushButton[role="guideRoute"]:hover {{
            background-color: {accent_soft_rgba};
            border-color: {accent};
        }}
        QPushButton[role="actionTile"] {{
            min-height: 50px;
            color: {t.text};
            background-color: {t.surface};
            border: 1px solid {t.border};
            border-radius: 8px;
            padding: 8px 12px;
            text-align: left;
            font-size: 12px;
            font-weight: 600;
        }}
        QPushButton[role="actionTile"]:hover {{
            border-color: {accent};
            background-color: {accent_soft_rgba};
        }}
        QPushButton:disabled {{
            color: {t.text_faint};
            background-color: {t.surface_alt};
            border-color: {t.border};
        }}
        QCheckBox:disabled, QRadioButton:disabled,
        QLineEdit:disabled, QComboBox:disabled,
        QSpinBox:disabled, QDoubleSpinBox:disabled {{
            color: {t.text_muted};
        }}
        QPushButton:focus {{
            border: 2px solid {accent};
        }}
        QPushButton[role="nav"]:focus {{
            color: #FFFFFF;
            background-color: {t.sidebar_hover};
            border: 1px solid {accent};
            padding-left: 11px;
        }}
        QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit {{
            background-color: {t.surface};
            color: {t.text};
            border: 1px solid {t.border_strong};
            border-radius: 8px;
            min-height: 34px;
            padding: 0 10px;
            selection-background-color: {accent};
        }}
        QLineEdit[role="search"] {{
            padding-left: 12px;
            background-color: {t.surface_alt};
        }}
        QTextEdit {{
            padding: 9px;
        }}
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus,
        QDoubleSpinBox:focus, QTextEdit:focus {{
            border: 1px solid {accent};
            background-color: {t.surface};
        }}
        QCheckBox, QRadioButton {{
            color: {t.text};
            spacing: 8px;
            font-size: 12.5px;
        }}
        QTableView, QTreeView, QListView {{
            background-color: {t.surface};
            alternate-background-color: {t.surface_alt};
            color: {t.text};
            border: 1px solid {t.border};
            border-radius: 8px;
            gridline-color: {t.border};
            selection-background-color: {accent_soft_rgba};
            selection-color: {t.text};
            outline: 0;
            font-size: 12.5px;
        }}
        QTableView:focus, QTreeView:focus, QListView:focus {{
            border: 1px solid {accent};
        }}
        QTableView::item, QTreeView::item, QListView::item {{
            min-height: 32px;
            padding: 4px 8px;
            border: none;
        }}
        QTableView::item:selected, QTreeView::item:selected, QListView::item:selected {{
            border-left: 2px solid {accent};
        }}
        QHeaderView {{
            background-color: {t.surface_alt};
        }}
        QHeaderView::section {{
            background-color: {t.surface_alt};
            color: {t.text_muted};
            border: none;
            border-right: 1px solid {t.border};
            border-bottom: 1px solid {t.border};
            padding: 9px 10px;
            font-size: 10.5px;
            font-weight: 700;
            letter-spacing: 0.4px;
        }}
        QHeaderView::section:checked,
        QHeaderView::section:hover,
        QHeaderView::section:pressed {{
            color: {t.text};
        }}
        QTabWidget::pane {{
            border: 1px solid {t.border};
            border-radius: 8px;
            background-color: {t.surface};
            top: -1px;
        }}
        QTabBar::tab {{
            color: {t.text_muted};
            background: transparent;
            border: none;
            padding: 9px 14px;
            font-weight: 600;
            font-size: 12px;
        }}
        QTabBar::tab:selected {{
            color: {accent};
            border-bottom: 2px solid {accent};
        }}
        QTabBar::tab:hover {{
            color: {t.text};
            background-color: {t.surface_alt};
        }}
        QTabBar::tab:focus {{
            color: {accent};
            border: 1px solid {accent};
        }}
        QProgressBar {{
            background-color: {t.surface_alt};
            color: {t.text};
            border: 1px solid {t.border};
            border-radius: 4px;
            min-height: 8px;
            max-height: 8px;
            text-align: center;
        }}
        QProgressBar::chunk {{
            background-color: {accent};
            border-radius: 3px;
        }}
        QSplitter::handle {{
            background-color: {t.border};
            width: 6px;
        }}
        QScrollBar:vertical {{
            background: transparent;
            width: 9px;
            margin: 2px;
        }}
        QScrollBar::handle:vertical {{
            background-color: {t.border_strong};
            border-radius: 4px;
            min-height: 28px;
        }}
        QScrollBar::handle:vertical:hover {{
            background-color: {t.text_faint};
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
            background: transparent;
            border: none;
            height: 0;
        }}
        QScrollBar:horizontal {{
            background: transparent;
            height: 9px;
            margin: 2px;
        }}
        QScrollBar::handle:horizontal {{
            background-color: {t.border_strong};
            border-radius: 4px;
            min-width: 28px;
        }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
        QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
            background: transparent;
            border: none;
            width: 0;
        }}
        QMenu {{
            color: {t.text};
            background-color: {t.surface_raised};
            border: 1px solid {t.border_strong};
            border-radius: 8px;
            padding: 6px;
        }}
        QMenu::item {{
            border-radius: 5px;
            padding: 7px 22px 7px 10px;
        }}
        QMenu::item:selected {{
            color: {t.text};
            background-color: {accent_soft_rgba};
        }}
        QToolTip {{
            background-color: {t.surface_raised};
            color: {t.text};
            border: 1px solid {t.border_strong};
            border-radius: 5px;
            padding: 7px;
            font-size: 11.5px;
        }}
        QFrame[role="separator"] {{
            background-color: {t.border};
            max-height: 1px;
        }}
        QFrame[role="divider"] {{
            background-color: {t.border};
            border: none;
            max-height: 1px;
        }}
        QFrame[role="toast"] {{
            background-color: {t.surface_raised};
            border: 1px solid {t.border_strong};
            border-left: 3px solid {accent};
            border-radius: 8px;
        }}
        """
