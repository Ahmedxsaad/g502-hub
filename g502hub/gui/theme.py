"""The dark theme, in G HUB's spirit: palette, fonts, stylesheet and painted icons."""

from functools import lru_cache
from math import cos, pi, sin
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap

ASSETS = Path(__file__).with_name("assets").as_posix()

# Graphite, with G HUB's cyan for what's selected or live. The lights' own colors show on the mouse.
BG = "#0a0b10"          # the window
SIDE = "#0c0e14"        # the rail
PANEL = BG              # the settings column sits on the window itself
SURFACE = "#11131a"     # fields, cards, buttons
RAISED = "#181b24"      # a raised or selected surface
HOVER = "#1f2330"
LINE = "#1c202a"        # hairlines inside cards
BORDER = "#2a2f3d"      # borders of controls
TEXT = "#eef1f6"
MUTED = "#98a0b0"
FAINT = "#7a8294"
ACCENT = "#14b4ff"
ACCENT_DIM = "#0b5f87"
ACCENT_SOFT = "#0e2230"  # the accent at about 12 % over the window
INK = "#04121c"          # text on the accent
DANGER = "#ff5a5f"
OK = "#3ddc84"
AMBER = "#ffb020"

FONT_FAMILY = "Inter"

STYLESHEET = f"""
* {{
    font-family: "{FONT_FAMILY}", "Noto Sans", "Noto Sans Arabic", "Noto Sans CJK SC", "Noto Sans CJK JP",
                 "Noto Sans CJK KR", "Source Han Sans SC", "Microsoft YaHei", sans-serif;
    font-size: 13px;
    color: {TEXT};
}}
QMainWindow {{ background: {BG}; }}
#TopBar {{ background: transparent; }}
#Rail {{ background: {SIDE}; border-right: 1px solid #151821; }}
#SidePanel {{ background: transparent; }}
#Card {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 14px; }}
#Card[active="true"] {{ border: 1px solid {ACCENT}; background: {RAISED}; }}

QLabel#Title {{ font-size: 24px; font-weight: 600; }}
QLabel#Lead {{ color: {MUTED}; font-size: 14px; }}
QLabel#Heading {{ color: {MUTED}; font-size: 11px; font-weight: 700; letter-spacing: 1.5px; }}
QLabel#Muted {{ color: {MUTED}; }}
QLabel#SliderValue {{ font-weight: 600; }}
QLabel#Faint {{ color: {FAINT}; font-size: 12px; }}
QLabel#Status {{ color: {MUTED}; font-size: 13px; font-weight: 500; }}
QLabel#Status[kind="error"] {{ color: {DANGER}; }}
QLabel#Status[kind="ok"] {{ color: {OK}; }}
QLabel#Status[kind="info"] {{ color: {ACCENT}; }}

QPushButton {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px;
    padding: 8px 16px; font-weight: 600;
}}
QPushButton:hover {{ background: {HOVER}; }}
QPushButton:pressed {{ background: {RAISED}; }}
QPushButton:disabled {{ color: {FAINT}; }}
QPushButton#Primary {{ background: {ACCENT}; border: none; color: {INK}; }}
QPushButton#Primary:hover {{ background: #45c4ff; }}
QPushButton#Danger {{ color: {DANGER}; }}
QPushButton#Flat {{ background: transparent; border: none; color: {MUTED}; padding: 4px 6px; }}
QPushButton#Flat:hover {{ color: {TEXT}; }}
QPushButton::menu-indicator {{ image: none; width: 0; }}

QPushButton#Segment {{
    background: transparent; border: none; border-bottom: 2px solid transparent;
    border-radius: 0; color: {MUTED}; font-size: 12px; font-weight: 700;
    letter-spacing: 1.5px; padding: 9px 4px; margin-right: 18px;
}}
QPushButton#Segment:hover {{ color: {TEXT}; }}
QPushButton#Segment:checked {{ color: {TEXT}; border-bottom: 2px solid {ACCENT}; }}

QPushButton#Link {{ background: transparent; border: none; color: {ACCENT}; padding: 4px 4px; font-weight: 600; }}
QPushButton#Link:hover {{ color: #6fd2ff; }}
QPushButton#Link:disabled {{ color: {FAINT}; }}

#SegmentBar {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 12px; }}
QPushButton#SegmentCell {{
    background: transparent; border: 1px solid transparent; border-radius: 9px; padding: 0 2px;
    color: {MUTED}; font-weight: 500;
}}
QPushButton#SegmentCell:hover {{ color: {TEXT}; }}
QPushButton#SegmentCell:checked {{
    background: {ACCENT_SOFT}; border: 1px solid {ACCENT}; color: {TEXT}; font-weight: 600;
}}

#Hint {{ background: #1a1609; border-radius: 10px; }}
#SlotCard {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 18px; }}
#SlotCard[active="true"] {{ background: {RAISED}; border: 1px solid {ACCENT}; }}
QLabel#ActivePill {{
    background: rgba(20, 180, 255, 40); color: {ACCENT}; border-radius: 9px; padding: 2px 9px;
    font-size: 10px; font-weight: 700; letter-spacing: 1.3px;
}}
QLineEdit#ProfileName {{
    background: transparent; border: 1px solid transparent; padding: 2px 4px; margin-left: -5px;
    font-size: 20px; font-weight: 600;
}}
QLineEdit#ProfileName:hover {{ border: 1px solid {BORDER}; }}
QLineEdit#ProfileName:focus {{ border: 1px solid {ACCENT}; background: {SURFACE}; }}
#MacroCard {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 14px; }}
#MacroCard:hover {{ border: 1px solid {BORDER}; }}
#MacroCard[selected="true"] {{ background: {ACCENT_SOFT}; border: 1px solid #1f6c94; }}
QLabel#MouseTag, QLabel#AppTag {{ border-radius: 9px; padding: 2px 8px; font-size: 9px; font-weight: 700; letter-spacing: 1.1px; }}
QLabel#MouseTag {{ background: rgba(20, 180, 255, 40); color: {ACCENT}; }}
QLabel#AppTag {{ background: rgba(155, 92, 255, 40); color: #c4a3ff; }}
QPlainTextEdit#CodeEditor, QPlainTextEdit#LogView {{
    background: {BG}; color: {TEXT}; border: 1px solid {LINE}; border-radius: 12px;
    font-family: "JetBrains Mono", "Fira Code", "Noto Sans Mono", "DejaVu Sans Mono", monospace; font-size: 13px;
    selection-background-color: #1f4f6e;
}}
QPlainTextEdit#CodeEditor:focus {{ border: 1px solid {ACCENT}; }}
QPlainTextEdit#LogView {{ color: {MUTED}; font-size: 12px; padding: 6px 8px; }}
QDialog {{ background: {BG}; }}
#EditorCard {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 18px; }}
QLineEdit#MacroName {{ background: {BG}; font-size: 16px; font-weight: 600; min-height: 30px; }}
QListWidget#Steps {{ background: transparent; }}
QListWidget#Steps::item {{ background: {BG}; border-radius: 10px; padding: 0; margin: 0; }}
QListWidget#Steps::item:selected {{ background: {ACCENT_SOFT}; border: 1px solid #1f6c94; }}
QLabel#StepIndex {{ color: {FAINT}; font-size: 12px; font-weight: 700; }}
QPushButton#Record {{ background: {BG}; padding: 0 16px; }}
#RuleCard {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 14px; }}
#RuleCard:hover {{ border: 1px solid {BORDER}; }}
#NowCard {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 16px; }}
#Hero {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 22px; }}
QLabel#HeroTitle {{ font-size: 40px; font-weight: 800; letter-spacing: 2.5px; }}
QLabel#Chip, QLabel#OkChip, QLabel#NewChip {{
    border-radius: 11px; padding: 3px 11px; font-size: 11px; font-weight: 700; letter-spacing: 1.2px;
}}
QLabel#Chip {{ border: 1px solid {BORDER}; }}
QLabel#OkChip {{ background: rgba(61, 220, 132, 36); color: {OK}; }}
QLabel#NewChip {{ background: rgba(20, 180, 255, 40); color: {ACCENT}; }}
#AboutCard {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 18px; }}
QLabel#FactValue {{ font-weight: 600; }}
QLabel#SettingTitle {{ font-size: 14px; font-weight: 500; }}
QLabel#AuthorName {{ font-size: 20px; font-weight: 600; }}
QPushButton#PlainLink {{ background: transparent; border: none; color: {TEXT}; text-align: left; padding: 4px 0; font-weight: 500; }}
QPushButton#PlainLink:hover {{ color: {ACCENT}; }}
QPushButton#CreditChip {{ background: {RAISED}; border: 1px solid {BORDER}; border-radius: 10px; padding: 4px 10px; font-size: 12px; font-weight: 500; }}
QPushButton#CreditChip:hover {{ border-color: {ACCENT}; }}
#ApplyBar {{ background: #151821; border: 1px solid {BORDER}; border-radius: 14px; }}
#Toast {{ background: #151821; border: 1px solid {BORDER}; border-radius: 22px; }}
QPushButton#UndoButton {{
    background: rgba(20, 180, 255, 36); border: none; border-radius: 15px; color: {ACCENT};
    padding: 5px 14px; font-weight: 700;
}}
QPushButton#UndoButton:hover {{ background: rgba(20, 180, 255, 60); }}
QLabel#EmptyTitle {{ font-size: 30px; font-weight: 600; }}
QLabel#ModelChip {{ border: 1px solid {BORDER}; border-radius: 10px; padding: 3px 10px; color: {MUTED}; font-size: 12px; font-weight: 500; }}
#HelpCard {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 16px; }}
QLabel#WarnTile {{ background: rgba(255, 176, 32, 36); border-radius: 12px; }}
#Strip {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 16px; }}
QLabel#StripTitle {{ font-size: 14px; font-weight: 600; }}
QLabel#OkTile {{ background: rgba(61, 220, 132, 36); border-radius: 11px; }}
QLabel#DeviceLine {{ color: {FAINT}; font-size: 10px; font-weight: 700; letter-spacing: 1.2px; }}
#InfoNote {{ background: {ACCENT_SOFT}; border-radius: 10px; }}
#InfoNote QLabel#HintIcon {{ border-color: {ACCENT}; color: {ACCENT}; }}
QLabel#HintIcon {{ border: 1.5px solid {AMBER}; border-radius: 8px; color: {AMBER}; font-size: 10px; font-weight: 800; }}
QLabel#HintText {{ color: {MUTED}; font-size: 12px; }}

#LevelRow {{ background: transparent; border: 1px solid transparent; border-radius: 10px; }}
#LevelRow[active="true"] {{ background: {ACCENT_SOFT}; border: 1px solid #0f4e6e; }}
QSpinBox#LevelDpi {{
    background: transparent; border: 1px solid transparent; padding: 2px 4px; font-size: 15px; font-weight: 500;
}}
QSpinBox#LevelDpi:hover {{ border: 1px solid {BORDER}; }}
QSpinBox#LevelDpi:focus {{ border: 1px solid {ACCENT}; background: {SURFACE}; }}
QToolButton#More {{ background: transparent; border: none; border-radius: 8px; color: {MUTED}; font-size: 16px; font-weight: 700; }}
QToolButton#More:hover {{ background: {HOVER}; color: {TEXT}; }}
QToolButton#More::menu-indicator {{ image: none; width: 0; }}

#Tabs {{ border-bottom: 1px solid {LINE}; }}
QLabel#KeyCap {{
    background: {RAISED}; border: 1px solid {BORDER}; border-radius: 6px; padding: 1px 7px;
    font-size: 11px; font-weight: 600; min-height: 18px;
}}
QLabel#Keycap {{
    background: {ACCENT}; color: {INK}; border-radius: 13px; font-size: 15px; font-weight: 800;
}}
QLabel#CardTitle {{ font-size: 16px; font-weight: 600; }}
QPushButton#Quiet {{ background: transparent; border: none; color: {MUTED}; padding: 6px 8px; font-weight: 600; }}
QPushButton#Quiet:hover {{ color: {TEXT}; }}
QPushButton#Quiet:disabled {{ color: #4a5161; }}
QPushButton#KeyCapture {{
    background: #0c1a24; border: 1px dashed #1f6c94; border-radius: 12px; text-align: left; padding: 0 14px;
    font-weight: 500; color: {TEXT};
}}
QPushButton#KeyCapture:hover {{ border-color: {ACCENT}; }}
QPushButton#KeyCapture:checked {{ border: 1px solid {ACCENT}; background: {ACCENT_SOFT}; color: {ACCENT}; }}
QPushButton#KeyChip {{
    background: {RAISED}; border: 1px solid {BORDER}; border-radius: 7px; padding: 3px 6px; font-size: 12px;
    font-weight: 600;
}}
QPushButton#KeyChip:checked {{ background: {ACCENT_SOFT}; border: 1px solid {ACCENT}; }}
QLineEdit#Search {{ padding-left: 6px; min-height: 26px; }}

QPushButton#Choice {{
    background: {SURFACE}; text-align: left; padding: 10px 12px; border-radius: 10px; font-weight: 500;
}}
QPushButton#Choice:checked {{ border: 1px solid {ACCENT}; background: {ACCENT_SOFT}; font-weight: 600; }}

QLineEdit, QSpinBox, QComboBox {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px; padding: 7px 10px;
    selection-background-color: {ACCENT_DIM};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border: 1px solid {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url({ASSETS}/chevron-down.svg); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{
    background: {RAISED}; border: 1px solid {BORDER}; selection-background-color: {HOVER};
    outline: none;
}}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}

QSlider::groove:horizontal {{ height: 4px; background: {BORDER}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: #ffffff; width: 18px; height: 18px; margin: -7px 0; border-radius: 9px;
}}

QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ padding: 8px 10px; border-radius: 8px; margin: 1px 0; }}
QListWidget::item:hover {{ background: {HOVER}; }}
QListWidget::item:selected {{ background: {ACCENT_SOFT}; color: {TEXT}; }}

QScrollArea {{ background: transparent; border: none; }}
QScrollArea > #qt_scrollarea_viewport, QScrollArea > #qt_scrollarea_viewport > QWidget {{
    background: transparent;
}}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 0; border: none; }}
QScrollBar::handle:horizontal {{ background: {BORDER}; border-radius: 3px; min-width: 30px; margin: 1px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 6px; }}
QScrollBar::handle:vertical {{ background: {HOVER}; border-radius: 3px; min-height: 24px; }}
QScrollBar::handle:vertical:hover {{ background: {BORDER}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}

QCheckBox::indicator {{
    width: 18px; height: 18px; border: 1px solid {BORDER}; border-radius: 5px; background: {SURFACE};
}}
QCheckBox {{ spacing: 10px; }}
QCheckBox::indicator:checked {{
    background: {ACCENT}; border-color: {ACCENT}; image: url({ASSETS}/check.svg);
}}
QCheckBox::indicator:hover {{ border-color: {ACCENT}; }}

QMenu {{ background: #151821; border: 1px solid {BORDER}; border-radius: 12px; padding: 6px; }}
QMenu::item {{ padding: 8px 16px; border-radius: 8px; }}
QMenu::item:selected {{ background: {ACCENT_SOFT}; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 4px 8px; }}

#TourCard {{ background: {RAISED}; border: 1px solid #343944; border-radius: 14px; }}
QLabel#TourTitle {{ font-size: 18px; font-weight: 600; }}
QLabel#TourBody {{ color: #c3c6cc; font-size: 13px; line-height: 140%; }}

QToolTip {{ background: {RAISED}; color: {TEXT}; border: 1px solid {BORDER}; padding: 5px 8px; }}
QMessageBox {{ background: {SURFACE}; }}
"""


