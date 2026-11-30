"""Updates (Settings, Updates): a newer release from the app's page on GitHub, put in over this copy.

What it does, in order: asks GitHub for the latest release, downloads its package and its checksum,
compares them, unpacks into .updates/ in the app folder, copies every file it is about to replace
into .updates/backup-…, puts the new files in, installs what requirements.txt asks for if that file
changed, and builds Coolscan.app again if anything in mac/ changed. "Go back" undoes the last update
from that backup.

What it never touches: anything that is not a file of a release. Pictures, rolls and settings are
not in the app folder at all; .venv, logs, Tests and files you added yourself (test mode) are
not in a release, so they stay. The learned models in models/ are in a release, and are only replaced
when you have not changed them.

A copy made with git clone is updated by git instead (fetch, then a fast-forward to the release's
tag): git refuses, and changes nothing, when the copy has commits or changes of its own in the way.
"""

import hashlib
import io
import json
import os
import plistlib
import shutil
import ssl
import subprocess
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from .version import VERSION

REPO = "keomegi/coolscan-mac-arm"
API = f"https://api.github.com/repos/{REPO}"
DOWNLOADS = f"https://github.com/{REPO}/releases/download/"
PAGE = f"https://github.com/{REPO}/releases"
MANIFEST = "RELEASE.json"       # in a release package: its version and every file with its checksum
WORK = ".updates"               # in the app folder: the download while it is checked, and the backups
NEVER = {".git", ".venv", WORK, "logs", "Tests", "previous"}   # a package that holds any of these is refused
KEPT_IF_CHANGED = ("models/",)  # what the app learns into: replaced only when it is still as the last release left it
BACKUPS_KEPT = 3
QUIET_HOURS = 12                # the question asked at start is not asked again sooner than this
BIGGEST = 300 * 1024 * 1024     # a package larger than this is refused


class UpdateError(Exception):
    """Something went wrong, said in plain words."""


def version_tuple(text):
    """"v1.10.2" -> (1, 10, 2); anything that is not numbers counts as 0."""
    out = []
    for part in str(text).strip().lstrip("vV").split("."):
        digits = "".join(c for c in part if c.isdigit())
        out.append(int(digits) if digits else 0)
    return tuple(out + [0] * (3 - len(out)))


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _safe(rel):
    """A path inside a package is plain: relative, no "..", and not in a folder an update must never touch."""
    parts = Path(rel).parts
    return bool(parts) and not Path(rel).is_absolute() and ".." not in parts and parts[0] not in NEVER and "\\" not in rel


# ---------------------------------------------------------------- making a release package (tools/make_release.py)
def build_release(source, files, out_dir):
    """Packs the listed files of the folder `source` as Coolscan-<version>.tar.gz with RELEASE.json inside,
    and writes the checksum next to it. Returns (package, checksum file, version)."""
    source, out_dir = Path(source), Path(out_dir)
    scope = {}
    exec((source / "coolscan_app" / "version.py").read_text(encoding="utf-8"), scope)   # noqa: S102 (our own file)
    version = scope["VERSION"]
    files = sorted(f for f in files if f != MANIFEST and (source / f).is_file())
    bad = [f for f in files if not _safe(f)]
    if bad:
        raise UpdateError("These do not belong in a release: " + ", ".join(bad[:5]))
    manifest = {"version": version, "files": {f: sha256_of(source / f) for f in files}}
    out_dir.mkdir(parents=True, exist_ok=True)
    package = out_dir / f"Coolscan-{version}.tar.gz"
    top = f"Coolscan-{version}"
    with tarfile.open(package, "w:gz") as tar:
        data = json.dumps(manifest, indent=1, sort_keys=True).encode()
        info = tarfile.TarInfo(f"{top}/{MANIFEST}")
        info.size, info.mtime, info.mode = len(data), int(time.time()), 0o644
        tar.addfile(info, io.BytesIO(data))
        for f in files:
            tar.add(source / f, arcname=f"{top}/{f}", recursive=False)
    checksum = out_dir / (package.name + ".sha256")
    checksum.write_text(f"{sha256_of(package)}  {package.name}\n", encoding="utf-8")
    return package, checksum, version


