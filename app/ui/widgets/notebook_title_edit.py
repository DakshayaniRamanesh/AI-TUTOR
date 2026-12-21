"""Keep the full notebook title editable without showing its clipped tail at rest."""
from html import escape

from PyQt6.QtWidgets import QLineEdit


class NotebookTitleEdit(QLineEdit):
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(72)
        self.setMaximumWidth(180)
        self.textChanged.connect(self._update_full_title)
        self.setText(title)

    def sizeHint(self):
        size = super().sizeHint()
        size.setWidth(180)
        return size

    def setText(self, title):
        super().setText(title)
        self.setCursorPosition(0)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.setCursorPosition(0)

    def _update_full_title(self, title):
        # Qt treats markup-looking tooltips as rich text; display the literal title.
        self.setToolTip(f"<qt>{escape(title)}</qt>" if title else "")
        self.setAccessibleDescription(title)
