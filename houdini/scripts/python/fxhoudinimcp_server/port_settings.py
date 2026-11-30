"""The Houdini-side port settings dialog."""

from __future__ import annotations

# Built-in
import contextlib
import os

# Third-party
import hou

# Internal
from fxhoudinimcp_server import settings, startup


def _qt_module():
    """PySide6 on Houdini 21+, PySide2 on 20.5."""
    try:
        return __import__("PySide6.QtWidgets", fromlist=["QtWidgets"])
    except ImportError:
        return __import__("PySide2.QtWidgets", fromlist=["QtWidgets"])


QtWidgets = _qt_module()


def _standard_button(name: str):
    buttons = QtWidgets.QDialogButtonBox
    return getattr(getattr(buttons, "StandardButton", buttons), name)


def _button_role(name: str):
    buttons = QtWidgets.QDialogButtonBox
    return getattr(getattr(buttons, "ButtonRole", buttons), name)


class PortSettingsDialog(QtWidgets.QDialog):
    """A small modal dialog for the preferred base port."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("FXHoudini-MCP Port Settings")
        self.setMinimumWidth(430)

        configured = settings.configured_port("FXHOUDINIMCP_PORT")
        self.configured_port = configured
        running = startup.is_running()
        current = startup.get_port()

        self.port_spin = QtWidgets.QSpinBox(self)
        self.port_spin.setRange(settings.MIN_PORT, settings.MAX_PORT)
        self.port_spin.setValue(configured)

        status = (
            f"The server is running on port {current}." if running else "The server is not running."
        )
        effect = (
            "A running server keeps its current port; restart Houdini to move it. "
            "If the server has not been started in this session, MCP > Start Server "
            "uses the saved port immediately. MCP clients scan the new range "
            "and recent replaced ranges while older sessions are still running."
        )

        form = QtWidgets.QFormLayout()
        form.addRow("Port", self.port_spin)

        details = QtWidgets.QLabel(f"{status}\n\n{effect}", self)
        details.setWordWrap(True)

        buttons = QtWidgets.QDialogButtonBox(
            _standard_button("Save") | _standard_button("Cancel"),
            parent=self,
        )
        reset = buttons.addButton("Reset to Default", _button_role("ResetRole"))
        reset.clicked.connect(lambda: self.port_spin.setValue(settings.DEFAULT_PORT))
        buttons.accepted.connect(self.save_and_close)
        buttons.rejected.connect(self.reject)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(details)
        layout.addWidget(buttons)

    def save_and_close(self) -> None:
        """Persist the port and make later start() calls in this process use it."""
        port = settings.save_port(self.port_spin.value(), previous_port=self.configured_port)
        os.environ["FXHOUDINIMCP_PORT"] = str(port)
        with contextlib.suppress(Exception):
            hou.putenv("FXHOUDINIMCP_PORT", str(port))

        running = startup.is_running()
        current = startup.get_port()
        self.accept()

        if running and current != port:
            hou.ui.displayMessage(
                f"Port {port} saved.\n\n"
                f"This Houdini session is still serving on port {current}. "
                "Restart Houdini to serve on the new port. MCP clients scan "
                "recent replaced ranges too, so this session remains visible until then.",
                title="FXHoudini-MCP Port Settings",
            )
        elif running:
            hou.ui.setStatusMessage(f"FXHoudini-MCP is already serving on port {port}")
        else:
            hou.ui.setStatusMessage(f"FXHoudini-MCP port saved: {port}")


def show() -> None:
    """Open the settings dialog in a graphical Houdini session."""
    dialog = PortSettingsDialog(hou.ui.mainQtWindow())
    execute = getattr(dialog, "exec", None) or dialog.exec_
    execute()
