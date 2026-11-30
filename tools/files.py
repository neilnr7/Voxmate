"""User-directed file tools; never resolve bare filenames against VoxMate's cwd."""
import codecs
from datetime import datetime
import fnmatch
from functools import wraps
import os
from pathlib import Path
import shutil
import tempfile
import time
from tools.file_paths import (PathError, is_link, locations, protect_root,
                              require_regular_path, resolve_path, validate_name)


def file_tool(function):
    @wraps(function)
    def execute(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except Exception as error:
            return {"success": False, "error": str(error), "error_code": type(error).__name__}
    return execute


def integer(value, minimum, maximum, name):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer from {minimum} to {maximum}.")


def boolean(value, name):
    if type(value) is not bool:
        raise ValueError(f"{name} must be true or false.")


def existing(path, directory=False):
    result = resolve_path(path)
    require_regular_path(result)
    if not result.exists():
        raise FileNotFoundError(f"Path does not exist: {result}")
    if directory and not result.is_dir():
        raise NotADirectoryError(f"Not a directory: {result}")
    return result


@file_tool
def get_file_locations() -> dict:
    """Get the user's actual Home, Desktop, Documents, Downloads and media locations, including Windows folder redirection. Use these instead of guessing usernames or application directories."""
    return {"success": True, "locations": locations(),
            "message": "Use a returned location or explicit absolute path. Bare filenames require search or clarification."}


@file_tool
def list_files(path: str, offset: int = 0, limit: int = 100) -> dict:
    """List one directory with absolute entry paths; paginated to bound results.

    Args:
        path: Full directory path or alias such as Desktop, Documents/work, Downloads.
        offset: Entries to skip; use next_offset for another page.
        limit: Maximum returned entries (1-500).
    """
    integer(offset, 0, 1000000, "offset")
    integer(limit, 1, 500, "limit")
    folder = existing(path, directory=True)
    entries, more, scanned = [], False, 0
    with os.scandir(folder) as iterator:
        for index, item in enumerate(iterator):
            scanned = index + 1
            if index < offset:
                continue
            if len(entries) == limit:
                more = True
                break
            try:
                kind = "link" if is_link(Path(item.path)) else ("folder" if item.is_dir(follow_symlinks=False) else "file")
                entries.append({"name": item.name, "path": item.path, "type": kind})
            except OSError:
                entries.append({"name": item.name, "path": item.path, "type": "unavailable"})
    return {"success": True, "path": str(folder), "entries": entries,
            "files": [e["name"] for e in entries if e["type"] == "file"],
            "folders": [e["name"] for e in entries if e["type"] == "folder"],
            "returned_items": len(entries), "total_items": None if more else scanned,
            "truncated": more, "next_offset": offset + len(entries) if more else None}


@file_tool
def find_file(query: str, path: str = "", match_mode: str = "contains",
              max_results: int = 100, timeout_seconds: int = 10,
              max_entries: int = 50000, include_hidden: bool = False) -> dict:
    """Find files by filename. Empty path searches the user's Desktop, Documents, Downloads, Pictures, Music and Videos, never the app directory. Specify another folder or drive explicitly to search there. Inspect complete/truncated: partial results cannot establish uniqueness or absence.

    Args:
        query: Filename/fragment, or wildcard pattern when match_mode is glob.
        path: Full search folder/drive or known-folder alias; empty uses user folders.
        match_mode: contains, exact, or glob (e.g. *.pdf).
        max_results: Match limit (1-500).
        timeout_seconds: Cooperative time limit (1-30); blocked filesystem calls can take longer.
        max_entries: Filesystem entry limit (1-200000).
        include_hidden: Include hidden entries, except cache/system metadata directories.
    """
    if not isinstance(query, str) or not query.strip() or any(c in query for c in '/\\\0'):
        raise ValueError("Supply a filename or pattern, not a path, as query.")
    if match_mode not in {"contains", "exact", "glob"}:
        raise ValueError("match_mode must be contains, exact, or glob.")
    integer(max_results, 1, 500, "max_results")
    integer(timeout_seconds, 1, 30, "timeout_seconds")
    integer(max_entries, 1, 200000, "max_entries")
    boolean(include_hidden, "include_hidden")
    if not isinstance(path, str):
        raise ValueError("path must be a string.")
    roots = [existing(path, directory=True)] if path.strip() else [
        Path(p) for key, p in locations().items() if key not in {"home", "onedrive"} and Path(p).is_dir()]
    if not roots:
        raise PathError("No user search folders available. Specify the search folder explicitly.")
    for root in roots:
        require_regular_path(root)
    deadline = time.monotonic() + timeout_seconds
    stack = list(reversed(roots))
    visited, matches, errors, skipped = set(), [], [], set()
    scanned, reason = 0, None
    ignored = {".git", ".venv", ".build-venv", "node_modules", "__pycache__", "appdata", "$recycle.bin", "system volume information"}
    needle = query.strip().casefold()
    while stack and reason is None:
        folder = stack.pop()
        identity = os.path.normcase(str(folder.resolve()))
        if identity in visited:
            continue
        visited.add(identity)
        try:
            with os.scandir(folder) as iterator:
                for item in iterator:
                    if time.monotonic() >= deadline or scanned >= max_entries:
                        reason = "time_limit" if time.monotonic() >= deadline else "entry_limit"
                        break
                    scanned += 1
                    target = Path(item.path)
                    try:
                        info = item.stat(follow_symlinks=False)
                        if is_link(target):
                            skipped.add("links_or_reparse_points")
                            continue
                        if not include_hidden and (item.name.startswith('.') or getattr(info, 'st_file_attributes', 0) & 2):
                            skipped.add("hidden_entries")
                            continue
                        if item.is_dir(follow_symlinks=False):
                            if item.name.casefold() in ignored:
                                skipped.add("cache_and_system_directories")
                            else:
                                stack.append(target)
                        elif item.is_file(follow_symlinks=False):
                            name = item.name.casefold()
                            match = (name == needle if match_mode == "exact" else
                                     fnmatch.fnmatchcase(name, needle) if match_mode == "glob" else needle in name)
                            if match:
                                matches.append(str(target))
                                if len(matches) >= max_results:
                                    reason = "result_limit"
                                    break
                    except OSError as error:
                        if len(errors) < 20:
                            errors.append({"path": str(target), "error": str(error)})
        except OSError as error:
            if len(errors) < 20:
                errors.append({"path": str(folder), "error": str(error)})
    matches.sort(key=lambda p: (Path(p).name.casefold() != needle, p.casefold()))
    partial = bool(reason or errors)
    return {"success": True, "query": query, "search_path": str(roots[0]) if len(roots) == 1 else None,
            "search_paths": [str(p) for p in roots], "match_mode": match_mode,
            "matches": matches, "total_matches": len(matches), "scanned_entries": scanned,
            "complete": not partial, "truncated": bool(reason), "stop_reason": reason,
            "scan_errors": errors, "excluded": sorted(skipped),
            "message": f"Found {len(matches)} file(s) in the reported search scope." +
                       (" Search is partial; narrow the location before choosing a file." if partial else "")}


@file_tool
def read_file(path: str, offset: int = 0, max_chars: int = 4000, encoding: str = "auto") -> dict:
    """Read a bounded text-file page. Not a PDF, DOCX, spreadsheet or image parser.

    Args:
        path: Exact full file path, known-folder path, or path returned by find_file.
        offset: Character offset (not bytes); use next_offset for another page.
        max_chars: Page size (1-16000 characters).
        encoding: auto detects UTF BOMs, otherwise UTF-8; or an explicit Python text encoding.
    """
    integer(offset, 0, 1000000, "offset")
    integer(max_chars, 1, 16000, "max_chars")
    target = existing(path)
    if not target.is_file():
        raise ValueError("The requested path is not a regular file.")
    codecs.lookup("utf-8" if encoding == "auto" else encoding)
    with target.open("rb") as source:
        prefix = source.read(4096)
    if encoding == "auto":
        encoding = ("utf-32" if prefix.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)) else
                    "utf-16" if prefix.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)) else "utf-8-sig")
        if encoding == "utf-8-sig" and b"\0" in prefix:
            raise ValueError("This appears to be binary. read_file supports text files only.")
    with target.open("r", encoding=encoding, newline="") as source:
        remaining = offset
        while remaining:
            chunk = source.read(min(remaining, 8192))
            if not chunk:
                break
            remaining -= len(chunk)
        content = source.read(max_chars + 1)
    more = len(content) > max_chars
    content = content[:max_chars]
    return {"success": True, "path": str(target), "content": content, "encoding": encoding,
            "offset": offset, "truncated": more, "next_offset": offset + len(content) if more else None}


