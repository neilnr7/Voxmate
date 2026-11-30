"""All file mutations are confined to fresh temporary directories."""
import ast
import contextlib
import errno
import io
import json
import os
from pathlib import Path
import re
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from tools import files, file_paths
from tools.registry import ToolRegistry


class FileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.docs = self.root / "Redirected Documents"
        self.downloads = self.root / "Downloads"
        self.docs.mkdir()
        self.downloads.mkdir()
        self.known = {"home": str(self.root), "documents": str(self.docs), "downloads": str(self.downloads)}
        for target in ("tools.file_paths.locations", "tools.files.locations"):
            mock = patch(target, return_value=self.known)
            mock.start()
            self.addCleanup(mock.stop)

    def ok(self, result):
        self.assertTrue(result["success"], result)
        return result

    def test_named_locations_and_explicit_paths(self):
        path = self.docs / "résumé.txt"
        self.ok(files.write_file("Documents/résumé.txt", "Hello 🌍"))
        self.assertEqual(path.read_text(encoding="utf-8"), "Hello 🌍")
        self.assertEqual(file_paths.resolve_path(f'"{path}"'), path)
        with patch.dict(os.environ, {"VOXMATE_FILE_TEST": str(self.docs)}):
            self.assertEqual(file_paths.resolve_path("%VOXMATE_FILE_TEST%/résumé.txt"), path)

    def test_ambiguous_relative_paths_never_use_cwd(self):
        for path in ("report.txt", "./report.txt", "work/report.txt", "D:report.txt", "current folder"):
            with self.subTest(path=path):
                self.assertFalse(files.write_file(path, "do not write")["success"])
        self.assertFalse(files.find_file("report", "unidentified folder")["success"])

    def test_create_folder_validates_input_and_creates_parents(self):
        for path in ("", None, "Documents/../escaped", "Documents/CON.txt", "Documents/bad:name"):
            self.assertFalse(files.create_folder(path)["success"], path)
        self.ok(files.create_folder("Documents/work/nested"))
        self.assertTrue((self.docs / "work/nested").is_dir())

    def test_default_search_uses_user_folders_not_project(self):
        (self.docs / "Report.TXT").write_text("a")
        (self.downloads / "report-copy.txt").write_text("b")
        self.ok(files.create_folder(str(self.root / "project")))
        (self.root / "project" / "report-private.txt").write_text("c")
        result = self.ok(files.find_file("report"))
        self.assertEqual(len(result["matches"]), 2)
        self.assertNotIn(str(self.root / "project"), result["search_paths"])
        self.assertTrue(result["complete"])
        result = self.ok(files.find_file("report.txt", "Documents", match_mode="exact"))
        self.assertEqual([Path(p) for p in result["matches"]], [self.docs / "Report.TXT"])
        result = self.ok(files.find_file("*.txt", "Documents", match_mode="glob"))
        self.assertEqual(len(result["matches"]), 1)

    def test_search_bounds_and_exclusions_are_reported(self):
        for i in range(5):
            (self.docs / f"file{i}.txt").write_text("x")
        self.ok(files.create_folder("Documents/.git"))
        (self.docs / ".git" / "secret.txt").write_text("hidden")
        limited = self.ok(files.find_file("file", "Documents", max_results=1))
        self.assertFalse(limited["complete"])
        self.assertEqual(limited["stop_reason"], "result_limit")
        limited = self.ok(files.find_file("absent", "Documents", max_entries=1))
        self.assertEqual(limited["stop_reason"], "entry_limit")
        with patch("tools.files.time.monotonic", side_effect=[0, 20, 20]):
            limited = self.ok(files.find_file("file", "Documents", timeout_seconds=1))
        self.assertEqual(limited["stop_reason"], "time_limit")
        result = self.ok(files.find_file("secret", "Documents"))
        self.assertEqual(result["matches"], [])
        self.assertIn("hidden_entries", result["excluded"])

    def test_permission_errors_make_search_partial(self):
        with patch("tools.files.os.scandir", side_effect=PermissionError("denied")):
            result = self.ok(files.find_file("report", "Documents"))
        self.assertFalse(result["complete"])
        self.assertEqual(len(result["scan_errors"]), 1)

    def test_paginated_listing(self):
        for i in range(5):
            (self.docs / f"{i}.txt").touch()
        first = self.ok(files.list_files("Documents", limit=2))
        second = self.ok(files.list_files("Documents", offset=first["next_offset"], limit=2))
        last = self.ok(files.list_files("Documents", offset=second["next_offset"], limit=2))
        self.assertEqual(len(first["entries"]) + len(second["entries"]) + len(last["entries"]), 5)
        self.assertIsNone(last["next_offset"])
        self.assertFalse(set(e["path"] for e in first["entries"]) & set(e["path"] for e in second["entries"]))

    def test_paged_utf16_and_binary_reading(self):
        target = self.docs / "unicode.txt"
        target.write_text("αβγδεζη", encoding="utf-16")
        first = self.ok(files.read_file(str(target), max_chars=3))
        self.assertEqual(first["content"], "αβγ")
        second = self.ok(files.read_file(str(target), offset=first["next_offset"], max_chars=3))
        self.assertEqual(second["content"], "δεζ")
        target.write_bytes(b"\x00\x01\x02")
        self.assertFalse(files.read_file(str(target))["success"])

    def test_write_does_not_overwrite_without_explicit_flag(self):
        path = self.docs / "notes.txt"
        self.ok(files.create_file(str(path), "first"))
        self.assertFalse(files.write_file(str(path), "lost")["success"])
        self.assertEqual(path.read_text(), "first")
        self.ok(files.write_file(str(path), " plus", append=True))
        self.assertEqual(path.read_text(), "first plus")
        self.ok(files.write_file(str(path), "replaced", overwrite=True))
        self.assertEqual(path.read_text(), "replaced")
        self.assertFalse(files.create_file(str(path))["success"])

    def test_failed_atomic_replace_keeps_original_and_cleans_temp(self):
        path = self.docs / "notes.txt"
        path.write_text("original")
        with patch("tools.files.os.replace", side_effect=PermissionError("in use")):
            self.assertFalse(files.write_file(str(path), "new", overwrite=True)["success"])
        self.assertEqual(path.read_text(), "original")
        self.assertEqual(list(self.docs.glob(".voxmate-*")), [])

    def test_copy_move_rename_and_collisions(self):
        source = self.docs / "source.txt"
        source.write_text("contents")
        target = self.downloads / source.name
        self.ok(files.copy_file(str(source), str(self.downloads)))
        self.assertFalse(files.copy_file(str(source), str(self.downloads))["success"])
        self.assertFalse(files.move_file(str(source), str(self.downloads))["success"])
        self.assertEqual(target.read_text(), "contents")
        renamed = self.ok(files.rename_file(str(target), "renamed.txt"))["new_path"]
        self.ok(files.move_file(renamed, str(self.docs)))
        for name in ("../bad.txt", "bad:name", "NUL.txt", "bad."):
            self.assertFalse(files.rename_file(str(source), name)["success"])

    def test_directory_copy_move_and_self_descendant_rejection(self):
        tree = self.docs / "work"
        tree.mkdir()
        (tree / "file.txt").write_text("data")
        self.assertFalse(files.copy_file(str(tree), str(tree / "inside"))["success"])
        self.assertFalse(files.move_file(str(tree), str(tree / "inside"))["success"])
        self.ok(files.copy_file(str(tree), str(self.downloads)))
        self.assertEqual((self.downloads / "work/file.txt").read_text(), "data")
        self.ok(files.rename_file(str(tree), "renamed"))

    def test_cross_volume_failure_preserves_source(self):
        source = self.docs / "source.txt"
        source.write_text("original")
        with patch.object(Path, "rename", side_effect=OSError(errno.EXDEV, "cross volume")), \
                patch("tools.files.copy_file", return_value={"success": False, "error": "disk full"}):
            self.assertFalse(files.move_file(str(source), str(self.downloads))["success"])
        self.assertEqual(source.read_text(), "original")

    def test_recycle_default_and_no_permanent_fallback(self):
        target = self.docs / "delete.txt"
        target.write_text("keep")
        with patch("send2trash.send2trash", side_effect=OSError("recycle unavailable")) as recycle:
            self.assertFalse(files.delete_file(str(target))["success"])
            recycle.assert_called_once_with(str(target))
        self.assertTrue(target.exists())
        # Mock OS recycle operation; do not touch a real user's Recycle Bin.
        with patch("send2trash.send2trash", side_effect=lambda p: Path(p).unlink()):
            result = self.ok(files.delete_file(str(target)))
        self.assertFalse(result["permanent"])

    def test_permanent_and_recursive_are_explicit(self):
        tree = self.docs / "work"
        tree.mkdir()
        (tree / "keep.txt").touch()
        self.assertFalse(files.delete_file(str(tree), permanent=True)["success"])
        self.assertFalse(files.delete_file(str(tree), recursive="true")["success"])
        self.ok(files.delete_file(str(tree), recursive=True, permanent=True))
        self.assertFalse(tree.exists())

    def test_protected_roots(self):
        for root in (self.root, self.docs, Path(self.root.anchor)):
            self.assertFalse(files.delete_file(str(root), recursive=True, permanent=True)["success"])
            self.assertFalse(files.rename_file(str(root), "bad")["success"])

    def test_link_paths_are_rejected(self):
        source = self.docs / "real.txt"
        source.write_text("keep")
        with patch("tools.file_paths.is_link", side_effect=lambda p: p == source):
            self.assertFalse(files.write_file(str(source), "lost", overwrite=True)["success"])
            self.assertFalse(files.delete_file(str(source), permanent=True)["success"])
        self.assertEqual(source.read_text(), "keep")

    def test_cloud_placeholders_are_not_confused_with_junctions(self):
        path = Mock()
        path.is_symlink.return_value = False
        path.lstat.return_value = Mock(st_reparse_tag=0x9000001A)
        self.assertFalse(file_paths.is_link(path))
        path.lstat.return_value = Mock(st_reparse_tag=0xA0000003)
        self.assertTrue(file_paths.is_link(path))

    def test_full_file_workflow_through_registry(self):
        registry = ToolRegistry()
        for name in ("create_folder", "write_file", "read_file", "copy_file", "move_file", "find_file"):
            registry.register(name, getattr(files, name))
        self.ok(registry.execute("create_folder", {"path": "Documents/work"}))
        self.ok(registry.execute("write_file", {"path": "Documents/work/notes.txt", "content": "hello"}))
        result = self.ok(registry.execute("read_file", {"path": "Documents/work/notes.txt"}))
        self.assertEqual(result["result"]["content"], "hello")
        self.ok(registry.execute("copy_file", {"source": "Documents/work/notes.txt", "destination": "Downloads"}))
        self.ok(registry.execute("move_file", {"source": "Downloads/notes.txt", "destination": "Downloads/archive.txt"}))
        result = self.ok(registry.execute("find_file", {"query": "archive.txt", "path": "Downloads", "match_mode": "exact"}))
        self.assertEqual([Path(p) for p in result["result"]["matches"]], [self.downloads / "archive.txt"])

    def test_generated_schemas_use_real_optional_arguments(self):
        registry = ToolRegistry()
        for name in ("get_file_locations", "find_file", "write_file", "read_file", "delete_file"):
            registry.register(name, getattr(files, name))
        search = registry.get_tool_schema("find_file")["function"]["parameters"]
        self.assertEqual(search["required"], ["query"])
        self.assertIn("match_mode", search["properties"])
        self.assertEqual(registry.get_tool_schema("write_file")["function"]["parameters"]["properties"]["overwrite"]["type"], "boolean")
        self.assertFalse(registry.execute("write_file", {"path": "notes.txt", "content": "data"})["success"])


