"""First-run popup; network and verification work never blocks the UI."""
import threading

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWizard, QWizardPage,
)

from services.app_paths import data_dir
from services.provisioning import load_manifest, provision


class InstallThread(QThread):
    progress = Signal(str, int)

    def __init__(self, parent):
        super().__init__(parent)
        self.cancel = threading.Event()
        self.error = None

    def run(self):
        try:
            provision(self.cancel, self.progress.emit)
        except Exception as error:
            self.error = str(error)


class InstallPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("Install local AI components")
        self.setSubTitle("Keep this window open. Setup can take several minutes.")
        self.done = False
        self.status = QLabel("Ready to install")
        self.status.setWordWrap(True)
        self.progress = QProgressBar()
        self.retry = QPushButton("Retry installation")
        self.retry.hide()
        layout = QVBoxLayout(self)
        layout.addWidget(self.status)
        layout.addWidget(self.progress)
        layout.addWidget(self.retry)
        layout.addStretch()
        self.retry.clicked.connect(self.start_install)

    def initializePage(self):
        self.start_install()

    def start_install(self):
        wizard = self.wizard()
        self.retry.hide()
        self.progress.setValue(0)
        wizard.button(QWizard.WizardButton.BackButton).setEnabled(False)
        wizard.thread = InstallThread(wizard)
        wizard.thread.progress.connect(self.update_progress)
        wizard.thread.finished.connect(self.install_finished)
        wizard.thread.start()

    def update_progress(self, message, percent):
        self.status.setText(message)
        self.progress.setValue(percent)

    def install_finished(self):
        wizard = self.wizard()
        if wizard.closing:
            wizard.reject()
            return
        if wizard.thread.error:
            self.status.setText(
                "Setup could not finish. Check your internet connection and disk space, "
                "then retry. Verified downloads are kept.\n\n" + wizard.thread.error
            )
            self.retry.show()
            wizard.button(QWizard.WizardButton.BackButton).setEnabled(True)
        else:
            self.done = True
            self.completeChanged.emit()
            wizard.next()

    def isComplete(self):
        return self.done


class SetupWizard(QWizard):
    def __init__(self):
        super().__init__()
        self.thread = None
        self.closing = False
        self.setWindowTitle("VoxMate Setup")
        self.setWizardStyle(QWizard.WizardStyle.ModernStyle)
        self.setMinimumSize(640, 460)
        intro = QWizardPage()
        intro.setTitle("Welcome to VoxMate")
        intro.setSubTitle("Prepare this Windows PC for your local desktop assistant.")
        manifest = load_manifest()
        size = (manifest["runtime"]["size"] + sum(
            f["size"] for m in manifest["models"].values() for f in m["files"]
        )) / 1024 ** 3
        text = QLabel(
            f"Python and application libraries are included in the portable build. "
            f"This wizard downloads about {size:.2f} GiB from GitHub and Hugging Face:\n\n"
            "• llama.cpp CPU runtime (MIT)\n"
            "• Qwen3 1.7B Q8_0 language model (Apache 2.0)\n"
            "• Whisper base speech model (MIT)\n"
            "• MiniLM semantic routing model (Apache 2.0)\n\n"
            "No administrator account or separate Python installation is needed. "
            "Allow at least 3 GB of free space for these components in addition to the app. "
            "After setup, local voice/text assistance works without model downloads. "
            "Web features still need internet. Windows microphone access must be enabled.\n\n"
            f"Models, settings and logs will be saved in:\n{data_dir()}"
        )
        text.setWordWrap(True)
        consent = QCheckBox("Download and install these local components on this device")
        intro.registerField("consent*", consent)
        layout = QVBoxLayout(intro)
        layout.addWidget(text)
        layout.addWidget(consent)
        self.addPage(intro)
        self.addPage(InstallPage())
        done = QWizardPage()
        done.setTitle("VoxMate is ready")
        done.setSubTitle("Select Launch VoxMate to start the assistant.")
        layout = QVBoxLayout(done)
        label = QLabel(
            "The local runtime and model files have been verified. The language model "
            "will load when VoxMate opens; this can take a little time on a CPU.\n\n"
            "Use the microphone button or Shift + . for voice input. Closing the main "
            "window keeps VoxMate in the system tray. Choose Exit VoxMate there to quit."
        )
        label.setWordWrap(True)
        layout.addWidget(label)
        self.addPage(done)
        self.setButtonText(QWizard.WizardButton.NextButton, "Continue")
        self.setButtonText(QWizard.WizardButton.FinishButton, "Launch VoxMate")
        self.setOption(QWizard.WizardOption.NoBackButtonOnLastPage, True)
        self.currentIdChanged.connect(self.update_navigation)

    def update_navigation(self, page_id):
        # QWizard updates buttons after initializePage; enforce this afterwards.
        if page_id == 1 and self.thread and self.thread.isRunning():
            self.button(QWizard.WizardButton.BackButton).setEnabled(False)

    def reject(self):
        if self.thread and self.thread.isRunning():
            self.closing = True
            self.thread.cancel.set()
            self.setWindowTitle("VoxMate Setup — cancelling…")
            self.button(QWizard.WizardButton.CancelButton).setEnabled(False)
            return
        super().reject()
