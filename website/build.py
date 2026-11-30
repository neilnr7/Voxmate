"""Build a dependency-free static site with an actual local or external ZIP URL."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
DEFAULT_ZIP = ROOT.parent / "release" / "VoxMate-Windows-x64-file-management-2026-11-24.zip"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=DEFAULT_ZIP)
    parser.add_argument("--download-url", help="HTTPS URL of the same ZIP on a release/file host. Omits the ZIP from the site output.")
    parser.add_argument("--date", default="2026-11-24", help="Release date, YYYY-MM-DD")
    parser.add_argument("--label", default="File management update")
    args = parser.parse_args()
    archive = args.archive.resolve()
    if not archive.is_file() or archive.suffix.lower() != ".zip":
        parser.error(f"The release ZIP does not exist: {archive}")
    if args.download_url:
        parsed = urlparse(args.download_url)
        if parsed.scheme != "https" or not parsed.netloc:
            parser.error("--download-url must be an absolute HTTPS URL")
    from datetime import date
    try:
        date.fromisoformat(args.date)
    except ValueError:
        parser.error("--date must be YYYY-MM-DD")
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    for name in ("index.html", "styles.css", "app.js"):
        shutil.copy2(ROOT / name, output / name)
    shutil.copytree(ROOT / "assets", output / "assets", dirs_exist_ok=True)
    destination = output / "downloads" / archive.name
    digest = hashlib.sha256()
    with archive.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    if args.download_url:
        # Remove only previously staged release ZIPs directly in our generated folder.
        download_folder = output / "downloads"
        if download_folder.exists():
            for old in download_folder.glob("*.zip"):
                if old.resolve().parent != download_folder.resolve():
                    raise RuntimeError("Unexpected download path")
                old.unlink()
        download_url = args.download_url
    else:
        destination.parent.mkdir(exist_ok=True)
        if not destination.exists() or destination.stat().st_size != archive.stat().st_size or destination.stat().st_mtime_ns != archive.stat().st_mtime_ns:
            shutil.copy2(archive, destination)
        download_url = "downloads/" + archive.name
    release = {"label": args.label, "date": args.date, "filename": archive.name,
               "bytes": archive.stat().st_size, "sha256": digest.hexdigest(), "downloadUrl": download_url}
    metadata = json.dumps(release, indent=2) + "\n"
    (output / "release.json").write_text(metadata, encoding="utf-8")
    # Also update all direct links for no-JavaScript browsing and external hosting.
    from html import escape
    html = (output / "index.html").read_text(encoding="utf-8")
    html = html.replace("downloads/VoxMate-Windows-x64-file-management-2026-11-24.zip", escape(download_url, quote=True))
    html = html.replace("be76fb0b2f4ca03b1497698410d51ab6bf68f99090d4fdb7fdd6684e0a4b275b", release["sha256"])
    html = html.replace("300.3 MiB ZIP", f"{release['bytes'] / 1024 / 1024:.1f} MiB ZIP")
    (output / "index.html").write_text(html, encoding="utf-8")
    (output / "SHA256SUMS.txt").write_text(f"{release['sha256']}  {archive.name}\n", encoding="utf-8")
    print(f"Built {output}")
    print(f"Download: {download_url}")
    print(f"ZIP: {release['bytes']:,} bytes; SHA-256 {release['sha256']}")


if __name__ == "__main__":
    main()
