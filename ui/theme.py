"""亮/暗主题、课程配色与全局 QSS。

颜色只在这里定义，其他模块通过 Palette 取用。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from PySide6.QtGui import QFontDatabase, QGuiApplication
from PySide6.QtCore import Qt

WINDOW_RADIUS = 14
CARD_RADIUS = 10
BUTTON_RADIUS = 8
SHADOW_MARGIN = 18


@dataclass(frozen=True)
class Palette:
    name: str
    bg: str
    surface: str
    surface_alt: str
    hover: str
    text: str
    text_muted: str
    border: str
    grid_line: str
    accent: str
    accent_soft: str
    accent_text: str
    danger: str
    danger_soft: str
    success: str
    warning: str
    shadow: str


LIGHT = Palette(
    name="light",
    bg="#F5F6FA",
    surface="#FFFFFF",
    surface_alt="#EEF0F5",
    hover="#F2F4F9",
    text="#1F2430",
    text_muted="#6B7280",
    border="#E8EAF0",
    grid_line="#EDEFF5",
    accent="#4F7CFF",
    accent_soft="#EDF2FF",
    accent_text="#FFFFFF",
    danger="#E5484D",
    danger_soft="#FDECEC",
    success="#2F9E68",
    warning="#D98A1C",
    shadow="#1F2430",
)

DARK = Palette(
    name="dark",
    bg="#14161C",
    surface="#1E212B",
    surface_alt="#262A36",
    hover="#2A2F3D",
    text="#E6E8EF",
    text_muted="#9AA1B2",
    border="#2A2E3A",
    grid_line="#262A36",
    accent="#7C9CFF",
    accent_soft="#232B42",
    accent_text="#14161C",
    danger="#FF6B6B",
    danger_soft="#3A2024",
    success="#4CC38A",
    warning="#F0B37E",
    shadow="#000000",
)


# (填充色, 文字/竖条色)，亮色浅底深字
COURSE_LIGHT = (
    ("#EAF1FF", "#2F5BB7"),
    ("#E4F6F7", "#1F7A80"),
    ("#E7F6ED", "#25734A"),
    ("#F1F7E2", "#5B7320"),
    ("#FFF2E5", "#A65A1E"),
    ("#FDECEC", "#B03A3A"),
    ("#FDECF4", "#B04472"),
    ("#F1ECFB", "#6B4CA8"),
    ("#ECEEFB", "#4453A8"),
    ("#EEF1F6", "#4C5A6E"),
)

COURSE_DARK = (
    ("#1E2B45", "#9DB8FF"),
    ("#17343A", "#7FD4DA"),
    ("#17382A", "#7FD3A4"),
    ("#2C3518", "#BCD77A"),
    ("#3A2A18", "#F0B37E"),
    ("#3A2024", "#F08A8A"),
    ("#3A1F2C", "#F09AC0"),
    ("#2C2440", "#C3A8F0"),
    ("#232A47", "#A3B0F5"),
    ("#262B36", "#AEB9C9"),
)


def course_index(title: str) -> int:
    """按课程名稳定取调色板下标；不受 Python 哈希随机化影响。"""
    normalized = (title or "未命名课程").strip().lower().encode("utf-8")
    digest = hashlib.md5(normalized).digest()
    return digest[0] % len(COURSE_LIGHT)


def course_colors(title: str, dark: bool = False) -> tuple[str, str]:
    palette = COURSE_DARK if dark else COURSE_LIGHT
    return palette[course_index(title)]


def resolve_theme(mode: str = "auto") -> Palette:
    mode = (mode or "auto").lower()
    if mode == "light":
        return LIGHT
    if mode == "dark":
        return DARK
    app = QGuiApplication.instance()
    if app is not None:
        scheme = app.styleHints().colorScheme()
        if scheme == Qt.ColorScheme.Dark:
            return DARK
    return LIGHT


def pick_font_family() -> str:
    families = set(QFontDatabase.families())
    for name in ("Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"):
        if name in families:
            return name
    return "Sans Serif"


def build_qss(p: Palette) -> str:
    return f"""