# ---------------------------------------------------------------- the updater
class Updater:
    def __init__(self, root=None, source=None, version=VERSION):
        self.root = Path(root) if root else Path(__file__).resolve().parent.parent
        source = source if source is not None else os.environ.get("COOLSCAN_UPDATE_SOURCE", "")
        self.off = source == "off"
        # another source is only for the checks (a pretend release served from this computer)
        self.api = (source.rstrip("/") if source and not self.off else API)
        self.downloads = self.api + "/" if self.api != API else DOWNLOADS
        self.version = version
        self.lock = threading.Lock()
        self.latest = None      # {"version", "notes", "page", "package", "checksum"} once looked up
        self.checked = None     # when (time.time())
        self.error = ""
        self.working = ""       # what an update or a step back is doing right now
        self.message = ""       # how the last one ended
        self.pip_command = None      # the checks put their own in
        self.build_command = None

    # -- what the page shows
    def is_git(self):
        return (self.root / ".git").exists()

    def on_disk(self):
        """The version of the files in the folder (after an update, newer than the one that is running)."""
        try:
            scope = {}
            exec((self.root / "coolscan_app" / "version.py").read_text(encoding="utf-8"), scope)   # noqa: S102
            return str(scope["VERSION"])
        except Exception:  # noqa: BLE001
            return self.version

    def last_backup(self):
        folder = self.root / WORK
        try:
            found = sorted(p for p in folder.iterdir() if p.name.startswith("backup-") and (p / "backup.json").is_file())
        except OSError:
            return None
        return found[-1] if found else None

    def state(self):
        disk = self.on_disk()
        back = None if self.is_git() else self.last_backup()
        info = None
        if back is not None:
            try:
                info = json.loads((back / "backup.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                info = None
        latest = self.latest
        return {
            "version": self.version, "on_disk": disk, "restart": disk != self.version,
            "git": self.is_git(), "off": self.off,
            "latest": latest, "newer": bool(latest and version_tuple(latest["version"]) > version_tuple(disk)),
            "checked": self.checked, "error": self.error, "working": self.working, "message": self.message,
            "back": {"version": info.get("from"), "to": info.get("to")} if info else None,
            "page": PAGE,
        }

    # -- the network
    def _allowed(self, url):
        return url == self.api + "/releases/latest" or url.startswith(self.downloads)

    def fetch(self, url, limit=BIGGEST):
        """The bytes at url, over https with the server checked. A Python from python.org has no root
        certificates until its "Install Certificates.command" has run: then certifi is used if it is
        installed, else the Mac's own curl, which uses the Mac's certificates. Never unchecked."""
        if not self._allowed(url):
            raise UpdateError("The update points somewhere other than Coolscan's page on GitHub. Nothing was downloaded.")
        req = urllib.request.Request(url, headers={"User-Agent": "Coolscan-updater", "Accept": "application/vnd.github+json, */*"})

        def read(context=None):
            with urllib.request.urlopen(req, timeout=30, context=context) as r:   # noqa: S310 (the url is checked above)
                data = r.read(limit + 1)
            if len(data) > limit:
                raise UpdateError("The download is far larger than a Coolscan update should be. Nothing was changed.")
            return data
        try:
            return read()
        except urllib.error.HTTPError as e:
            raise self._http_words(e) from e
        except urllib.error.URLError as e:
            if not isinstance(e.reason, ssl.SSLError):
                raise UpdateError(f"GitHub could not be reached ({e.reason}). Is this Mac online?") from e
        except (OSError, ValueError) as e:
            raise UpdateError(f"GitHub could not be reached ({e}).") from e
        try:
            import certifi
        except ImportError:
            certifi = None
        if certifi is not None:
            try:
                return read(ssl.create_default_context(cafile=certifi.where()))
            except urllib.error.HTTPError as e:
                raise self._http_words(e) from e
            except (OSError, ValueError) as e:
                raise UpdateError(f"GitHub could not be reached ({e}).") from e
        curl = "/usr/bin/curl"
        if not Path(curl).exists():
            raise UpdateError("This Python has no certificates to check GitHub with. Run \"Install Certificates.command\" "
                              "from the Python folder in Applications, then try again.")
        proto = "=https" if url.startswith("https://") else "=http,https"
        run = subprocess.run([curl, "-sSL", "--fail", "--proto", proto, "--proto-redir", proto, "--max-time", "600",
                              "--max-filesize", str(limit), "-H", "User-Agent: Coolscan-updater",
                              "-H", "Accept: application/vnd.github+json, */*", url], capture_output=True, timeout=660)
        if run.returncode != 0:
            words = run.stderr.decode("utf-8", "replace").strip() or f"curl ended with {run.returncode}"
            if "404" in words:
                raise UpdateError("No release has been published yet.")
            raise UpdateError(f"GitHub could not be reached ({words}).")
        return run.stdout

    @staticmethod
    def _http_words(e):
        if e.code == 404:
            return UpdateError("No release has been published yet.")
        if e.code in (403, 429):
            return UpdateError("GitHub is not answering this Mac just now (too many questions in an hour). Try again later.")
        return UpdateError(f"GitHub answered with an error ({e.code}).")

    # -- looking for a newer version
    def check(self):
        """Asks GitHub for the latest release. Returns state()."""
        if self.off:
            return self.state()
        try:
            data = json.loads(self.fetch(self.api + "/releases/latest", limit=4 * 1024 * 1024))
            version = str(data.get("tag_name") or "").lstrip("vV")
            if not version or version_tuple(version) == (0, 0, 0):
                raise UpdateError("The latest release on GitHub has no version number.")
            assets = {a.get("name", ""): a.get("browser_download_url", "") for a in data.get("assets") or [] if isinstance(a, dict)}
            package = next((n for n in sorted(assets) if n.startswith("Coolscan-") and n.endswith(".tar.gz")), "")
            self.latest = {"version": version, "notes": str(data.get("body") or "").strip()[:20000],
                           "name": str(data.get("name") or ""), "page": str(data.get("html_url") or PAGE),
                           "package": assets.get(package, ""), "checksum": assets.get(package + ".sha256", "") if package else ""}
            self.error = ""
        except UpdateError as e:
            self.error = str(e)
        except (ValueError, AttributeError, TypeError):
            self.error = "GitHub's answer could not be read."
        self.checked = time.time()
        return self.state()

    def check_quietly(self):
        """At start, in the background, and at most once in 12 hours (the last answer is kept in a small
        file in the home folder and used until then). Offline, or any other failure: nothing is said."""
        def run():
            kept = Path.home() / ".coolscan-update-check.json"
            try:
                data = json.loads(kept.read_text(encoding="utf-8"))
                if 0 <= time.time() - float(data["at"]) < QUIET_HOURS * 3600 and data.get("source") == self.api:
                    latest = data["latest"]
                    if latest is None or isinstance(latest.get("version"), str):
                        self.latest, self.checked = latest, float(data["at"])
                        return
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                pass
            self.check()
            failed, self.error = bool(self.error), ""
            if not failed:
                try:
                    kept.write_text(json.dumps({"at": self.checked, "source": self.api, "latest": self.latest}), encoding="utf-8")
                except OSError:
                    pass
        if not self.off:
            threading.Thread(target=run, daemon=True).start()

    # -- updating
    def start(self, what):
        """Runs "install" or "back" in the background; the page follows state()["working"]."""
        with self.lock:
            if self.working:
                return {"ok": False, "error": "An update is already running."}
            self.working, self.message, self.error = "starting…", "", ""

        def run():
            try:
                self.message = self.install() if what == "install" else self.roll_back()
            except UpdateError as e:
                self.error = str(e)
            except Exception as e:  # noqa: BLE001
                self.error = f"The update stopped on something unexpected ({type(e).__name__}: {e}). Nothing else was changed."
            finally:
                self.working = ""
        threading.Thread(target=run, daemon=True).start()
        return {"ok": True}

    def install(self):
        if self.is_git():
            return self.install_with_git()
        if not os.access(self.root, os.W_OK):
            raise UpdateError(f"The app folder cannot be written to ({self.root}).")
        self.working = "asking GitHub…"
        self.check()
        if self.error:
            raise UpdateError(self.error)
        latest, old = self.latest, self.on_disk()
        if version_tuple(latest["version"]) <= version_tuple(old):
            return f"Version {old} is the newest. Nothing to do."
        if not latest["package"] or not latest["checksum"]:
            raise UpdateError(f"Version {latest['version']} has no update package on GitHub, so it cannot be put in from here. "
                              "Download it from the releases page instead.")
        work = self.root / WORK
        new = work / "new"
        shutil.rmtree(new, ignore_errors=True)
        new.mkdir(parents=True)
        try:
            self.working = f"downloading version {latest['version']}…"
            package = self.fetch(latest["package"])
            listed = self.fetch(latest["checksum"], limit=4096).decode("ascii", "replace").split()
            if not listed or hashlib.sha256(package).hexdigest() != listed[0].lower():
                raise UpdateError("The download does not match its checksum, so it was thrown away. Nothing was changed. Try again.")
            self.working = "checking the download…"
            manifest = self._unpack(package, new, latest["version"])
            del package
            old_manifest = self._old_manifest()
            plan = self._plan(new, manifest, old_manifest)
            backup = work / f"backup-{time.strftime('%Y%m%d-%H%M%S')}-{old}"
            self.working = "keeping a copy of this version…"
            self._back_up(backup, plan, old, latest["version"])
            self.working = "putting the new files in…"
            try:
                self._apply(new, backup, plan)
                notes = self._after(plan)
            except Exception:
                self._restore(backup)
                shutil.rmtree(backup, ignore_errors=True)
                raise
        finally:
            shutil.rmtree(new, ignore_errors=True)
        self._prune(work)
        kept = f" {len(plan['kept'])} learned file(s) of yours were kept." if plan["kept"] else ""
        return (f"Version {latest['version']} is in.{kept} " + " ".join(notes)).strip()

    # -- a copy made with git clone: git moves it to the release's tag, and only straight forward
    def _git(self, *args, timeout=300):
        try:
            return subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise UpdateError(f"git could not be run ({e}). Update this copy yourself:  git pull") from e

    def install_with_git(self):
        self.working = "asking GitHub…"
        self.check()
        if self.error:
            raise UpdateError(self.error)
        latest, old = self.latest, self.on_disk()
        if version_tuple(latest["version"]) <= version_tuple(old):
            return f"Version {old} is the newest. Nothing to do."
        tag = "v" + latest["version"]
        before = self._git("rev-parse", "HEAD").stdout.strip()
        if not before:
            raise UpdateError("git could not read this copy. Update it yourself:  git pull")
        self.working = f"fetching version {latest['version']} with git…"
        if self._git("fetch", "--quiet", "--tags", "origin").returncode != 0 or self._git("rev-parse", "--verify", "--quiet", tag + "^{commit}").returncode != 0:
            raise UpdateError(f"git could not fetch version {latest['version']}. Update this copy yourself:  git pull")
        self.working = "putting the new files in…"
        # --ff-only: only straight forward. With commits of your own, or changes of your own in a file the
        # release changes, git refuses and changes nothing.
        if self._git("merge", "--ff-only", "--quiet", tag).returncode != 0:
            raise UpdateError(f"git would not move this copy to version {latest['version']}: it has commits or changes of its own in "
                              "the way. Nothing was changed. Update it yourself with git.")
        changed = self._git("diff", "--name-only", before, "HEAD").stdout.split("\n")
        try:
            notes = self._after({"replace": [c for c in changed if c], "add": [], "remove": []})
        except UpdateError:
            self._git("reset", "--keep", "--quiet", before)   # --keep: back to where it was, your own changes left alone
            raise
        if version_tuple(self.on_disk()) < version_tuple(latest["version"]):
            return f"This copy already holds everything in version {latest['version']}. Nothing to do."
        return (f"Version {latest['version']} is in (with git). " + " ".join(notes)).strip()

    def _old_manifest(self):
        try:
            data = json.loads((self.root / MANIFEST).read_text(encoding="utf-8"))
            return {str(k): str(v) for k, v in data["files"].items()}
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            return {}

    def _unpack(self, package, new, version):
        """Unpacks into `new` and checks every file against the list inside. Returns the list {file: checksum}."""
        try:
            with tarfile.open(fileobj=io.BytesIO(package), mode="r:gz") as tar:
                members = tar.getmembers()
                tops = {m.name.split("/", 1)[0] for m in members}
                strip = (tops.pop() + "/") if len(tops) == 1 and not any(m.name == MANIFEST for m in members) else ""
                for m in members:
                    rel = m.name[len(strip):] if m.name.startswith(strip) else ""
                    if m.isdir():
                        continue
                    if not m.isfile() or not _safe(rel):
                        raise UpdateError(f"The update holds something that does not belong in it ({m.name}). Nothing was changed.")
                    m.name = rel
                    tar.extract(m, new, filter="data")
        except (tarfile.TarError, OSError, EOFError) as e:
            raise UpdateError(f"The update could not be unpacked ({e}). Nothing was changed.") from e
        try:
            manifest = json.loads((new / MANIFEST).read_text(encoding="utf-8"))
            files = {str(k): str(v) for k, v in manifest["files"].items()}
            inside = str(manifest["version"])
        except (OSError, ValueError, KeyError, AttributeError, TypeError) as e:
            raise UpdateError("The update has no list of its files. Nothing was changed.") from e
        if version_tuple(inside) != version_tuple(version):
            raise UpdateError(f"The update says it is version {inside}, not {version}. Nothing was changed.")
        for must in ("coolscan.py", "coolscan_app/__init__.py", "coolscan_app/version.py", "coolscan_app/updating.py"):
            if must not in files:
                raise UpdateError(f"The update is incomplete ({must} is missing). Nothing was changed.")
        for rel, digest in files.items():
            if not _safe(rel) or not (new / rel).is_file() or sha256_of(new / rel) != digest:
                raise UpdateError(f"A file in the update is damaged or missing ({rel}). Nothing was changed.")
        files[MANIFEST] = sha256_of(new / MANIFEST)
        return files

    def _plan(self, new, manifest, old_manifest):
        """What to replace, add, take out and leave. Files the app learns into are left when they are yours."""
        plan = {"replace": [], "add": [], "remove": [], "kept": []}

        def yours(rel):   # a learned file that is no longer as the last release left it
            here = self.root / rel
            return rel.startswith(KEPT_IF_CHANGED) and here.is_file() and old_manifest.get(rel) != sha256_of(here)
        for rel, digest in sorted(manifest.items()):
            here = self.root / rel
            if here.is_dir() or any(p.is_file() for p in here.parents if self.root in p.parents):
                raise UpdateError(f"The update cannot be put in: {rel} is in the way in the app folder. Nothing was changed.")
            if not here.exists():
                plan["add"].append(rel)
            elif sha256_of(here) == digest:
                continue
            elif yours(rel):
                plan["kept"].append(rel)
            else:
                plan["replace"].append(rel)
        for rel in sorted(old_manifest):
            if rel not in manifest and _safe(rel) and (self.root / rel).is_file() and not yours(rel):
                plan["remove"].append(rel)
        return plan

    def _back_up(self, backup, plan, old, new_version):
        for rel in plan["replace"] + plan["remove"]:
            to = backup / "files" / rel
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.root / rel, to)
        backup.mkdir(parents=True, exist_ok=True)
        (backup / "backup.json").write_text(json.dumps(dict(plan, **{"from": old, "to": new_version, "at": time.time()}), indent=1),
                                            encoding="utf-8")

    def _apply(self, new, backup, plan):
        for rel in plan["replace"] + plan["add"]:
            to = self.root / rel
            to.parent.mkdir(parents=True, exist_ok=True)
            part = to.with_name(to.name + ".updating")
            shutil.copy2(new / rel, part)
            os.replace(part, to)
        for rel in plan["remove"]:
            (self.root / rel).unlink(missing_ok=True)

    def _restore(self, backup):
        """Puts the app folder back as the backup says it was."""
        info = json.loads((backup / "backup.json").read_text(encoding="utf-8"))
        for rel in info["replace"] + info["remove"]:
            kept = backup / "files" / rel
            if kept.is_file():
                to = self.root / rel
                to.parent.mkdir(parents=True, exist_ok=True)
                part = to.with_name(to.name + ".updating")
                shutil.copy2(kept, part)
                os.replace(part, to)
        for rel in info["add"]:
            (self.root / rel).unlink(missing_ok=True)
        return info

    def _after(self, plan):
        """What a change of files asks for: the Python packages, the Mac app's own window. Returns notes for the person."""
        changed = set(plan["replace"] + plan["add"] + plan["remove"])
        notes = []
        if "requirements.txt" in changed:
            self.working = "installing what the new version needs (this can take a minute)…"
            self._pip()
        if any(f.startswith("mac/") and f != "mac/make_icon.py" for f in changed):
            self.working = "building the Mac app again…"
            notes.append(self._rebuild())
        notes.append("Quit Coolscan and open it again to use it.")
        return notes

    def _pip(self):
        command = self.pip_command
        if command is None:
            if sys.prefix == sys.base_prefix:   # not the folder's .venv: leave the person's own Python alone
                return
            command = [sys.executable, "-m", "pip", "install", "--quiet", "-r", "requirements.txt"]
        try:
            run = subprocess.run(command, cwd=self.root, capture_output=True, text=True, timeout=1800)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise UpdateError(f"What the new version needs could not be installed ({e}). The old version was put back.") from e
        if run.returncode != 0:
            tail = (run.stderr or run.stdout or "").strip().splitlines()[-1:] or [""]
            raise UpdateError(f"What the new version needs could not be installed ({tail[0][:200]}). The old version was put back.")

    def app_bundles(self):
        """Coolscan.app bundles on this Mac that run this folder."""
        found = []
        for place in (Path.home() / "Applications", Path("/Applications")):
            bundle = place / "Coolscan.app"
            try:
                with open(bundle / "Contents" / "Info.plist", "rb") as f:
                    folder = plistlib.load(f).get("CoolscanFolder", "")
                if folder and Path(folder).resolve() == self.root.resolve():
                    found.append(bundle)
            except (OSError, ValueError, plistlib.InvalidFileException):
                continue
        return found

    def _rebuild(self):
        by_hand = "The Mac app's own window changed too: build it again in Terminal, in the Coolscan folder:  bash mac/build_app.sh"
        if self.build_command is not None:
            commands = [self.build_command]
        elif sys.platform != "darwin":
            return ""
        else:
            commands = [["/bin/bash", "mac/build_app.sh", str(b.parent)] for b in self.app_bundles()]
            if not commands:
                return by_hand + "  (if you use the Mac app)."
        for command in commands:
            try:
                run = subprocess.run(command, cwd=self.root, capture_output=True, text=True, timeout=600)
            except (OSError, subprocess.TimeoutExpired):
                return by_hand
            if run.returncode != 0:
                return by_hand
        return "The Mac app was built again."

    def _prune(self, work):
        try:
            old = sorted(p for p in work.iterdir() if p.name.startswith("backup-"))[:-BACKUPS_KEPT]
        except OSError:
            return
        for p in old:
            shutil.rmtree(p, ignore_errors=True)

    # -- going back
    def roll_back(self):
        backup = None if self.is_git() else self.last_backup()
        if backup is None:
            raise UpdateError("There is no earlier version kept to go back to.")
        self.working = "putting the earlier version back…"
        try:
            info = self._restore(backup)
        except (OSError, ValueError, KeyError) as e:
            raise UpdateError(f"The earlier version could not be put back ({e}).") from e
        notes = []
        try:
            notes = self._after(info)
        except UpdateError as e:
            notes = [str(e).replace(" The old version was put back.", ""), "Quit Coolscan and open it again to use it."]
        shutil.rmtree(backup, ignore_errors=True)
        return (f"Version {info.get('from')} is back. " + " ".join(n for n in notes if n)).strip()
