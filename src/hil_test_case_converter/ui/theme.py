from __future__ import annotations

import sys
from dataclasses import dataclass

import darkdetect
import qdarktheme
from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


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
    success: str = "#22C55E"
    warning: str = "#F59E0B"
    danger: str = "#EF4444"
    info: str = "#38BDF8"


LIGHT_TOKENS = ThemeTokens(
    background="#F4F7FB",
    surface="#FFFFFF",
    surface_alt="#F7F9FC",
    surface_raised="#FFFFFF",
    sidebar="#101725",
    sidebar_hover="#1A2536",
    sidebar_active="#1D3556",
    border="#DCE4EE",
    border_strong="#C5D0DE",
    text="#172131",
    text_muted="#5A6879",
    text_faint="#66758A",
    success="#15803D",
    warning="#985500",
    danger="#C81E1E",
    info="#0369A1",
)

DARK_TOKENS = ThemeTokens(
    background="#0A1019",
    surface="#111A26",
    surface_alt="#162230",
    surface_raised="#1A2737",
    sidebar="#080E17",
    sidebar_hover="#131F30",
    sidebar_active="#173252",
    border="#263548",
    border_strong="#3A4B60",
    text="#EEF3F9",
    text_muted="#A3B0C0",
    text_faint="#748296",
)