def write_target(path):
    target = resolve_path(path)
    require_regular_path(target)
    if not target.parent.is_dir():
        raise FileNotFoundError(f"Parent directory does not exist: {target.parent}. Create it explicitly first.")
    if target.exists() and not target.is_file():
        raise ValueError(f"Path is not a regular file: {target}")
    return target


@file_tool
def create_file(path: str, content: str = "") -> dict:
    """Create a new UTF-8 text file with optional content. Never overwrites. Parent must exist. Use a full path or Documents/name.txt etc."""
    if not isinstance(content, str):
        raise ValueError("content must be text.")
    content.encode('utf-8')
    target = write_target(path)
    with target.open("x", encoding="utf-8", newline="") as output:
        output.write(content)
    return {"success": True, "path": str(target), "characters_written": len(content), "message": "File created."}


@file_tool
def write_file(path: str, content: str, overwrite: bool = False,
               append: bool = False, encoding: str = "utf-8") -> dict:
    """Write text to an explicit location. Existing data is preserved unless overwrite=True or append=True. Set overwrite only when the user asked to replace contents; append adds text without inserting newlines. Parent must exist; use create_folder first. Never uses the application folder implicitly."""
    boolean(overwrite, "overwrite")
    boolean(append, "append")
    if overwrite and append:
        raise ValueError("Choose overwrite or append, not both.")
    if not isinstance(content, str):
        raise ValueError("content must be text.")
    codecs.lookup(encoding)
    content.encode(encoding)
    target = write_target(path)
    if append:
        with target.open("a", encoding=encoding, newline="") as output:
            output.write(content)
    elif overwrite:
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding=encoding, newline="", dir=target.parent,
                                             prefix=".voxmate-", delete=False) as output:
                temporary = Path(output.name)
                output.write(content)
                output.flush()
                os.fsync(output.fileno())
            if target.exists():
                shutil.copymode(target, temporary)
            os.replace(temporary, target)
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)
    else:
        with target.open("x", encoding=encoding, newline="") as output:
            output.write(content)
    return {"success": True, "path": str(target), "characters_written": len(content),
            "mode": "append" if append else "overwrite" if overwrite else "create", "message": "File written."}


