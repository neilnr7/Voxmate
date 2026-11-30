# Build from the repository root: python -m PyInstaller packaging/VoxMate.spec
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_data_files, copy_metadata
from importlib.metadata import distributions

root = Path(SPECPATH).parent
datas = [(str(root / "packaging" / "assets.json"), "packaging")]
binaries = []
hiddenimports = ["pyttsx3.drivers.sapi5", "pythoncom", "pywintypes",
                 "win32timezone", "comtypes.stream", "transformers.models.bert.modeling_bert",
                 "send2trash.win.modern", "send2trash.win.legacy"]
for package in ("silero_vad", "faster_whisper", "ctranslate2", "sounddevice",
                "_sounddevice_data", "torchaudio", "sentence_transformers"):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hiddenimports += h
datas += collect_data_files("certifi")
for package in ("torch", "transformers", "sentence-transformers", "huggingface-hub",
                "tokenizers", "safetensors", "tqdm", "regex", "requests", "numpy"):
    datas += copy_metadata(package)
# Retain installed distribution metadata and packaged license texts for this
# isolated build environment, including transitive native dependencies.
for distribution in distributions():
    if distribution.metadata.get("Name"):
        datas += copy_metadata(distribution.metadata["Name"])

a = Analysis(
    [str(root / "desktop_main.py")], pathex=[str(root)],
    binaries=binaries, datas=datas, hiddenimports=hiddenimports,
    excludes=["tensorflow", "jax", "matplotlib", "IPython", "pytest", "torchvision"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="VoxMate",
          debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
          console=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="VoxMate")
