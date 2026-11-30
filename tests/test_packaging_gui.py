import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest
import time
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QWizard
from gui.setup_wizard import SetupWizard


class WizardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_install_requires_consent_and_does_not_start_on_open(self):
        with patch("gui.setup_wizard.provision") as install:
            wizard = SetupWizard()
            wizard.show()
            self.app.processEvents()
            self.assertFalse(wizard.button(QWizard.WizardButton.NextButton).isEnabled())
            self.assertIsNone(wizard.thread)
            wizard.setField("consent", True)
            self.app.processEvents()
            self.assertTrue(wizard.button(QWizard.WizardButton.NextButton).isEnabled())
            install.assert_not_called()
            wizard.reject()

    def test_active_download_blocks_back_and_cancels_cleanly(self):
        def install(cancel, report):
            cancel.wait(2)

        with patch("gui.setup_wizard.provision", install):
            wizard = SetupWizard()
            wizard.show()
            self.app.processEvents()
            wizard.setField("consent", True)
            wizard.next()
            self.app.processEvents()
            self.assertEqual(wizard.currentId(), 1)
            try:
                self.assertFalse(wizard.button(QWizard.WizardButton.BackButton).isEnabled())
            finally:
                wizard.reject()
                deadline = time.monotonic() + 3
                while wizard.thread.isRunning() and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(.01)
                self.app.processEvents()
            self.assertFalse(wizard.thread.isRunning())
            self.assertFalse(wizard.isVisible())


if __name__ == "__main__":
    unittest.main()