@file_tool
def rename_file(path: str, new_name: str) -> dict:
    """Rename a file or folder within its directory without replacing anything. new_name must be a filename only. Use move_file for a different directory."""
    source = existing(path)
    protect_root(source)
    validate_name(new_name)
    destination = source.with_name(new_name)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Destination already exists: {destination}")
    source.rename(destination)
    return {"success": True, "old_path": str(source), "new_path": str(destination), "message": "Renamed."}


def destination_path(source, destination):
    target = resolve_path(destination)
    require_regular_path(target)
    if target.is_dir():
        target = target / source.name
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"Destination already exists: {target}. Choose a different name.")
    if not target.parent.is_dir():
        raise FileNotFoundError(f"Destination folder does not exist: {target.parent}")
    if source.is_dir() and target.resolve().is_relative_to(source.resolve()):
        raise ValueError("Cannot copy or move a folder into itself or its descendants.")
    return target


def check_tree_links(source):
    if source.is_dir():
        def walk_error(error):
            raise error
        for root, dirs, files in os.walk(source, followlinks=False, onerror=walk_error):
            for name in dirs + files:
                if is_link(Path(root) / name):
                    raise PathError("Folder contains links/reparse points. Operate on the real files explicitly.")


@file_tool
def copy_file(source: str, destination: str) -> dict:
    """Copy a file or folder without replacing/merging data. destination is a full new path or existing folder (keeps source name). Missing parents must be created first. Links are not followed."""
    source_path = existing(source)
    target = destination_path(source_path, destination)
    check_tree_links(source_path)
    if source_path.is_dir():
        shutil.copytree(source_path, target, symlinks=True)
    elif source_path.is_file():
        created = False
        try:
            with source_path.open("rb") as original, target.open("xb") as output:
                created = True
                shutil.copyfileobj(original, output)
            shutil.copystat(source_path, target)
        except OSError:
            if created:
                target.unlink(missing_ok=True)
            raise
    else:
        raise ValueError("Source is not a regular file or folder.")
    return {"success": True, "source": str(source_path), "destination": str(target), "message": "Copied."}