class AgentWorkflowTests(unittest.TestCase):
    """Exercise the real Agent.run body without importing Windows tools or ML models."""
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / "agent.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        agent_class = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Agent")
        agent_class.body = [n for n in agent_class.body if isinstance(n, ast.FunctionDef) and n.name == "run"]
        namespace = {"os": os, "json": json, "re": re, "time": time,
                     "file_locations": lambda: {"documents": "C:/Users/Test/Documents"}}
        exec(compile(ast.Module(body=[agent_class], type_ignores=[]), str(source), "exec"), namespace)
        cls.Agent = namespace["Agent"]

    def test_partial_and_ambiguous_searches_stop_before_mutation(self):
        for partial, matches in ((True, ["C:/Users/Test/Documents/report.txt"]),
                                 (False, ["C:/one/report.txt", "C:/two/report.txt"])):
            with self.subTest(partial=partial):
                agent = self.Agent()
                registry = ToolRegistry()
                search = Mock(return_value={"success": True, "complete": not partial,
                              "matches": matches, "search_paths": ["Documents"]})
                move = Mock(return_value={"success": True})
                registry.register("find_file", search)
                registry.register("move_file", move)
                # Explicit fake schemas avoid type inspection of test mocks.
                agent.registry = registry
                agent.tools = [{"type": "function", "function": {"name": n}} for n in ("find_file", "move_file", "create_folder")]
                agent.router = Mock()
                agent.router.select_tools.return_value = [{"name": "move_file"}]
                agent.llm = Mock()
                agent.llm.last_usage = {}
                agent.llm.chat.return_value = {"tool_calls": [
                    {"id": "1", "function": {"name": "find_file", "arguments": '{"query":"report"}'}}]}
                with contextlib.redirect_stdout(io.StringIO()):
                    result = agent.run("Move report.txt to Downloads")
                move.assert_not_called()
                self.assertEqual(agent.llm.chat.call_count, 1)
                tools_sent = agent.llm.chat.call_args.kwargs["tools"]
                self.assertIn("find_file", [t["function"]["name"] for t in tools_sent])
                self.assertIn("create_folder", [t["function"]["name"] for t in tools_sent])
                prompt = agent.llm.chat.call_args.args[0][0]["content"]
                self.assertNotIn("Resolve relative file paths against the project root", prompt)
                self.assertIn("User locations", prompt)
                self.assertIsInstance(result, str)


class FileRoutingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Compile the real rule method without importing/downloading the model.
        source = Path(__file__).resolve().parents[1] / "tools" / "router.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        router_class = next(n for n in tree.body if isinstance(n, ast.ClassDef))
        router_class.body = [n for n in router_class.body if isinstance(n, ast.FunctionDef) and n.name == "get_rule_based_tool"]
        namespace = {"re": re}
        exec(compile(ast.Module(body=[router_class], type_ignores=[]), str(source), "exec"), namespace)
        cls.router = namespace["SemanticToolRouter"]()

    def test_file_requests_do_not_type_into_focused_application(self):
        cases = [
            ("Write hello to Documents/notes.txt", "write_file"),
            ("Append hello to D:\\Reports\\notes.txt", "write_file"),
            ("Find report.pdf in Downloads", "find_file"),
            ("Read Documents/notes.txt", "read_file"),
            ("Create notes.txt in Documents", "create_file"),
            ("Move report.pdf to D:\\Reports", "move_file"),
            ("Copy folder Documents/work to Downloads", "copy_file"),
            ("Show files in Downloads", "list_files"),
            ("Type hello in notepad", "type_text"),
            ("Write hello to the clipboard", "write_clipboard"),
            ("Search the web for Python files", "search_web"),
        ]
        for request, expected in cases:
            with self.subTest(request=request):
                self.assertEqual(self.router.get_rule_based_tool(request), expected)


if __name__ == "__main__":
    unittest.main()
