"""Pages of the main window. Each owns a side panel and drives the mouse view."""

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget


class Page:
    title = ""
    icon = ""
    mouse_mode = "plain"
    center = None  # a widget to show instead of the mouse view
    needs_mouse = True  # False: usable with no mouse connected (Settings, About)
    spacing = 24  # between the panel's blocks
    full = False  # True: the page's center takes the whole width (no settings column)

    def __init__(self, state, view, keylabels):
        self.state = state
        self.view = view
        self.keylabels = keylabels
        self.panel = QScrollArea()
        self.panel.setWidgetResizable(True)
        self.panel.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        self.layout = QVBoxLayout(inner)
        self.layout.setContentsMargins(32, 16, 32, 24)
        self.layout.setSpacing(self.spacing)
        self.panel.setWidget(inner)

    def tr(self, text, disambiguation=None, n=-1):
        return QCoreApplication.translate(type(self).__name__, text, disambiguation, n)

    @classmethod
    def rail_title(cls):
        """The page's name for the rail, without building the page (pages are built when opened)."""
        return cls.__new__(cls).title  # title only uses tr()

    def activate(self):
        self.view.set_mode(self.mouse_mode)
        self.reset()

    def reset(self):
        """A different profile is shown (load, switch): rebuild page state from it."""
        self.refresh()

    def refresh(self):
        """The shown profile was edited: update widgets from it."""

    def on_view_click(self, key):
        pass
