# VoxMate

VoxMate is a local-first AI desktop assistant for Windows.

## 🪟 Portable Windows build

**[🌐 VoxMate website and downloads](https://getvoxmate.pages.dev/)**

VoxMate ships as a portable Windows x64 release. Python and all dependencies are bundled, so you don't need Python or pip.

### 📥 Install

1. Open the [download page](https://getvoxmate.pages.dev/#download) on a Windows x64 PC and select **Download for Windows**.
2. Extract the **entire** ZIP to a writable folder. Keep `VoxMate.exe` and the `_internal` folder together.
3. Run `VoxMate.exe`. In the first-run setup wizard, approve the local runtime and model downloads (about 2 GiB).
4. Select **Launch VoxMate** and wait for the local model to load. Then type a request or use the 🎤 microphone button.

> 🎙️ **Voice input:** allow desktop apps to use the microphone in **Windows Settings → Privacy & security → Microphone**.

### 📶 Internet and offline use

| Feature | Needs internet? |
| --- | --- |
| First-time setup (runtime and model downloads) | ✅ Yes, once |
| Local chat and voice processing | ❌ No, works offline after setup |
| Web search and webpage retrieval | ✅ Yes |

## 🔨 Build the portable release

**Requirements:** CPython 3.10 x64 on Windows.

Run from the repository root:

```powershell
.\packaging\build.ps1 -PortableData
```

The build produces `release/VoxMate-Windows-x64.zip`. Share that file; users extract the whole folder and launch `VoxMate.exe`.

📦 For storage modes, dependency inventory, repair, licensing and release validation, see the [packaging guide](packaging/PACKAGING.md).

## Architecture

### File management

File tools honor full paths and Windows user locations such as
`Documents/notes.txt`, `Downloads`, and `Desktop/work`. Known folders use
Windows' actual locations, including OneDrive redirection. Bare relative paths
never default to the application folder. For a new file with no location,
VoxMate should ask where to save it.

Search without a location covers Desktop, Documents, Downloads, Pictures,
Music and Videos. Specify a drive or another folder to search elsewhere.
Search supports exact names, fragments and glob patterns (`*.pdf`), with time,
entry and result limits. Results report their scope, excluded entries and
whether the scan was partial. The agent stops before further actions when
matches are ambiguous or the scan is incomplete.

Existing file contents require explicit `overwrite=True` for replacement;
`append=True` adds text. Copy/move/rename reject collisions instead of merging
or replacing data. Text reading is paginated and supports BOM-marked UTF-16/32
and explicit encodings; it does not parse PDF, Word or Excel documents.
Deletion defaults to Recycle Bin using Send2Trash; permanent removal and
nonempty-folder removal require their explicit tool flags. User/drive roots
are protected, and symbolic links/junctions are not traversed. Online cloud
files may require Windows to hydrate/download them.

Examples: “Find report.pdf in Downloads”, “Create notes.txt in Documents with
the text hello”, “Append this sentence to Documents/notes.txt”, and “Move
Downloads/report.pdf to D:\\Reports”. Automatic prompt-to-tool decisions still
depend on the local model; test new workflows on disposable files first.

Run file tests with `.\.build-venv\Scripts\python.exe -m unittest discover -s tests -p 'test_files*.py'`.

User
↓
Local LLM
↓
Agent
↓
Tool Registry
↓
Python Tools
↓
Windows / Browser / Files

## Current LLM

Qwen3-1.7B Q8_0 running through llama.cpp.

## Development

VoxMate is being developed incrementally by a 4-member team.
