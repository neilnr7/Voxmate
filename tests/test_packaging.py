import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile

from services import app_paths, provisioning as setup
from services.llm_manager import LLMManager


class Response:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def raise_for_status(self):
        pass

    def iter_content(self, size):
        yield self.body


class Session:
    def __init__(self, body):
        self.body = body

    def get(self, *args, **kwargs):
        return Response(self.body)


class PackagingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        env = patch.dict(os.environ, {"VOXMATE_DATA_DIR": str(self.root)})
        env.start()
        self.addCleanup(env.stop)
        self.cancel = threading.Event()

    def test_download_rejects_corruption_and_removes_partial(self):
        asset = {"size": 4, "sha256": hashlib.sha256(b"good").hexdigest()}
        target = self.root / "model"
        with self.assertRaisesRegex(RuntimeError, "Integrity"):
            setup.download(Session(b"oops"), "https://example.test", target, asset,
                           self.cancel, lambda *args: None)
        self.assertFalse(target.exists())
        self.assertFalse(target.with_name("model.part").exists())
        setup.download(Session(b"good"), "https://example.test", target, asset,
                       self.cancel, lambda *args: None)
        self.assertEqual(target.read_bytes(), b"good")

    def test_git_blob_verification(self):
        path = self.root / "config.json"
        path.write_bytes(b"{}")
        asset = {"size": 2, "git_sha1": hashlib.sha1(b"blob 2\0{}").hexdigest()}
        self.assertTrue(setup.valid_file(path, asset, self.cancel))

    def test_cancel_stops_before_download(self):
        self.cancel.set()
        with self.assertRaises(setup.SetupCancelled):
            setup.download(None, "unused", self.root / "model", {}, self.cancel, lambda *a: None)

    def test_archive_cannot_escape_destination(self):
        archive = self.root / "runtime.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("../escape.exe", b"bad")
        with self.assertRaisesRegex(RuntimeError, "Unsafe"):
            setup.extract_runtime(archive, self.root / "runtime", self.cancel)
        self.assertFalse((self.root / "escape.exe").exists())

    def test_setup_rechecks_missing_runtime_dll_and_model(self):
        manifest = {"runtime": {"version": "test"}, "models": {
            "llm": {"files": [{"path": "test.gguf", "size": 4}]}}}
        runtime = self.root / "runtime" / "test"
        runtime.mkdir(parents=True)
        (runtime / "llama-server.exe").write_bytes(b"exe")
        (runtime / "runtime.dll").write_bytes(b"dll")
        model = self.root / "models" / "llm" / "test.gguf"
        model.parent.mkdir(parents=True)
        model.write_bytes(b"gguf")
        marker = {"manifest": setup.manifest_id(manifest),
                  "runtime_files": {"llama-server.exe": 3, "runtime.dll": 3}}
        (self.root / "setup.json").write_text(json.dumps(marker))
        with patch.object(setup, "load_manifest", return_value=manifest):
            self.assertFalse(setup.setup_needed())
            (runtime / "runtime.dll").unlink()
            self.assertTrue(setup.setup_needed())
            (runtime / "runtime.dll").write_bytes(b"dll")
            model.unlink()
            self.assertTrue(setup.setup_needed())

    def test_portable_data_uses_current_app_directory(self):
        (self.root / "portable.flag").touch()
        with patch.dict(os.environ, {}, clear=True), patch.object(app_paths, "app_dir", return_value=self.root):
            self.assertEqual(app_paths.data_dir(), self.root / "data")

    def test_configured_server_uses_loopback_private_port(self):
        (self.root / "setup.json").write_text("{}")
        with patch.dict(os.environ):
            manager = LLMManager()
            self.assertTrue(manager.configured)
            self.assertEqual(os.environ["VOXMATE_LLM_URL"], manager.base_url)
            self.assertIn("127.0.0.1", manager.base_url)
            self.assertEqual(manager.log_path, self.root / "logs" / "llama-server.log")

    def test_external_server_is_never_terminated(self):
        manager = LLMManager()
        with patch("services.llm_manager.subprocess.Popen") as process:
            manager.process = process
            manager.stop()
            process.terminate.assert_not_called()

    def test_failed_repair_invalidates_previous_success(self):
        marker = self.root / "setup.json"
        marker.write_text('{"manifest":"old"}')
        manifest = {"runtime": {"version": "test", "size": 1, "url": "unused"}, "models": {}}
        with patch.object(setup, "load_manifest", return_value=manifest), \
                patch.object(setup, "download", side_effect=RuntimeError("network failed")):
            with self.assertRaisesRegex(RuntimeError, "network failed"):
                setup.provision(self.cancel, lambda *args: None)
        self.assertFalse(marker.exists())

    def test_complete_provisioning_and_offline_revalidation(self):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("llama-server.exe", b"exe")
            zf.writestr("backend.dll", b"dll")
        runtime = archive.getvalue()
        model = b"test model"
        manifest = {
            "runtime": {"version": "test", "url": "https://example.test/runtime.zip",
                        "size": len(runtime), "sha256": hashlib.sha256(runtime).hexdigest()},
            "models": {"llm": {"repo": "example/model", "revision": "pinned",
                       "files": [{"path": "model.gguf", "size": len(model),
                                  "sha256": hashlib.sha256(model).hexdigest()}]}}}
        session = Session(b"")
        session.headers = {}
        session.get = lambda url, **kw: Response(runtime if url.endswith(".zip") else model)
        with patch.object(setup, "load_manifest", return_value=manifest), \
                patch.object(setup.requests, "Session") as factory:
            factory.return_value.__enter__.return_value = session
            updates = []
            setup.provision(self.cancel, lambda msg, percent: updates.append(percent))
            self.assertFalse(setup.setup_needed())
            self.assertEqual(updates[-1], 100)
            # A prepared installation can be revalidated with no network access.
            session.get = lambda *args, **kw: self.fail("Verified assets must be reused offline")
            setup.provision(self.cancel, lambda *args: None)
            self.assertFalse(setup.setup_needed())


if __name__ == "__main__":
    unittest.main()