class ThemeManager(QObject):
    """Owns theme persistence and the application-wide semantic stylesheet."""

    changed = Signal(str, str)

    def __init__(self, app: QApplication, settings: QSettings) -> None:
        super().__init__()
        self._app = app
        self._settings = settings
        self.mode = str(settings.value("appearance/theme", "system"))
        self.accent = str(settings.value("appearance/accent", "#2F6FED"))
        if self.mode not in {"system", "dark", "light"}:
            self.mode = "system"
        if not QColor(self.accent).isValid():
            self.accent = "#2F6FED"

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
        qdarktheme.setup_theme(
            effective,
            custom_colors={"primary": self.accent},
            additional_qss=self._build_qss(self.tokens, self.accent),
        )
        self._settings.setValue("appearance/theme", self.mode)
        self._settings.setValue("appearance/accent", self.accent)

        palette = self._app.palette()
        palette.setColor(QPalette.ColorRole.Link, QColor(self.accent))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(self.accent))
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(self.tokens.text_faint))
        self._app.setPalette(palette)
        self.changed.emit(self.mode, self.accent)

    @staticmethod
    def _build_qss(t: ThemeTokens, accent: str) -> str:
        accent_hover = QColor(accent).lighter(112).name()
        accent_pressed = QColor(accent).darker(112).name()
        accent_soft = QColor(accent)
        accent_soft.setAlpha(35)
        accent_soft_rgba = (
            f"rgba({accent_soft.red()}, {accent_soft.green()}, "
            f"{accent_soft.blue()}, {accent_soft.alpha()})"
        )
        success_soft = "rgba(34, 197, 94, 0.14)"
        warning_soft = "rgba(245, 158, 11, 0.15)"
        danger_soft = "rgba(239, 68, 68, 0.14)"
        info_soft = "rgba(56, 189, 248, 0.14)"
        # Windows uses the requested enterprise system face. Other platforms keep
        # Qt's native application font so local review builds do not substitute or
        # warn about a Windows-only family.
        application_font = (
            '* { font-family: "Segoe UI"; }'
            if sys.platform.startswith("win")
            else ""
        )
        monospace_font = (
            '"Cascadia Mono"'
            if sys.platform.startswith("win")
            else '"Menlo"'
            if sys.platform == "darwin"
            else "monospace"
        )
        return f"""
        {application_font}
        QWidget {{
            font-size: 12px;
        }}
        QMainWindow, QWidget#appRoot, QWidget[role="page"],
        QWidget[role="pageCanvas"], QWidget[page="true"] {{
            background-color: {t.background};
            color: {t.text};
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
        }}
        QWidget#sidebarBrandCopy, QWidget#sidebarDemoCopy,
        QWidget#workflowHintBox {{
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
            border-bottom: 1px solid rgba(245, 158, 11, 0.32);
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
            background-color: rgba(255, 255, 255, 0.10);
            border: none;
        }}
        QFrame[role="sidebarDemo"] {{
            background-color: rgba(245, 158, 11, 0.07);
            border: 1px solid rgba(245, 158, 11, 0.18);
            border-radius: 10px;
        }}
        QFrame[role="card"] {{
            background-color: {t.surface};
            border: 1px solid {t.border};
            border-radius: 12px;
        }}
        QFrame[role="softCard"] {{
            background-color: {t.surface_alt};
            border: 1px solid {t.border};
            border-radius: 10px;
        }}
        QFrame[role="hero"] {{
            background-color: {t.surface};
            border: 1px solid {t.border};
            border-left: 4px solid {accent};
            border-radius: 14px;
        }}
        QFrame[role="heroCard"] {{
            background-color: {t.surface};
            border: 1px solid {t.border};
            border-left: 4px solid {accent};
            border-radius: 14px;
        }}
        QFrame[role="heroInset"] {{
            background-color: {accent_soft_rgba};
            border: 1px solid {t.border_strong};
            border-radius: 10px;
        }}
        QFrame[role="inset"], QFrame[role="toolbar"] {{
            background-color: {t.surface_alt};
            border: 1px solid {t.border};
            border-radius: 9px;
        }}
        QFrame[role="dropZone"] {{
            background-color: {t.surface_alt};
            border: 2px dashed {t.border_strong};
            border-radius: 12px;
        }}
        QFrame[role="dropZone"]:hover, QFrame[role="dropZone"][dragActive="true"] {{
            background-color: {accent_soft_rgba};
            border-color: {accent};
        }}
        QFrame[role="metric"] {{
            background-color: {t.surface};
            border: 1px solid {t.border};
            border-radius: 12px;
        }}
        QFrame[role="metric"]:hover {{
            border-color: {t.border_strong};
            background-color: {t.surface_raised};
        }}
        QFrame[role="accentPanel"] {{
            background-color: {accent_soft_rgba};
            border: 1px solid {accent};
            border-radius: 12px;
        }}
        QFrame[role="demoNotice"] {{
            background-color: {warning_soft};
            border: 1px solid rgba(245, 158, 11, 0.34);
            border-radius: 11px;
        }}
        QLabel {{
            color: {t.text};
            background: transparent;
        }}
        QLabel[role="pageTitle"] {{
            font-size: 25px;
            font-weight: 700;
        }}
        QLabel[role="sectionTitle"] {{
            font-size: 15px;
            font-weight: 650;
        }}
        QLabel[role="title"] {{
            font-size: 16px;
            font-weight: 650;
        }}
        QLabel[role="headerTitle"] {{
            color: {t.text};
            font-size: 14px;
            font-weight: 700;
        }}
        QLabel[role="body"] {{
            color: {t.text};
            font-size: 13px;
        }}
        QLabel[role="bodyStrong"] {{
            color: {t.text};
            font-size: 12px;
            font-weight: 650;
        }}
        QLabel[role="fieldLabel"] {{
            color: {t.text_muted};
            font-size: 11px;
            font-weight: 650;
        }}
        QLabel[role="eyebrow"] {{
            color: {t.text_faint};
            font-size: 10px;
            font-weight: 700;
            letter-spacing: 0.6px;
        }}
        QLabel[role="muted"] {{
            color: {t.text_muted};
            font-size: 12px;
        }}
        QLabel[role="caption"] {{
            color: {t.text_faint};
            font-size: 11px;
            font-weight: 550;
        }}
        QLabel[role="metricValue"] {{
            font-size: 25px;
            font-weight: 720;
        }}
        QLabel[role="metricLabel"] {{
            color: {t.text_muted};
            font-size: 12px;
            font-weight: 550;
        }}
        QLabel[role="mono"] {{
            font-family: {monospace_font};
            font-size: 11px;
        }}
        QLabel[role="sidebarBrand"] {{
            color: #FFFFFF;
            font-size: 15px;
            font-weight: 700;
        }}
        QLabel[role="sidebarCaption"] {{
            color: #8FA1B7;
            font-size: 9px;
            font-weight: 700;
            letter-spacing: 0.5px;
        }}
        QLabel[role="sidebarBody"] {{
            color: #E6EDF6;
            font-size: 11px;
            font-weight: 600;
        }}
        QLabel[role="statusText"] {{
            color: {t.text_muted};
            font-size: 11px;
        }}
        QLabel[role="statusMode"] {{
            color: {t.text_faint};
            font-size: 9px;
            font-weight: 700;
            letter-spacing: 0.5px;
        }}
        QLabel[role="demoBannerTitle"] {{
            color: {t.warning};
            font-size: 10px;
            font-weight: 800;
            letter-spacing: 0.5px;
        }}
        QLabel[role="demoBannerBody"] {{
            color: {t.text_muted};
            font-size: 11px;
            font-weight: 550;
        }}
        QLabel[role="workflowHint"] {{
            color: {t.text_muted};
            font-size: 11px;
            font-weight: 600;
        }}
        QLabel[role="workflowConnector"] {{
            color: {t.text_faint};
            font-size: 17px;
            font-weight: 500;
        }}
        QLabel[role="dialogTitle"] {{
            color: {t.text};
            font-size: 20px;
            font-weight: 720;
        }}
        QLabel[role="guideMark"] {{
            color: #FFFFFF;
            background-color: {accent};
            border-radius: 12px;
            font-size: 19px;
            font-weight: 800;
        }}
        QLabel[role="stepNumber"] {{
            color: {accent};
            background-color: {accent_soft_rgba};
            border: 1px solid {accent};
            border-radius: 15px;
            font-size: 11px;
            font-weight: 800;
        }}
        QLabel[role="capabilityMarker"] {{
            font-size: 13px;
            font-weight: 800;
        }}
        QLabel[role="logo"] {{
            color: #FFFFFF;
            background-color: {accent};
            border-radius: 9px;
            font-size: 14px;
            font-weight: 800;
        }}
        QLabel[role="monogram"] {{
            color: #FFFFFF;
            background-color: {accent};
            border: 1px solid {accent_hover};
            border-radius: 11px;
            font-size: 14px;
            font-weight: 800;
        }}
        QLabel[role="dropIcon"] {{
            color: {accent};
            font-size: 27px;
            font-weight: 700;
        }}
        QLabel[role="link"] {{
            color: {accent};
            font-size: 11px;
            font-weight: 700;
        }}
        QLabel[role="code"], QLabel[role="codeBlock"] {{
            color: {t.text};
            background-color: {t.surface_alt};
            border: 1px solid {t.border};
            border-radius: 7px;
            padding: 7px;
            font-family: {monospace_font};
            font-size: 11px;
        }}
        QLabel[role="callout"] {{
            color: {t.text_muted};
            background-color: {info_soft};
            border: 1px solid rgba(56, 189, 248, 0.30);
            border-radius: 8px;
            padding: 9px;
            font-size: 11px;
        }}
        QLabel[role="emptyState"] {{
            color: {t.text_muted};
            background-color: {t.surface_alt};
            border: 1px solid {t.border};
            border-radius: 8px;
            padding: 12px;
            font-size: 11px;
        }}
        QLabel[role="badge"], QLabel[role="statusBadge"] {{
            border-radius: 9px;
            padding: 3px 8px;
            font-size: 11px;
            font-weight: 650;
        }}
        QLabel[role="badge"][status="success"],
        QLabel[role="statusBadge"][status="success"] {{
            color: {t.success};
            background-color: {success_soft};
            border: 1px solid rgba(34, 197, 94, 0.35);
        }}
        QLabel[role="badge"][status="warning"],
        QLabel[role="statusBadge"][status="warning"] {{
            color: {t.warning};
            background-color: {warning_soft};
            border: 1px solid rgba(245, 158, 11, 0.35);
        }}
        QLabel[role="badge"][status="danger"],
        QLabel[role="badge"][status="critical"],
        QLabel[role="statusBadge"][status="danger"],
        QLabel[role="statusBadge"][status="critical"] {{
            color: {t.danger};
            background-color: {danger_soft};
            border: 1px solid rgba(239, 68, 68, 0.36);
        }}
        QLabel[role="badge"][status="info"],
        QLabel[role="statusBadge"][status="info"] {{
            color: {t.info};
            background-color: {info_soft};
            border: 1px solid rgba(56, 189, 248, 0.32);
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
            min-height: 32px;
            border-radius: 8px;
            padding: 0 13px;
            font-size: 12px;
            font-weight: 620;
            outline: none;
        }}
        QPushButton[role="primary"] {{
            color: white;
            background-color: {accent};
            border: 1px solid {accent};
        }}
        QPushButton[role="primary"]:hover {{
            background-color: {accent_hover};
            border-color: {accent_hover};
        }}
        QPushButton[role="primary"]:pressed {{
            background-color: {accent_pressed};
        }}
        QPushButton[role="secondary"] {{
            color: {t.text};
            background-color: {t.surface_alt};
            border: 1px solid {t.border_strong};
        }}
        QPushButton[role="secondary"]:hover {{
            border-color: {accent};
            background-color: {accent_soft_rgba};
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
        QPushButton[role="headerAction"] {{
            color: {t.text_muted};
            background-color: {t.surface_alt};
            border: 1px solid {t.border};
            min-height: 30px;
            padding: 0 11px;
        }}
        QPushButton[role="headerAction"]:hover {{
            color: {t.text};
            border-color: {accent};
            background-color: {accent_soft_rgba};
        }}
        QPushButton[role="demoLink"] {{
            color: {t.warning};
            background: transparent;
            border: 1px solid rgba(245, 158, 11, 0.26);
            min-height: 27px;
            padding: 0 10px;
            font-size: 10px;
        }}
        QPushButton[role="demoLink"]:hover {{
            color: {t.text};
            background-color: {warning_soft};
            border-color: {t.warning};
        }}
        QPushButton[role="danger"] {{
            color: {t.danger};
            background-color: {danger_soft};
            border: 1px solid rgba(239, 68, 68, 0.42);
        }}
        QPushButton[role="compact"] {{
            min-height: 27px;
            padding: 0 9px;
            font-size: 11px;
        }}
        QPushButton[role="nav"] {{
            color: #AAB8C8;
            text-align: left;
            background: transparent;
            border: none;
            border-radius: 9px;
            min-height: 38px;
            padding-left: 13px;
            font-size: 12px;
            font-weight: 550;
        }}
        QPushButton[role="nav"]:hover {{
            color: #FFFFFF;
            background-color: {t.sidebar_hover};
        }}
        QPushButton[role="nav"]:checked {{
            color: #FFFFFF;
            background-color: {t.sidebar_active};
            border-left: 3px solid {accent};
            padding-left: 10px;
            font-weight: 680;
        }}
        QPushButton[role="nav"][collapsed="true"] {{
            text-align: center;
            padding: 0;
        }}
        QPushButton[role="sidebarControl"] {{
            color: #AAB8C8;
            background: transparent;
            border: 1px solid transparent;
            border-radius: 7px;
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
            border-radius: 9px;
            min-height: 36px;
            max-height: 36px;
            padding: 0 10px;
            text-align: left;
            font-size: 10px;
            font-weight: 620;
        }}
        QPushButton[role="workflowStep"]:hover {{
            color: {t.text};
            border-color: {t.border_strong};
            background-color: {t.surface_raised};
        }}
        QPushButton[role="workflowStep"][state="complete"] {{
            color: {t.success};
            background-color: {success_soft};
            border-color: rgba(34, 197, 94, 0.27);
        }}
        QPushButton[role="workflowStep"][state="current"],
        QPushButton[role="workflowStep"][state="ready"] {{
            color: {accent};
            background-color: {accent_soft_rgba};
            border-color: rgba({accent_soft.red()}, {accent_soft.green()}, {accent_soft.blue()}, 0.30);
        }}
        QPushButton[role="workflowStep"][state="attention"] {{
            color: {t.warning};
            background-color: {warning_soft};
            border-color: rgba(245, 158, 11, 0.32);
        }}
        QPushButton[role="workflowStep"][state="locked"] {{
            color: {t.text_faint};
            background-color: {t.surface_alt};
            border-color: {t.border};
        }}
        QPushButton[role="workflowStep"]:checked {{
            color: {t.text};
            background-color: {accent_soft_rgba};
            border: 2px solid {accent};
            font-weight: 720;
        }}
        QPushButton[role="workflowStep"][compact="true"] {{
            padding: 0 8px;
            font-size: 10px;
        }}
        QPushButton[role="guideRoute"] {{
            color: {t.text};
            background-color: {t.surface};
            border: 1px solid {t.border};
            border-radius: 10px;
            min-height: 54px;
            padding: 0;
            text-align: left;
        }}
        QPushButton[role="guideRoute"]:hover {{
            background-color: {accent_soft_rgba};
            border-color: {accent};
        }}
        QPushButton[role="actionTile"] {{
            min-height: 48px;
            color: {t.text};
            background-color: {t.surface_alt};
            border: 1px solid {t.border};
            border-radius: 9px;
            padding: 7px 11px;
            text-align: left;
            font-size: 11px;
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
            padding-left: 12px;
        }}
        QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit {{
            background-color: {t.surface_alt};
            color: {t.text};
            border: 1px solid {t.border_strong};
            border-radius: 7px;
            min-height: 32px;
            padding: 0 9px;
            selection-background-color: {accent};
        }}
        QLineEdit[role="search"] {{
            padding-left: 12px;
        }}
        QTextEdit {{
            padding: 8px;
        }}
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus,
        QDoubleSpinBox:focus, QTextEdit:focus {{
            border: 2px solid {accent};
        }}
        QCheckBox, QRadioButton {{
            color: {t.text};
            spacing: 7px;
            font-size: 12px;
        }}
        QTableView, QTreeView, QListView {{
            background-color: {t.surface};
            alternate-background-color: {t.surface_alt};
            color: {t.text};
            border: 1px solid {t.border};
            border-radius: 9px;
            gridline-color: {t.border};
            selection-background-color: {accent_soft_rgba};
            selection-color: {t.text};
            outline: 0;
        }}
        QTableView:focus, QTreeView:focus, QListView:focus {{
            border: 2px solid {accent};
        }}
        QTableView::item, QTreeView::item, QListView::item {{
            min-height: 29px;
            padding: 3px 7px;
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
            color: {t.text};
            border: none;
            border-right: 1px solid {t.border};
            border-bottom: 1px solid {t.border};
            padding: 8px;
            font-size: 11px;
            font-weight: 650;
        }}
        QHeaderView::section:checked,
        QHeaderView::section:hover,
        QHeaderView::section:pressed {{
            color: {t.text};
        }}
        QTabWidget::pane {{
            border: 1px solid {t.border};
            border-radius: 10px;
            background-color: {t.surface};
            top: -1px;
        }}
        QTabBar::tab {{
            color: {t.text_muted};
            background: transparent;
            border: none;
            padding: 8px 12px;
            font-weight: 600;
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
            border-radius: 6px;
            min-height: 11px;
            max-height: 11px;
            text-align: center;
        }}
        QProgressBar::chunk {{
            background-color: {accent};
            border-radius: 5px;
        }}
        QSplitter::handle {{
            background-color: {t.border};
            width: 7px;
        }}
        QScrollBar:vertical {{
            background: transparent;
            width: 10px;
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
            height: 10px;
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
            padding: 5px;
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
            padding: 6px;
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
            border-left: 4px solid {accent};
            border-radius: 10px;
        }}
        """
