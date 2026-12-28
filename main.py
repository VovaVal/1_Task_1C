import sys
from PyQt5.QtWidgets import QApplication

from src.initializer import Initializer


if sys.platform == "win32":
    import winreg


def ensure_autostart(app_name: str = "PlannerCodeOfFuture"):
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return
    exe_cmd = f'"{sys.executable}" --minimized'
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, exe_cmd)
    except OSError:
        pass


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    ensure_autostart()

    minimized = "--minimized" in sys.argv
    initializer = Initializer()
    if not minimized:
        initializer.window.show()

    sys.exit(app.exec())