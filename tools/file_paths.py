"""Resolve user locations independently of the process working directory."""
import ctypes
import os
from pathlib import Path
import re
import stat
import uuid

FOLDER_IDS = {
    "desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
    "documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "downloads": "374DE290-123F-4565-9164-39C4925E467B",
    "pictures": "33E28130-4E1E-4676-835A-98395C3BC3BB",
    "music": "4BD8D571-6D19-48D3-BE97-422220080E43",
    "videos": "18989B1D-99B5-455B-841C-AB7C74E4DDFC",
}


class PathError(ValueError):
    pass


def known_folder(name):
    if os.name == "nt":
        shell = ctypes.WinDLL("shell32", use_last_error=True)
        ole = ctypes.WinDLL("ole32", use_last_error=True)
        get_path = shell.SHGetKnownFolderPath
        get_path.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p,
                             ctypes.POINTER(ctypes.c_void_p)]
        get_path.restype = ctypes.c_long
        ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        folder_id = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(FOLDER_IDS[name]).bytes_le)
        pointer = ctypes.c_void_p()
        try:
            if get_path(ctypes.byref(folder_id), 0x4000, None, ctypes.byref(pointer)) == 0:
                return Path(ctypes.wstring_at(pointer))
            raise PathError(f"Windows could not resolve your {name} folder. Provide its full path.")
        finally:
            if pointer.value:
                ole.CoTaskMemFree(pointer)
    return Path.home() / name.capitalize()


def locations():
    result = {"home": str(Path.home())}
    for name in FOLDER_IDS:
        try:
            result[name] = str(known_folder(name))
        except (OSError, PathError):
            continue
    if os.environ.get("OneDrive"):
        result["onedrive"] = os.environ["OneDrive"]
    return result


def validate_name(name):
    if not isinstance(name, str) or not name or name in {".", ".."}:
        raise PathError("A non-empty filename is required.")
    if any(ord(c) < 32 or c in '<>:"/\\|?*' for c in name) or name.endswith((" ", ".")):
        raise PathError("Invalid Windows filename; do not include a path, wildcard, colon or trailing dot/space.")
    stem = name.split(".")[0].upper()
    if stem in {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} or re.fullmatch(r"(?:COM|LPT)[1-9¹²³]", stem):
        raise PathError("Windows device names cannot be used as filenames.")
    return name


def resolve_path(value):
    if not isinstance(value, str) or not value.strip():
        raise PathError("Specify a full path or a location such as Documents/report.txt.")
    value = value.strip()
    if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    value = os.path.expandvars(os.path.expanduser(value))
    if re.search(r"%[^%]+%|\$\{?\w+", value):
        raise PathError("The path contains an unresolved environment variable.")
    if value.startswith(("\\\\?\\", "\\\\.\\")):
        raise PathError("Windows device paths are not supported. Use a normal file path.")
    if not Path(value).is_absolute():
        parts = re.split(r"[/\\]", value, maxsplit=1)
        alias = parts[0].casefold()
        alias = {"my documents": "documents", "my desktop": "desktop", "my downloads": "downloads"}.get(alias, alias)
        known = locations()
        if alias not in known:
            raise PathError("Relative paths have no implicit working folder. Specify a full path or Desktop/Documents/Downloads plus a filename.")
        base = Path(known[alias]).resolve()
        result = Path(os.path.abspath(base / (parts[1].replace("\\", os.sep) if len(parts) == 2 else "")))
        if not result.resolve().is_relative_to(base):
            raise PathError("The path escapes the named folder. Provide the full intended path.")
    else:
        result = Path(os.path.abspath(value))
    for part in result.parts[1:]:
        validate_name(part)
    return result


def is_link(path):
    info = path.lstat()
    # Cloud placeholders are reparse points too, but do not redirect names.
    # Reject name-surrogate tags (junctions/symlinks), not normal OneDrive files.
    tag = getattr(info, "st_reparse_tag", None)
    redirected = bool(tag & 0x20000000) if tag is not None else bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    return path.is_symlink() or redirected


def require_regular_path(path):
    for part in (path, *path.parents):
        if part.exists() or part.is_symlink():
            if is_link(part):
                raise PathError("This path traverses a link/reparse point. Use the real target path explicitly.")


def protect_root(path):
    real = path.resolve()
    protected = {Path(p).resolve() for p in locations().values()}
    protected.add(Path(__file__).resolve().parent.parent)
    for key in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData"):
        if os.environ.get(key):
            protected.add(Path(os.environ[key]).resolve())
    if real == Path(real.anchor) or any(p == real or p.is_relative_to(real) for p in protected):
        raise PathError("Cannot delete, rename, or move a drive root, user location root, application root, or an ancestor of one.")