def palette():
    """Dark palette so unstyled surfaces (viewports, dialogs, menus) match the stylesheet."""
    pal = QPalette()
    R = QPalette.ColorRole
    for role, color in ((R.Window, BG), (R.WindowText, TEXT), (R.Base, SURFACE), (R.AlternateBase, PANEL),
                        (R.Text, TEXT), (R.Button, SURFACE), (R.ButtonText, TEXT), (R.BrightText, DANGER),
                        (R.Highlight, ACCENT_DIM), (R.HighlightedText, TEXT), (R.ToolTipBase, RAISED),
                        (R.ToolTipText, TEXT), (R.PlaceholderText, FAINT), (R.Link, ACCENT)):
        pal.setColor(role, QColor(color))
    for role in (R.WindowText, R.Text, R.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(FAINT))
    return pal


def font(size=13, weight=QFont.Weight.Normal):
    f = QFont(FONT_FAMILY)
    f.setPixelSize(size)
    f.setWeight(weight)
    return f


def _icon_path(name):
    """24x24 outline paths for the navigation rail."""
    p = QPainterPath()
    if name == "lighting":
        p.addEllipse(QPointF(12, 12), 4.5, 4.5)
        for i in range(8):
            a = i * pi / 4
            p.moveTo(12 + 7.5 * cos(a), 12 + 7.5 * sin(a))
            p.lineTo(12 + 10 * cos(a), 12 + 10 * sin(a))
    elif name == "assignments":
        p.addRoundedRect(QRectF(6, 2.5, 12, 19), 6, 6)
        p.moveTo(12, 2.5)
        p.lineTo(12, 10)
        p.moveTo(6, 10)
        p.lineTo(18, 10)
    elif name == "sensitivity":
        p.addEllipse(QPointF(12, 12), 8, 8)
        p.addEllipse(QPointF(12, 12), 2, 2)
        for a, b in (((12, 1), (12, 6)), ((12, 18), (12, 23)), ((1, 12), (6, 12)), ((18, 12), (23, 12))):
            p.moveTo(*a)
            p.lineTo(*b)
    elif name == "profiles":
        for y in (5, 12, 19):
            p.addRoundedRect(QRectF(3, y - 2.5, 18, 5), 1.5, 1.5)
    elif name == "games":  # gamepad
        p.addRoundedRect(QRectF(2, 7, 20, 11), 5.5, 5.5)
        p.moveTo(5.5, 12.5)
        p.lineTo(9.5, 12.5)
        p.moveTo(7.5, 10.5)
        p.lineTo(7.5, 14.5)
        p.addEllipse(QPointF(15.5, 11.2), 1, 1)
        p.addEllipse(QPointF(17.8, 13.8), 1, 1)
    elif name == "settings":  # gear
        p.addEllipse(QPointF(12, 12), 3, 3)
        for i in range(8):
            a = i * pi / 4
            p.moveTo(12 + 6 * cos(a), 12 + 6 * sin(a))
            p.lineTo(12 + 9.5 * cos(a), 12 + 9.5 * sin(a))
        p.addEllipse(QPointF(12, 12), 6.5, 6.5)
    elif name == "macros":  # a list with a play triangle
        for y in (6, 11, 16):
            p.moveTo(3, y)
            p.lineTo(12, y)
        p.moveTo(15, 9)
        p.lineTo(22, 13.5)
        p.lineTo(15, 18)
        p.closeSubpath()
    elif name == "cable":  # a plug on its lead
        p.addRoundedRect(QRectF(7.5, 8, 9, 7.5), 2, 2)
        for x in (10.2, 13.8):
            p.moveTo(x, 8)
            p.lineTo(x, 4.5)
        p.moveTo(12, 15.5)
        p.lineTo(12, 21)
    elif name == "receiver":  # a dongle
        p.addRoundedRect(QRectF(8, 3.5, 8, 12), 2, 2)
        p.addRect(QRectF(9.5, 15.5, 5, 5))
        p.moveTo(11, 17.5)
        p.lineTo(13, 17.5)
    elif name == "powerplay":  # a bolt, as on the mousepad
        p.moveTo(13.2, 2.5)
        p.lineTo(5.5, 13.5)
        p.lineTo(11.5, 13.5)
        p.lineTo(10.6, 21.5)
        p.lineTo(18.5, 10.2)
        p.lineTo(12.5, 10.2)
        p.closeSubpath()
    elif name == "unplugged":
        p.addRoundedRect(QRectF(7.5, 8, 9, 7.5), 2, 2)
        p.moveTo(12, 15.5)
        p.lineTo(12, 21)
        p.moveTo(4, 20)
        p.lineTo(20, 4)
    elif name == "shield":  # a backup: a shield with a tick
        p.moveTo(12, 3)
        p.lineTo(19.5, 5.8)
        p.lineTo(19.5, 11.5)
        p.cubicTo(19.5, 16, 16.4, 19.3, 12, 21)
        p.cubicTo(7.6, 19.3, 4.5, 16, 4.5, 11.5)
        p.lineTo(4.5, 5.8)
        p.closeSubpath()
        p.moveTo(8.8, 12)
        p.lineTo(11.1, 14.3)
        p.lineTo(15.4, 9.8)
    elif name == "history":  # restore: a clock with a back arrow
        p.arcMoveTo(QRectF(3.5, 3.5, 17, 17), 160)
        p.arcTo(QRectF(3.5, 3.5, 17, 17), 160, -320)
        p.moveTo(3.2, 6.5)
        p.lineTo(4.3, 10.6)
        p.lineTo(8.2, 9.3)
        p.moveTo(12, 7.5)
        p.lineTo(12, 12)
        p.lineTo(15, 14)
    elif name == "folder":
        p.moveTo(3, 6.5)
        p.lineTo(9.5, 6.5)
        p.lineTo(11.5, 8.5)
        p.lineTo(21, 8.5)
        p.lineTo(21, 19)
        p.lineTo(3, 19)
        p.closeSubpath()
    elif name == "copy":
        p.addRoundedRect(QRectF(8.5, 8.5, 12, 12), 2.5, 2.5)
        p.moveTo(5.5, 15.5)
        p.lineTo(4.8, 15.5)
        p.arcTo(QRectF(3.5, 3.5, 3, 3), 180, -90)
        p.moveTo(3.5, 15)
        p.lineTo(3.5, 5.5)
        p.moveTo(5.5, 3.5)
        p.lineTo(15, 3.5)
        p.moveTo(15.5, 5.5)
        p.lineTo(15.5, 8)
    elif name == "play":
        p.moveTo(7.5, 4.5)
        p.lineTo(19, 12)
        p.lineTo(7.5, 19.5)
        p.closeSubpath()
    elif name == "bug":
        p.addRoundedRect(QRectF(7.5, 8, 9, 12), 4.5, 4.5)
        p.moveTo(9.5, 8.5)
        p.cubicTo(9.5, 5, 14.5, 5, 14.5, 8.5)
        for y in (11, 14.5, 18):
            p.moveTo(7.5, y)
            p.lineTo(4, y - 0.8 if y < 14 else y + 0.8 if y > 15 else y)
            p.moveTo(16.5, y)
            p.lineTo(20, y - 0.8 if y < 14 else y + 0.8 if y > 15 else y)
        p.moveTo(12, 11)
        p.lineTo(12, 20)
    elif name == "globe":
        p.addEllipse(QPointF(12, 12), 8.5, 8.5)
        p.addEllipse(QPointF(12, 12), 3.8, 8.5)
        p.moveTo(3.5, 12)
        p.lineTo(20.5, 12)
    elif name == "check":
        p.moveTo(5, 12.5)
        p.lineTo(10, 17.5)
        p.lineTo(19.5, 7)
    elif name == "alert":
        p.addEllipse(QPointF(12, 12), 8.5, 8.5)
        p.moveTo(12, 7.5)
        p.lineTo(12, 12.8)
        p.moveTo(12, 16.2)
        p.lineTo(12, 16.4)
    elif name == "star":
        for i in range(10):
            a = -pi / 2 + i * pi / 5
            r = 8.5 if i % 2 == 0 else 3.8
            (p.moveTo if i == 0 else p.lineTo)(12 + r * cos(a), 12.6 + r * sin(a))
        p.closeSubpath()
    elif name == "trash":
        p.moveTo(4.5, 6.5)
        p.lineTo(19.5, 6.5)
        p.moveTo(9.5, 6.5)
        p.lineTo(9.5, 4)
        p.lineTo(14.5, 4)
        p.lineTo(14.5, 6.5)
        p.moveTo(6.5, 6.5)
        p.lineTo(7.5, 20)
        p.lineTo(16.5, 20)
        p.lineTo(17.5, 6.5)
    elif name == "search":
        p.addEllipse(QPointF(10.8, 10.8), 6.8, 6.8)
        p.moveTo(15.6, 15.6)
        p.lineTo(20.2, 20.2)
    elif name == "undo":
        p.moveTo(9, 14)
        p.lineTo(4, 9)
        p.lineTo(9, 4)
        p.moveTo(4, 9)
        p.lineTo(14.5, 9)
        p.cubicTo(18, 9, 20.5, 11.5, 20.5, 14.5)
        p.cubicTo(20.5, 17.5, 18, 20, 14.5, 20)
        p.lineTo(11, 20)
    elif name == "off":  # a circle with a slash
        p.addEllipse(QPointF(12, 12), 8.5, 8.5)
        p.moveTo(6, 18)
        p.lineTo(18, 6)
    elif name == "keyboard":
        p.addRoundedRect(QRectF(2.5, 6, 19, 12), 2.5, 2.5)
        for x in (6, 9.5, 13, 16.5):
            p.moveTo(x, 10)
            p.lineTo(x + 0.01, 10)
        p.moveTo(7.5, 14.5)
        p.lineTo(16.5, 14.5)
    elif name == "dot":  # fixed: a ring with a dot
        p.addEllipse(QPointF(12, 12), 8.5, 8.5)
        p.addEllipse(QPointF(12, 12), 2.2, 2.2)
    elif name == "pulse":  # breathing
        p.moveTo(2.5, 12)
        p.lineTo(7, 12)
        p.lineTo(9.5, 5)
        p.lineTo(14.5, 19)
        p.lineTo(17, 12)
        p.lineTo(21.5, 12)
    elif name == "rainbow":  # color cycle
        for r in (9, 6, 3):
            p.arcMoveTo(QRectF(12 - r, 17 - r, 2 * r, 2 * r), 180)
            p.arcTo(QRectF(12 - r, 17 - r, 2 * r, 2 * r), 180, -180)
    elif name == "monitor":
        p.addRoundedRect(QRectF(3, 4.5, 18, 12), 2, 2)
        p.moveTo(9, 20)
        p.lineTo(15, 20)
        p.moveTo(12, 16.5)
        p.lineTo(12, 20)
    elif name == "audio":  # a waveform
        for x, h in ((4, 3), (8, 8), (12, 13), (16, 7), (20, 3)):
            p.moveTo(x, 12 - h / 2)
            p.lineTo(x, 12 + h / 2)
    elif name == "waves":
        for y in (8, 12.5, 17):
            p.moveTo(3, y)
            p.cubicTo(6, y - 2.5, 9, y + 2.5, 12, y)
            p.cubicTo(15, y - 2.5, 18, y + 2.5, 21, y)
    elif name == "gauge":
        p.arcMoveTo(QRectF(3.5, 4.5, 17, 17), 200)
        p.arcTo(QRectF(3.5, 4.5, 17, 17), 200, -220)
        p.moveTo(12, 13)
        p.lineTo(15.5, 9)
    elif name == "code":  # </>
        p.moveTo(8, 7)
        p.lineTo(3, 12)
        p.lineTo(8, 17)
        p.moveTo(16, 7)
        p.lineTo(21, 12)
        p.lineTo(16, 17)
        p.moveTo(13.5, 5)
        p.lineTo(10.5, 19)
    elif name == "chevron":
        p.moveTo(7, 9.5)
        p.lineTo(12, 14.5)
        p.lineTo(17, 9.5)
    elif name == "about":  # i in a circle
        p.addEllipse(QPointF(12, 12), 9, 9)
        p.moveTo(12, 10.5)
        p.lineTo(12, 16.5)
        p.addEllipse(QPointF(12, 7.6), 0.6, 0.6)
    return p


