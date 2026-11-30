# VoxMate Windows packaging

## Implemented flow

This checkout's GUI entry point is `desktop_main.py`. The release is a
PyInstaller one-folder distribution: the end user extracts a ZIP and opens
`VoxMate.exe`. Python, Qt and the Python/native libraries are included. The
first-run Qt wizard requests consent to download the CPU llama.cpp runtime,
Qwen3 1.7B Q8_0, Whisper base, and MiniLM. It installs in a background thread,
checks upstream hashes, offers retry, and records success only after completion.
Finish opens the assistant. Subsequent launches check asset presence/sizes and
use local paths; model loaders cannot silently download missing assets.

```mermaid
flowchart TD
  EXE[VoxMate.exe + bundled Python/Qt] --> CHECK{Assets prepared?}
  CHECK -->|No| W[Consent + download wizard]
  W --> D[Verify pinned hashes; commit setup marker]
  CHECK -->|Yes| GUI[Existing MainWindow]
  D --> GUI
  GUI --> SERVER[Owned llama-server.exe on loopback private port]
  SERVER --> GGUF[Local Qwen3 Q8_0 GGUF]
  GUI --> WORKER[Existing assistant worker / agent / tools]
  WORKER --> ROUTER[Local MiniLM routing model]
  WORKER --> VOICE[Local Whisper base + bundled Silero VAD]
  WORKER --> TTS[Windows SAPI voices]
```

The server uses the existing context size (16384), parallelism (1), flash
attention and reasoning settings. CPU packaging sets GPU layers to zero.
Speech/router use CPU in a configured installation. Development imports without
a setup marker retain their existing model resolution. Agent instructions,
tool schemas and tool actions are unchanged.

## Verified dependency inventory

| Source | Direct dependencies |
| --- | --- |
| GUI and workers | PySide6-Essentials (QtCore, QtGui, QtWidgets) |
| LLM client/manager/setup | requests |
| Speech | faster-whisper, CTranslate2, av, numpy, sounddevice, torch, silero-vad |
| Semantic router | sentence-transformers, transformers, torch |
| TTS | pyttsx3, pywin32/pythoncom, Windows SAPI |
| Windows apps | pywin32 |
| System tools | psutil, WMI, pycaw (COM via comtypes) |
| Clipboard/input/screenshots | pyperclip, PyAutoGUI and its Pillow/Windows helpers |
| Build only | PyInstaller, pyinstaller-hooks-contrib |

`packaging/requirements-build.txt` pins the selected build baseline, based on
actual imports rather than the handoff inventory. `requirements-lock.txt`, when
present, records the fully resolved clean environment. The older root
`requirements.txt` remains the development list. External assets and hashes are
in `packaging/assets.json`; revisions never resolve from an unpinned `main` at
first run. Runtime ZIP SHA-256 comes from GitHub release metadata. Model LFS
SHA-256 / small-file Git blob SHA-1 hashes come from Hugging Face metadata.

## Build

Use Windows x64 and CPython 3.10 x64. PowerShell from the repository root:

```powershell
.\packaging\build.ps1
# Or keep downloaded assets beside the EXE for copying between devices:
.\packaging\build.ps1 -PortableData
# Select an installed CPython if the default is another version:
.\packaging\build.ps1 -Python 'C:\path\to\Python310\python.exe'
```

The script creates `.build-venv`, installs pinned libraries, checks dependency
consistency, runs packaging unit tests, freezes the app, and produces
`release/VoxMate-Windows-x64.zip` plus its SHA-256 and resolved library list.
`-SkipInstall` reuses the prepared build environment. A build can be large
because PyTorch, Qt, speech libraries and native DLLs are included. Do not build
from a general-purpose Python environment containing unrelated ML frameworks.

For a runtime import check, run `VoxMate.exe --self-test`. Results are written to
the data folder's `logs/self-test.json`. This loads bundled Silero VAD and native
imports without generating tool calls or using the microphone. Dependencies may
also populate their normal temporary caches. It does not validate the language
model or user audio.

For the `-PortableData` build, `python packaging/verify_build.py` runs that
frozen self-test with networking disabled in the model libraries and checks the
starter ZIP contents. Run this with normal Windows access: the sandbox blocks
WMI imports. It writes `release/VALIDATION.json`, which explicitly distinguishes
bundle checks from full model/inference and clean-machine validation.

