"""wxhud: the scDashBoard drawn toolkit.

The overlay's visual language as wx widgets. The package provides the theme,
the painter and offscreen rendering, the widget tree and the surface, the
stacks and the scroll view, the widgets and the containers, the text field,
the path field, the slider, the table, the window chrome and the window
adapter, and the tray icon.
"""

from .containers import Group, Section, Tabs
from .dialog import ConfirmDialog, confirm
from .frame import HudFrame
from .pathfield import PathField
from .slider import Slider
from .table import Table, TableColumn
from .textfield import TextField
from .tray import MenuItem, TrayIcon
from .widgets import Bar, Button, IconButton, Label, Note, Segmented, StatusDot, Toggle
from .window import SurfaceWindow

__all__ = ["Bar", "Button", "IconButton", "Label", "Note", "Segmented", "StatusDot", "Toggle",
           "Group", "Section", "Tabs", "PathField", "Slider", "Table", "TableColumn", "TextField",
           "SurfaceWindow", "HudFrame", "ConfirmDialog", "confirm", "TrayIcon", "MenuItem"]
