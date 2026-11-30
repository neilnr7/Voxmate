"""Pinned, integrity-checked first-run assets. No GUI or ML imports here."""
import hashlib
import json
import os
import shutil
import stat
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import quote

import requests

from services.app_paths import data_dir, manifest_path


class SetupCancelled(Exception):
    pass


def load_manifest():
    return json.loads(manifest_path().read_text(encoding="utf-8"))


def manifest_id(manifest):
    return hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()


def check_cancel(cancel):
    if cancel.is_set():
        raise SetupCancelled("Setup cancelled. Completed downloads will be reused.")


def valid_file(path, asset, cancel):
    if not path.is_file() or path.stat().st_size != asset["size"]:
        return False
    digest = hashlib.sha256() if asset.get("sha256") else hashlib.sha1()
    if not asset.get("sha256"):
        digest.update(f"blob {asset['size']}\0".encode())
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            check_cancel(cancel)
            digest.update(chunk)
    return digest.hexdigest() == (asset.get("sha256") or asset["git_sha1"])


def download(session, url, target, asset, cancel, report):
    check_cancel(cancel)
    report(f"Checking {target.name}", 0)
    if valid_file(target, asset, cancel):
        report(f"Already verified: {target.name}", asset["size"])
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    try:
        with session.get(url, stream=True, timeout=(15, 30)) as response:
            response.raise_for_status()
            count = 0
            with partial.open("wb") as handle:
                for chunk in response.iter_content(1024 * 1024):
                    check_cancel(cancel)
                    if not chunk:
                        continue
                    count += len(chunk)
                    if count > asset["size"]:
                        raise RuntimeError(f"Unexpected download size for {target.name}.")
                    handle.write(chunk)
                    report(f"Downloading {target.name}", count)
        if not valid_file(partial, asset, cancel):
            raise RuntimeError(f"Integrity check failed for {target.name}. Please retry setup.")
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def extract_runtime(archive, destination, cancel):
    """Reject zip traversal, links and excessive expansion before writing."""
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zf:
        if sum(item.file_size for item in zf.infolist()) > 1024 ** 3:
            raise RuntimeError("Runtime archive is unexpectedly large.")
        for item in zf.infolist():
            check_cancel(cancel)
            path = PurePosixPath(item.filename.replace("\\", "/"))
            mode = item.external_attr >> 16
            if path.is_absolute() or ".." in path.parts or ":" in item.filename or stat.S_ISLNK(mode):
                raise RuntimeError("Unsafe path in runtime archive.")
            target = destination.joinpath(*path.parts)
            if not target.resolve().is_relative_to(destination.resolve()):
                raise RuntimeError("Runtime path escapes its destination.")
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(item) as source, target.open("wb") as output:
                    while chunk := source.read(1024 * 1024):
                        check_cancel(cancel)
                        output.write(chunk)


def setup_needed():
    manifest = load_manifest()
    root = data_dir()
    try:
        marker = json.loads((root / "setup.json").read_text(encoding="utf-8"))
        if marker.get("manifest") != manifest_id(manifest):
            return True
        runtime = root / "runtime" / manifest["runtime"]["version"]
        records = marker["runtime_files"]
        if not records or not any(Path(f).name == "llama-server.exe" for f in records):
            return True
        for name, size in records.items():
            file = runtime / name
            if not file.is_file() or file.stat().st_size != size:
                return True
        for key, model in manifest["models"].items():
            for file in model["files"]:
                path = root / "models" / key / file["path"]
                if not path.is_file() or path.stat().st_size != file["size"]:
                    return True
        return False
    except (OSError, ValueError, KeyError, TypeError):
        return True


def provision(cancel, report):
    manifest = load_manifest()
    root = data_dir()
    root.mkdir(parents=True, exist_ok=True)
    # A failed repair must not leave an older success marker authorizing launch.
    (root / "setup.json").unlink(missing_ok=True)
    # Leave room for downloads, extracted runtime, caches and temporary files.
    required = sum(f["size"] for m in manifest["models"].values() for f in m["files"])
    remaining = sum(f["size"] for k, m in manifest["models"].items() for f in m["files"]
                    if not (root / "models" / k / f["path"]).exists())
    if shutil.disk_usage(root).free < remaining + 1024 ** 3:
        raise RuntimeError("Not enough free disk space. Allow at least 3 GB for setup assets.")
    runtime = manifest["runtime"]
    total = required + runtime["size"]
    completed = 0

    def progress(message, count):
        report(message, min(99, int((completed + count) * 100 / total)))

    with requests.Session() as session:
        session.headers["User-Agent"] = "VoxMate-Setup/1.0"
        archive = root / "downloads" / (runtime["version"] + ".zip")
        download(session, runtime["url"], archive, runtime, cancel, progress)
        completed += runtime["size"]
        destination = root / "runtime" / runtime["version"]
        report("Extracting the local inference runtime...", int(completed * 100 / total))
        extract_runtime(archive, destination, cancel)
        if not list(destination.rglob("llama-server.exe")):
            raise RuntimeError("The runtime archive does not contain llama-server.exe.")
        for key, model in manifest["models"].items():
            for asset in model["files"]:
                url = f"https://huggingface.co/{model['repo']}/resolve/{model['revision']}/{quote(asset['path'])}"
                download(session, url, root / "models" / key / asset["path"], asset, cancel, progress)
                completed += asset["size"]
    check_cancel(cancel)
    records = {p.relative_to(destination).as_posix(): p.stat().st_size
               for p in destination.rglob("*") if p.is_file()}
    temporary = root / "setup.json.tmp"
    temporary.write_text(json.dumps({"manifest": manifest_id(manifest), "runtime_files": records}, indent=2), encoding="utf-8")
    os.replace(temporary, root / "setup.json")
    report("All downloads verified. Ready to launch VoxMate.", 100)