@file_tool
def move_file(source: str, destination: str) -> dict:
    """Move a file/folder to a full new path or existing directory. Refuses collisions, merges and moving a folder into itself. Never overwrites. Links/reparse points are rejected."""
    source_path = existing(source)
    protect_root(source_path)
    target = destination_path(source_path, destination)
    check_tree_links(source_path)
    try:
        source_path.rename(target)
    except OSError as error:
        import errno
        if error.errno != errno.EXDEV and getattr(error, "winerror", None) != 17:
            raise
        copied = copy_file(str(source_path), str(target))
        if not copied["success"]:
            return copied
        try:
            shutil.rmtree(source_path) if source_path.is_dir() else source_path.unlink()
        except OSError as removal:
            return {"success": False, "error": f"Copied but could not remove source: {removal}",
                    "source": str(source_path), "destination": str(target), "copied": True}
    return {"success": True, "source": str(source_path), "destination": str(target), "message": "Moved."}


@file_tool
def delete_file(path: str, recursive: bool = False, permanent: bool = False) -> dict:
    """Send an explicit file/folder to the Windows Recycle Bin by default. Never falls back to permanent removal. Nonempty folders require recursive=True, only when requested. permanent=True irreversibly deletes: set only if the user explicitly requested permanent deletion. Drive/home/known-folder/application roots are protected."""
    boolean(recursive, "recursive")
    boolean(permanent, "permanent")
    target = existing(path)
    protect_root(target)
    check_tree_links(target)
    if target.is_dir() and not recursive and any(target.iterdir()):
        raise ValueError("Folder is not empty. Recursive deletion must be explicitly requested.")
    if permanent:
        shutil.rmtree(target) if target.is_dir() else target.unlink()
    else:
        try:
            from send2trash import send2trash
        except ImportError:
            raise ValueError("Recycle Bin support missing. Install Send2Trash or update VoxMate; nothing was deleted.")
        send2trash(str(target))
    return {"success": True, "path": str(target), "permanent": permanent,
            "message": "Permanently deleted." if permanent else "Sent to Recycle Bin."}


@file_tool
def get_file_info(path: str) -> dict:
    """Get metadata for an exact file/folder path. Folder size is not recursively calculated; size_bytes is null for folders."""
    target = existing(path)
    info = target.stat()
    folder = target.is_dir()
    return {"success": True, "path": str(target), "name": target.name,
            "type": "folder" if folder else "file", "extension": "" if folder else target.suffix,
            "size_bytes": None if folder else info.st_size,
            "created": datetime.fromtimestamp(info.st_ctime).isoformat(timespec="seconds"),
            "modified": datetime.fromtimestamp(info.st_mtime).isoformat(timespec="seconds"),
            "accessed": datetime.fromtimestamp(info.st_atime).isoformat(timespec="seconds")}


@file_tool
def create_folder(path: str) -> dict:
    """Create an explicitly located folder and missing parents. Accepts full paths or Documents/work etc. Never uses the project/working directory as a default."""
    target = resolve_path(path)
    require_regular_path(target)
    target.mkdir(parents=True, exist_ok=True)
    return {"success": True, "path": str(target), "message": "Folder is ready."}
