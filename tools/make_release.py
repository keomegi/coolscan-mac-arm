#!/usr/bin/env python3
"""Makes the update package of a release: what Settings, Updates downloads.

    python3 tools/make_release.py          writes dist/Coolscan-<version>.tar.gz and its .sha256

The version is the one in coolscan_app/version.py. The package holds exactly what is committed in
git (HEAD), so nothing local gets in, plus RELEASE.json: the list of its files with their checksums.
Then publish the release with both files attached; the last lines printed say how.
"""
import subprocess
import sys
import tarfile
import tempfile
import io
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from coolscan_app.updating import build_release  # noqa: E402


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def main():
    try:
        dirty = git("status", "--porcelain", "--untracked-files=no").decode().strip()
        archive = git("archive", "--format=tar", "HEAD")
    except (OSError, subprocess.CalledProcessError) as e:
        sys.exit(f"This needs the git checkout of Coolscan ({e}).")
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(tmp, filter="data")
        files = [str(p.relative_to(tmp)) for p in Path(tmp).rglob("*") if p.is_file() and ".github" not in p.parts]
        package, checksum, version = build_release(tmp, files, ROOT / "dist")
    if dirty:
        print("Note: there are changes that are not committed. They are NOT in the package.\n")
    print(f"Made {package.relative_to(ROOT)} and {checksum.relative_to(ROOT)} (version {version}, {len(files)} files).")
    print("Publish it, after pushing main (the notes are what people read before they update):\n")
    print(f"  gh release create v{version} {package.relative_to(ROOT)} {checksum.relative_to(ROOT)} "
          f"--title \"Coolscan {version}\" --notes \"What is new…\"")


if __name__ == "__main__":
    main()
