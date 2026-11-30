"""Locations shared by the setup wizard, frozen app and model loaders."""
import json
import os
import sys
from pathlib import Path


def bundle_dir():
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def app_dir():
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else bundle_dir()


def data_dir():
    override = os.environ.get("VOXMATE_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if (app_dir() / "portable.flag").exists():
        return app_dir() / "data"
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "VoxMate"


def manifest_path():
    return bundle_dir() / "packaging" / "assets.json"


def model_dir(name):
    return data_dir() / "models" / name


def runtime_dir():
    manifest = json.loads(manifest_path().read_text(encoding="utf-8"))
    return data_dir() / "runtime" / manifest["runtime"]["version"]


def server_path():
    return next(runtime_dir().rglob("llama-server.exe"), None)


def setup_configured():
    return (data_dir() / "setup.json").is_file()


def configure_environment():
    """Must run before importing torch/transformers or starting the GUI."""
    root = data_dir()
    (root / "logs").mkdir(parents=True, exist_ok=True)
    os.environ["HF_HOME"] = str(root / "cache" / "huggingface")
    os.environ["TORCH_HOME"] = str(root / "cache" / "torch")
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    if setup_configured():
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