# The design's icons: Lucide (assets/lucide, ISC licence), by the names the app uses for them
LUCIDE = {
    "sensitivity": "crosshair", "assignments": "mouse-pointer-click", "lighting": "sun", "profiles": "layers",
    "macros": "list-video", "scripts": "code-xml", "games": "gamepad-2", "settings": "settings", "about": "info",
    "cable": "usb", "receiver": "radio-receiver", "powerplay": "zap", "unplugged": "unplug", "chevron": "chevron-down",
    "shield": "shield-check", "history": "history", "folder": "folder-open", "copy": "copy", "play": "play",
    "bug": "bug", "globe": "globe", "star": "star", "trash": "trash-2", "search": "search", "undo": "undo-2",
    "off": "circle-off", "keyboard": "keyboard", "dot": "circle-dot", "pulse": "activity", "rainbow": "rainbow",
    "monitor": "monitor", "audio": "audio-waveform", "waves": "waves", "gauge": "gauge", "code": "github",
    "check": "check", "alert": "circle-alert", "help": "circle-help", "more": "ellipsis",
}
LUCIDE_DIR = Path(__file__).parent / "assets" / "lucide"
_svg = {}


def _lucide(name):
    """The SVG text of a design icon (an app name from LUCIDE, or a Lucide name), or None."""
    file = LUCIDE.get(name, name)
    if file not in _svg:
        try:
            _svg[file] = (LUCIDE_DIR / f"{file}.svg").read_text()
        except OSError:
            _svg[file] = None
    return _svg[file]