QWidget {{
    color: {p.text};
}}
#Shell {{
    background: {p.bg};
    border: 1px solid {p.border};
    border-radius: {WINDOW_RADIUS}px;
}}
#TitleBar, #TopBar {{
    background: transparent;
}}
#AppTitle {{
    color: {p.text};
    font-size: 13px;
    font-weight: 600;
}}
#WeekTitle {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
    color: {p.text};
    font-size: 25px;
    font-weight: 700;
    padding: 1px 8px;
    text-align: left;
}}
#WeekTitle:hover {{
    background: {p.accent_soft};
    border-color: {p.accent};
    color: {p.accent};
}}
#WeekTitle:pressed {{
    background: {p.surface_alt};
    color: {p.accent};
}}
#WeekRange {{
    color: {p.text_muted};
    font-size: 12px;
}}
#LastUpdated {{
    color: {p.text_muted};
    font-size: 11px;
}}
QMenu {{
    background: {p.surface};
    border: 1px solid {p.border};
    border-radius: 10px;
    padding: 6px;
}}
QMenu::item {{
    color: {p.text};
    padding: 7px 30px 7px 14px;
    border-radius: 6px;
    font-size: 12px;
}}
QMenu::item:selected {{
    background: {p.accent_soft};
    color: {p.accent};
}}
QMenu::item:disabled {{
    color: {p.text_muted};
}}
QMenu::separator {{
    height: 1px;
    background: {p.border};
    margin: 6px 10px;
}}
QToolTip {{
    background: {p.surface};
    color: {p.text};
    border: 1px solid {p.border};
    padding: 7px 9px;
    border-radius: 7px;
    font-size: 11px;
}}
#CardTooltip {{
    background: {p.surface};
    border: 1px solid {p.border};
    border-radius: 10px;
}}
#TooltipTitle {{
    color: {p.text};
    font-size: 12.5px;
    font-weight: 600;
    background: transparent;
}}
#TooltipText {{
    color: {p.text_muted};
    font-size: 11px;
    background: transparent;
}}
#TooltipChange {{
    color: {p.danger};
    font-size: 11px;
    background: transparent;
}}
QSizeGrip {{
    background: transparent;
    width: 14px;
    height: 14px;
}}
#ToolButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 5px 10px;
    color: {p.text_muted};
    font-size: 12px;
}}
#ToolButton:hover {{
    background: {p.hover};
    border-color: {p.border};
    color: {p.text};
}}
#Banner {{
    border-radius: 9px;
    border: 1px solid {p.border};
    background: {p.surface_alt};
}}
#Banner[kind="auth"] {{
    background: {p.danger_soft};
    border-color: {p.danger};
}}
#Banner[kind="network"] {{
    background: {p.surface_alt};
    border-color: {p.warning};
}}
#BannerText {{
    background: transparent;
    font-size: 12px;
    color: {p.text};
}}
#Banner[kind="auth"] #BannerText {{
    color: {p.danger};
}}
#Banner[kind="network"] #BannerText {{
    color: {p.warning};
}}
#BannerIcon {{
    border-radius: 9px;
    background: {p.warning};
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 700;
}}
#Banner[kind="auth"] #BannerIcon {{
    background: {p.danger};
}}
#BannerHint {{
    color: {p.text_muted};
    font-size: 14px;
}}
QProgressBar#RefreshProgress {{
    background: transparent;
    border: none;
    min-height: 3px;
    max-height: 3px;
}}
QProgressBar#RefreshProgress::chunk {{
    background: {p.accent};
    border-radius: 1px;
}}
#Drawer {{
    background: {p.surface};
    border: 1px solid {p.border};
    border-radius: 12px;
}}
#DrawerTitle {{
    font-size: 15px;
    font-weight: 700;
}}
#DrawerEmpty {{
    color: {p.text_muted};
    font-size: 12px;
}}
#DrawerScroll {{
    background: transparent;
    border: none;
}}
QScrollBar:vertical {{
    width: 8px;
    background: transparent;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {p.border};
    border-radius: 4px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: {p.text_muted};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
#ChangeItem {{
    background: {p.hover};
    border-radius: 9px;
}}
#ChangeItem:hover {{
    background: {p.accent_soft};
}}
#ChangeText {{
    font-size: 12px;
    color: {p.text};
    background: transparent;
}}
#ChangeTime {{
    font-size: 10.5px;
    color: {p.text_muted};
    background: transparent;
}}
#TagAdded {{
    color: {p.success};
    background: {p.surface_alt};
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 10px;
}}
#TagRemoved {{
    color: {p.danger};
    background: {p.danger_soft};
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 10px;
}}
#TagModified {{
    color: {p.warning};
    background: {p.surface_alt};
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 10px;
}}
#PopupCard {{
    background: {p.surface};
    border: 1px solid {p.border};
    border-radius: 14px;
}}
#PopupDate {{
    font-size: 15px;
    font-weight: 700;
}}
#PopupWeek {{
    color: {p.text_muted};
    font-size: 11px;
}}
#PopupScroll {{
    background: transparent;
    border: none;
}}
#LessonRow {{
    background: transparent;
}}
#LessonTime {{
    color: {p.text_muted};
    font-size: 10.5px;
    background: transparent;
}}
#LessonTitle {{
    color: {p.text};
    font-size: 12.5px;
    font-weight: 600;
    background: transparent;
}}
#LessonMeta {{
    color: {p.text_muted};
    font-size: 11px;
    background: transparent;
}}
#StatusOngoing {{
    color: {p.accent_text};
    background: {p.accent};
    border-radius: 7px;
    padding: 1px 7px;
    font-size: 9.5px;
}}
#StatusDone {{
    color: {p.text_muted};
    background: {p.surface_alt};
    border-radius: 7px;
    padding: 1px 7px;
    font-size: 9.5px;
}}
#LessonRow[state="done"] #LessonTitle {{
    color: {p.text_muted};
}}
#NextLesson {{
    color: {p.text};
    font-size: 11.5px;
    background: transparent;
}}
#PopupEmpty {{
    color: {p.text_muted};
    font-size: 12px;
}}
#PopupPrimary {{
    background: {p.accent};
    color: {p.accent_text};
    border: none;
    border-radius: 8px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 600;
}}
#PopupPrimary:hover {{
    background: {p.accent};
    color: {p.accent_text};
}}
#PopupGhost {{
    background: transparent;
    color: {p.text_muted};
    border: 1px solid {p.border};
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12px;
}}
#PopupGhost:hover {{
    background: {p.accent_soft};
    color: {p.accent};
    border-color: {p.accent};
}}
#SettingsCard {{
    background: {p.surface};
    border: 1px solid {p.border};
    border-radius: 14px;
}}
#DialogTitle {{
    font-size: 16px;
    font-weight: 700;
}}
#SectionLabel {{
    color: {p.text_muted};
    font-size: 11px;
    background: transparent;
}}
QComboBox, QLineEdit, QSpinBox {{
    background: {p.surface_alt};
    border: 1px solid {p.border};
    border-radius: 7px;
    padding: 5px 9px;
    color: {p.text};
    min-height: 22px;
    font-size: 12px;
    selection-background-color: {p.accent};
    selection-color: {p.accent_text};
}}
QComboBox:hover, QLineEdit:hover, QSpinBox:hover {{
    border-color: {p.text_muted};
}}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus {{
    border-color: {p.accent};
}}
QComboBox::drop-down {{
    border: none;
    background: transparent;
    width: 24px;
}}
QSpinBox::up-button, QSpinBox::down-button {{
    width: 0;
    border: none;
}}
QComboBox QAbstractItemView {{
    background: {p.surface};
    border: 1px solid {p.border};
    border-radius: 8px;
    padding: 4px;
    outline: none;
    selection-background-color: {p.accent_soft};
    selection-color: {p.accent};
}}
QCheckBox {{
    color: {p.text};
    font-size: 12px;
    spacing: 8px;
    background: transparent;
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid {p.border};
    background: {p.surface_alt};
}}
QCheckBox::indicator:checked {{
    background: {p.accent};
    border-color: {p.accent};
}}
QCheckBox::indicator:hover {{
    border-color: {p.accent};
}}
#LinkButton {{
    background: transparent;
    border: none;
    color: {p.accent};
    font-size: 11px;
    padding: 2px 0;
    text-align: left;
}}
#LinkButton:hover {{
    color: {p.accent};
    text-decoration: underline;
}}
"""
