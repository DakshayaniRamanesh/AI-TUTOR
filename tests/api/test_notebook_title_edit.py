import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton, QHBoxLayout, QWidget

from app.ui.widgets.notebook_title_edit import NotebookTitleEdit


@pytest.mark.parametrize("title", ["Short", "A long notebook title " * 4, "W" * 120, "Σ & தமிழ் " * 14])
def test_title_prefix_full_text_edit_and_focus_out(title):
    app = QApplication.instance() or QApplication([])
    window = QWidget()
    layout = QHBoxLayout(window)
    edit = NotebookTitleEdit("Initial", window)
    next_control = QPushButton("Save", window)
    layout.addWidget(edit)
    layout.addWidget(next_control)
    window.show()
    window.activateWindow()
    edit.setFocus(Qt.FocusReason.OtherFocusReason)
    app.processEvents()
    assert edit.hasFocus()
    edit.setText(title)
    assert edit.text() == edit.accessibleDescription() == title
    assert edit.cursorPosition() == 0
    assert edit.sizeHint().width() == 180
    if "&" in title:
        assert "&amp;" in edit.toolTip()
    QTest.mouseClick(edit, Qt.MouseButton.LeftButton)
    QTest.keyClick(edit, Qt.Key.Key_End)
    QTest.keyClicks(edit, "!")
    assert edit.text() == title + "!"
    assert edit.cursorPosition() > 0
    next_control.setFocus(Qt.FocusReason.OtherFocusReason)
    app.processEvents()
    assert not edit.hasFocus()
    assert edit.cursorPosition() == 0
    assert next_control.geometry().left() >= edit.geometry().right()
    window.close()