def icon(name, color=MUTED, active=TEXT, size=24):
    """A design icon in two colors (normal, hovered/checked). Drawn once per look: pages ask for the
    same ones over and over, and Qt shares the pixmaps of a QIcon."""
    return _icon(name, QColor(color).name(QColor.NameFormat.HexArgb), QColor(active).name(QColor.NameFormat.HexArgb),
                 int(size))


@lru_cache(maxsize=256)
def _icon(name, color, active, size):
    from PySide6.QtCore import QByteArray
    try:
        from PySide6.QtSvg import QSvgRenderer
        svg = _lucide(name)
    except ImportError:  # Qt's SVG module is its own package on most distributions: draw them instead
        svg = None
    result = QIcon()
    for mode, c in ((QIcon.Mode.Normal, color), (QIcon.Mode.Active, active), (QIcon.Mode.Selected, active)):
        for state, cc in ((QIcon.State.Off, c), (QIcon.State.On, active)):
            pix = QPixmap(size * 2, size * 2)
            pix.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pix)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if svg is not None:
                QSvgRenderer(QByteArray(svg.replace("currentColor", QColor(cc).name()).encode())).render(
                    painter, QRectF(0, 0, size * 2, size * 2))
            else:  # drawn here: no Lucide icon by that name, or no QtSvg
                painter.scale(2 * size / 24, 2 * size / 24)
                painter.setPen(QPen(QColor(cc), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawPath(_icon_path(name))
            painter.end()
            pix.setDevicePixelRatio(2)
            result.addPixmap(pix, mode, state)
    return result
