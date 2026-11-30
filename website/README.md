# VoxMate download website

Source: `D:\VOXMATE\website`. This is a standalone static site; it does not
modify, start, or connect to the desktop assistant. No framework, npm install,
analytics, account, or backend is needed. The site is local only and has not
been deployed.

## Preview with a working download

From `D:\VOXMATE`:

```powershell
python website/build.py
python website/serve.py
```

Open http://127.0.0.1:4173. The build copies the actual release ZIP into
`website/dist/downloads` and calculates the download size and SHA-256 from it.
Download buttons perform a real browser download; they do not simulate one.
Press Ctrl+C to stop the preview.

## Files

- `index.html`: page content, features, setup, FAQ and direct download links.
- `styles.css`: responsive dark/blue design and reduced-motion styles.
- `app.js`: interactive command examples, clipboard controls, mobile navigation,
  release metadata and platform advice. Download links/FAQ work without JS.
- `assets/favicon.svg`: code-native waveform brand mark.
- `build.py`: generates `dist`, stages the ZIP or uses an external HTTPS URL,
  and generates `release.json` / `SHA256SUMS.txt`.
- `serve.py`: local HTTP preview with download headers. Not a production server.

The hero is explicitly labeled an interface illustration, not a screenshot.
No real-user data or fabricated testimonials are used. Real application and
setup-wizard screenshots can replace the illustration later; images are not
required for this version.

## Later deployment

Upload the contents of `website/dist` to a static host that accepts the files.
The ZIP is about 300 MiB; a provider may impose a smaller per-file limit.
Before selecting a host, verify its current limits. For a host that cannot
serve the ZIP, upload the *same ZIP* to a release/file host first, then build:

```powershell
python website/build.py --download-url 'https://YOUR-RELEASE-HOST/actual-release.zip'
```

That generates a small static site without the ZIP, and both the HTML and JS
download links use the supplied URL. No hosting account, release upload,
public website, or publication was created by this task. A GitHub issues link
uses the project's verified Git remote: https://github.com/neilnr7/Voxmate.

For a future release, pass `--archive`, `--date` and `--label`. Review the
hardcoded release-notes copy in `index.html` as well. Rebuild after source edits.
Never include the desktop application's `data` folder in the website: users
should provision their own models through the first-run wizard.
