VoxMate for Windows x64

1. Extract the ENTIRE VoxMate folder to a writable location.
2. Double-click VoxMate.exe. No Python or pip installation is needed.
3. In the setup wizard, approve the runtime/model downloads (about 2 GiB).
4. Select Launch VoxMate, then wait for the local model to load.

Internet is required for first setup. Local assistant/voice processing then uses
the prepared models offline; web searches and page fetching still need internet.
CPU inference is included. CUDA and GPU drivers are not required.

Data: %LOCALAPPDATA%\VoxMate by default.
For a self-contained folder/USB, create an empty portable.flag beside VoxMate.exe
BEFORE first launch. Data is then stored in the adjacent data folder. That folder
must be writable. Copy it with the app to reuse downloads on another Windows PC.
VOXMATE_DATA_DIR can override the data location with an absolute directory.

Repair/revalidate: run VoxMate.exe --setup (exit the tray app first).
Logs: data directory\logs. No administrator rights are requested.
If native libraries fail to load, install Microsoft's Visual C++ 2015-2022 x64
Redistributable: https://aka.ms/vs/17/release/vc_redist.x64.exe
Enable Windows Settings > Privacy & security > Microphone > desktop app access.
Windows speech output uses installed SAPI voices. Brightness support varies.

Closing the window hides it in the tray. Use Exit VoxMate in the tray menu to quit.
The app starts and stops its own local llama-server on a private loopback port.
Do not copy only VoxMate.exe: keep the _internal directory with it.

File-management update:
Use a named location (Documents, Downloads, Desktop) or a full path. A bare
filename never defaults to the app folder. Unspecified searches cover standard
user folders; specify another folder/drive to search elsewhere. Existing text
requires explicit overwrite/append; deletion uses Recycle Bin by default.
For updates, exit VoxMate from its tray, extract the new build to a NEW folder,
and copy your existing data folder into it. Keep the previous folder until the
new version works. Models do not need downloading again when data is preserved.

This is an unsigned development distribution. Validate on a clean Windows PC
before release. Windows ARM/macOS/Linux are not supported by this build.
