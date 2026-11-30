
import sys
import logging
import multiprocessing

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QMessageBox

from services.app_paths import configure_environment, data_dir


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("VoxMate")
    app.setOrganizationName("VoxMate")
    try:
        configure_environment()
        logging.basicConfig(filename=data_dir() / "logs" / "voxmate.log", level=logging.INFO)
        if getattr(sys, "frozen", False):
            # Windowed executables have no console streams; keep library output.
            sys.stdout = open(data_dir() / "logs" / "console.log", "a", encoding="utf-8", buffering=1)
            sys.stderr = sys.stdout
        if "--self-test" in sys.argv:
            from services.diagnostics import self_test
            return self_test()
        # Prevent two wizards/processes from modifying the same model directory.
        lock = QLockFile(str(data_dir() / "voxmate.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            QMessageBox.information(None, "VoxMate", "VoxMate is already running for this data folder. Check the system tray.")
            return 0

        from services.provisioning import setup_needed
        if "--setup" in sys.argv or setup_needed():
            from gui.setup_wizard import SetupWizard
            if not SetupWizard().exec():
                return 0
        configure_environment()
        # Import ML and Windows modules only after the wizard has prepared assets.
        from gui.main_window import MainWindow
        window = MainWindow()
        window.show()
        return app.exec()
    except PermissionError:
        QMessageBox.critical(
            None, "VoxMate needs a writable data folder",
            f"VoxMate cannot write to:\n{data_dir()}\n\n"
            "Move the portable folder to a writable location, or remove portable.flag "
            "to use your Windows user profile for data.",
        )
        return 1
    except Exception:
        logging.exception("VoxMate startup failed")
        QMessageBox.critical(
            None, "VoxMate could not start",
            "VoxMate could not load its local components. Run VoxMate.exe --setup to repair setup. "
            "If the error persists, install Microsoft's Visual C++ 2015–2022 x64 runtime.\n\n"
            f"Details: {data_dir() / 'logs' / 'voxmate.log'}",
        )
        return 1

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
