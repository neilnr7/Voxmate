"""Run the frozen bundle's offline import check with no desktop actions."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile


def main():
    root = Path(__file__).resolve().parent.parent
    executable = root / "dist" / "VoxMate" / "VoxMate.exe"
    test_data = root / "build" / "frozen-smoke"
    environment = {**os.environ, "QT_QPA_PLATFORM": "offscreen",
                   "VOXMATE_DATA_DIR": str(test_data), "HF_HUB_OFFLINE": "1",
                   "TRANSFORMERS_OFFLINE": "1"}
    result_path = test_data / "logs" / "self-test.json"
    result_path.unlink(missing_ok=True)
    result = subprocess.run([str(executable), "--self-test"], env=environment,
                            timeout=180, creationflags=subprocess.CREATE_NO_WINDOW)
    if not result_path.exists():
        raise RuntimeError(f"Frozen self-test did not write a result (exit {result.returncode}).")
    smoke = json.loads(result_path.read_text(encoding="utf-8"))
    if result.returncode or not smoke.get("ok"):
        raise RuntimeError(f"Frozen self-test failed: {smoke}. See {test_data / 'logs'}")
    archive = root / "release" / "VoxMate-Windows-x64.zip"
    with zipfile.ZipFile(archive) as zipped:
        names = set(zipped.namelist())
        for name in ["VoxMate/VoxMate.exe", "VoxMate/portable.flag",
                     "VoxMate/_internal/packaging/assets.json", "VoxMate/README.txt",
                     "VoxMate/_internal/PySide6/plugins/platforms/qwindows.dll"]:
            if name not in names:
                raise RuntimeError(f"Archive is missing {name}.")
        if any(name.lower().endswith(".gguf") for name in names):
            raise RuntimeError("The starter archive unexpectedly includes an LLM model.")
    digest = hashlib.sha256()
    with archive.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    report = {"frozen_imports_and_silero": smoke, "archive_structure": "passed",
              "archive_bytes": archive.stat().st_size, "sha256": digest.hexdigest(),
              "full_model_downloads_and_inference_tested": False,
              "clean_machine_tested": False}
    (root / "release" / "VALIDATION.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
