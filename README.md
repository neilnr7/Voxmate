# VoxMate

VoxMate is a local-first AI desktop assistant for Windows. Type or speak a
request to chat, control apps and system settings, automate desktop input, or
work with files. It runs speech recognition, model inference, and speech
output on your PC after setup.

**[🌐 VoxMate website and downloads](https://getvoxmate.pages.dev/)**

## What VoxMate can do

| Feature | What it supports | Try saying or typing |
| --- | --- | --- |
| Chat and voice | Send a typed or spoken request and receive a reply in chat and through a Windows voice. | “Explain what a VPN does in simple terms.” |
| App control | Open or close apps, switch to a running app, and list running apps. | “Open Notepad.” |
| Browser and web | Open a URL, run a Google search, retrieve webpage text, or go back in the browser. | “Search the web for Windows keyboard shortcuts.” |
| System controls | Check the time, date, and battery status. Change volume, mute audio, or adjust brightness on supported displays. | “Set the volume to 30 percent.” |
| Keyboard, mouse, and clipboard | Type into the active app, press keys or shortcuts, click screen coordinates, scroll, and read, write, or clear the clipboard. | “Open Notepad, then type Hello from VoxMate.” |
| Screenshots | Capture the current screen and save an image to your Screenshots folder under Pictures. | “Take a screenshot.” |
| Files and folders | List and search by filename, view metadata, create files and folders, read or edit text, and copy, move, rename, or delete items. | “Find report.pdf in Downloads.” |

For file requests, use a Windows location such as `Documents/notes.txt` or a
full path. VoxMate asks for clarification before acting on ambiguous matches,
protects existing files from accidental overwrites, and uses the Recycle Bin
by default. It can find PDFs, Word documents, and spreadsheets by name. Content
reading supports plain-text files.

## 🪟 Portable Windows build

VoxMate ships as a portable Windows x64 release. Python and all dependencies are bundled, so you don't need Python or pip.

### 📥 Install

1. Open the [download page](https://getvoxmate.pages.dev/#download) on a Windows x64 PC and select **Download for Windows**.
2. Extract the **entire** ZIP to a writable folder. Keep `VoxMate.exe` and the `_internal` folder together.
3. Run `VoxMate.exe`. In the first-run setup wizard, approve the local runtime and model downloads (about 2 GiB).
4. Select **Launch VoxMate** and wait for the local model to load. Then type a request or use the 🎤 microphone button.

> 🎙️ **Voice input:** allow desktop apps to use the microphone in **Windows Settings → Privacy & security → Microphone**.

Press **Shift + .** (period) to start listening from anywhere in Windows.
Closing the window hides VoxMate in the system tray. Choose **Exit VoxMate**
from the tray menu to quit.

### 📶 Internet and offline use

| Feature | Needs internet? |
| --- | --- |
| First-time setup (runtime and model downloads) | ✅ Yes, once |
| Local chat and voice processing | ❌ No, works offline after setup |
| Web search and webpage retrieval | ✅ Yes |

## Architecture

The PySide6 desktop app accepts text and microphone input. Faster-Whisper
transcribes speech locally, and Qwen3-1.7B Q8_0 runs through llama.cpp on your
PC. The Python agent narrows the list of available tools using command rules
and local semantic matching, then calls the selected tools through a
registry. For multi-step requests, the agent can use the result of one
action to decide what to do next. Windows SAPI reads the final reply aloud.

## 🔨 Build the portable release

**Requirements:** CPython 3.10 x64 on Windows.

Run from the repository root:

```powershell
.\packaging\build.ps1 -PortableData
```

The build produces `release/VoxMate-Windows-x64.zip`. Share that file; users extract the whole folder and launch `VoxMate.exe`.

📦 For storage modes, dependency inventory, repair, licensing and release validation, see the [packaging guide](packaging/PACKAGING.md).

## Development

VoxMate is being developed incrementally by a 4-member team.

With the build environment set up, run the test suite from the repository root.

```powershell
.\.build-venv\Scripts\python.exe -m unittest discover -s tests
```