## Storage and repair

Default writable storage is `%LOCALAPPDATA%\VoxMate`. An empty `portable.flag`
beside the EXE selects `<app>/data`. `VOXMATE_DATA_DIR` overrides both. No paths
in the setup marker depend on a developer's machine or a drive letter. Copy the
entire prepared portable directory to reuse models offline on another Windows
x64 device. Portable mode needs write permission in that directory.

Run `VoxMate.exe --setup` to revalidate every download and repair files. Valid
completed files are reused; interrupted `.part` files are discarded. A changed
manifest or a missing/truncated asset automatically reopens setup. Normal
launch uses sizes rather than rehashing ~2 GB on every start. The wizard can
cancel during downloads/hash checks/extraction; a network read may take up to
30 seconds to return. Setup errors never commit a new success marker.

An application lock prevents two instances from editing the same data folder.
The configured server uses a private loopback port shared with the LLM client,
does not attach to unrelated servers, logs to the data folder, and is stopped
on exit. Closing during model startup requests cancellation. Abrupt power loss
or forced process termination still requires manual recovery/testing.

## External components and licenses

| Asset | Version/source | License |
| --- | --- | --- |
| llama.cpp CPU Windows x64 | pinned b12473 official GitHub ZIP | MIT |
| Qwen3 1.7B Q8_0 | pinned Qwen/Qwen3-1.7B-GGUF | Apache-2.0 |
| Whisper base | pinned Systran/faster-whisper-base | MIT |
| MiniLM | pinned sentence-transformers/all-MiniLM-L6-v2 | Apache-2.0 |
| Silero VAD | model data included in silero-vad Python package | MIT |
| Qt/PySide6 | shared libraries in the distribution | LGPL/GPL/commercial options |

Windows-provided PowerShell, Explorer, desktop APIs, audio services and SAPI
remain platform prerequisites. Browser applications and monitor brightness
support depend on the target device and are not installed by the wizard.

The runtime and large models are downloaded directly by the user rather than
included in the initial ZIP. Model cards/license files available in each
upstream repository are retained with model downloads. Installed library
metadata/license texts are collected by the build. Before public distribution,
review all third-party notices and Qt obligations, choose a license for VoxMate
(this checkout has no project LICENSE), and sign the release if desired. This
packaging work is not a legal clearance of redistribution rights.

Reference sources:
- https://pyinstaller.org/en/stable/usage.html
- https://github.com/ggml-org/llama.cpp/releases/tag/b12473
- https://huggingface.co/Qwen/Qwen3-1.7B-GGUF
- https://huggingface.co/Systran/faster-whisper-base
- https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2
- https://doc.qt.io/qtforpython-6/licenses.html

## Clean-machine release checklist (requires another account/VM/PC)

Local validation on 2026-11-17: the isolated environment's dependency check,
12 packaging/wizard tests, source and frozen native imports, a bundled Silero
CPU inference check, and starter ZIP structure passed. The starter ZIP is about
300 MiB; the extracted application is about 0.82 GiB before model downloads.
Full model downloading/inference and a second clean Windows device have not
been exercised in this session. See `release/VALIDATION.json` for artifact hash
and the explicit test boundaries.

- Extract ZIP on Windows x64 with no Python, llama.cpp or model caches; test
  paths with spaces/non-ASCII characters and a standard non-admin account.
- Confirm consent is required before network activity; cancel/retry, disconnect
  mid-download, simulate insufficient space, and repair a damaged model/DLL.
- Complete first-run setup and confirm the model becomes ready. Check logs.
- Disable networking; restart, submit a harmless time/date text request, then
  test speech recognition and TTS. Confirm no model download is attempted.
- Check Windows microphone permission denial, no microphone, and installed
  SAPI voice availability. Hardware brightness support is device-dependent.
- Run a different llama-server on 8082; verify it is neither reused nor killed.
- Exit during startup, idle and a voice request; confirm owned server exits.
- Copy an already prepared portable folder to a second machine while offline.
- Test read-only app folder with default per-user data; portable data mode
  intentionally requires a writable folder.
- Check antivirus/SmartScreen behavior, updates with changed manifest, repair,
  and removal (delete portable folder; per-user data can be removed separately).

Unit tests and a build/import smoke check do not establish clean-machine,
microphone, GPU, all desktop-tool or all-Windows-version compatibility.
