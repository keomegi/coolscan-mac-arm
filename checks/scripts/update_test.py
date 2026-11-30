"""Updates (Settings, Updates): a pretend release served from this computer is found, checked, put in over a
throwaway copy of the app, and taken out again. Nothing here asks GitHub, and nothing is published."""
import hashlib, http.server, json, os, shutil, socket, subprocess, sys, tempfile, threading, time, urllib.request
from pathlib import Path
os.environ.setdefault("COOLSCAN_LEARN_DIR", tempfile.mkdtemp(prefix="coolscan-learn-"))
home = tempfile.mkdtemp(); os.environ["HOME"] = home
pkg = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).resolve().parents[2])
sys.path.insert(0, pkg)
from coolscan_app import updating as U
fails = []
def check(n, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + n + (f"  [{extra}]" if extra and not ok else "")); ok or fails.append(n)

check("versions compare as numbers", U.version_tuple("v1.10.0") > U.version_tuple("1.9.3") and U.version_tuple("1.2") == (1, 2, 0))

tmp = Path(tempfile.mkdtemp(prefix="coolscan-update-"))
def tree(dest, version, extra=None):
    """A small but real copy of the app in dest, at a version, with files changed, added or left out."""
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "testmode.py", "test.html", "test.js")
    shutil.copy2(Path(pkg) / "coolscan.py", dest / "coolscan.py") if dest.mkdir(parents=True) is None else None
    shutil.copytree(Path(pkg) / "coolscan_app", dest / "coolscan_app", ignore=ignore)
    (dest / "coolscan_app" / "version.py").write_text(f'VERSION = "{version}"\n')
    for rel, text in {"requirements.txt": "numpy\n", "mac/build_app.sh": "echo build\n", "models/crop_model.json": '{"made": "release"}',
                      "models/turn_model.json": '{"made": "release"}', "docs/old.md": "old\n", "README.md": "one\n", **(extra or {})}.items():
        p = dest / rel
        if text is None:
            p.unlink(missing_ok=True)
        else:
            p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)
    return dest
def listing(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts and U.WORK not in p.parts and ".git" not in p.parts)
def snapshot(root):
    return {f: hashlib.sha256((root / f).read_bytes()).hexdigest() for f in listing(root)}

# what is "on GitHub": version 1.5.0, served from here
new = tree(tmp / "new", "1.5.0", {"README.md": "two\n", "docs/new.md": "new\n", "docs/old.md": None, "requirements.txt": "numpy\ncertifi\n",
                                  "mac/build_app.sh": "echo build 2\n", "models/crop_model.json": '{"made": "release 2"}',
                                  "models/turn_model.json": '{"made": "release 2"}'})
site = tmp / "site"; (site / "releases").mkdir(parents=True)
package, checksum, version = U.build_release(new, listing(new), site)
check("the package is named after the version, with its checksum next to it", package.name == "Coolscan-1.5.0.tar.gz" and checksum.read_text().split()[0] == U.sha256_of(package))
port = socket.socket(); port.bind(("127.0.0.1", 0)); PORT = port.getsockname()[1]; port.close()
BASE = f"http://127.0.0.1:{PORT}"
def publish(tag="v1.5.0", assets=True, package_url=None):
    a = [{"name": package.name, "browser_download_url": package_url or f"{BASE}/{package.name}"},
         {"name": checksum.name, "browser_download_url": f"{BASE}/{checksum.name}"}] if assets else []
    (site / "releases" / "latest").write_text(json.dumps({"tag_name": tag, "name": "Coolscan " + tag[1:], "body": "- Faster thumbnails\n- A fix",
                                                          "html_url": "https://example.invalid/r", "assets": a}))
publish()
class Quiet(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=str(site), **k)
    def log_message(self, *a): pass
web = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Quiet); threading.Thread(target=web.serve_forever, daemon=True).start()

def install(name, from_release=True):
    """An installed copy at 1.0.0: from a release package (it has RELEASE.json) or from a plain download (it has none)."""
    root = tree(tmp / name, "1.0.0")
    if from_release:
        p, _, _ = U.build_release(root, listing(root), tmp / (name + "-pkg"))
        import tarfile
        with tarfile.open(p) as t:
            m = t.getmember("Coolscan-1.0.0/RELEASE.json"); (root / "RELEASE.json").write_bytes(t.extractfile(m).read())
    # what is the person's own: learned crops, test mode, a picture, the environment
    (root / "models" / "crop_model.json").write_text('{"made": "learned here"}')
    (root / "coolscan_app" / "extras" / "testmode.py").write_text("# local only\n")
    (root / ".venv").mkdir(); (root / ".venv" / "marker").write_text("env")
    (root / "Tests").mkdir(); (root / "Tests" / "scan.tif").write_text("picture")
    return root
calls = []
def updater(root):
    u = U.Updater(root=root, source=BASE, version="1.0.0")
    log = root.parent / (root.name + "-calls.txt")
    u.pip_command = [sys.executable, "-c", f"open({str(log)!r}, 'a').write('pip\\n')"]
    u.build_command = [sys.executable, "-c", f"open({str(log)!r}, 'a').write('build\\n')"]
    u.calls = lambda: log.read_text().split() if log.exists() else []
    return u

# ---- the whole way: look, update, go back
root = install("a"); before = snapshot(root); u = updater(root)
st = u.check()
check("the newer version is found, with its notes", st["newer"] and st["latest"]["version"] == "1.5.0" and "Faster" in st["latest"]["notes"] and not st["error"], st)
check("looking changes nothing", snapshot(root) == before and not (root / U.WORK).exists())
msg = u.install()
after = snapshot(root)
check("the update says it is in and to open the app again", "1.5.0 is in" in msg and "open it again" in msg, msg)
check("changed files are the new ones", (root / "README.md").read_text() == "two\n" and u.on_disk() == "1.5.0")
check("a new file is added, a file the release dropped is gone", (root / "docs/new.md").is_file() and not (root / "docs/old.md").exists())
check("what auto crop learned here is kept", (root / "models/crop_model.json").read_text() == '{"made": "learned here"}' and "1 learned" in msg, msg)
check("a learned file that was never changed gets the new one", (root / "models/turn_model.json").read_text() == '{"made": "release 2"}')
check("test mode, the environment and pictures are untouched", (root / "coolscan_app/extras/testmode.py").read_text() == "# local only\n"
      and (root / ".venv/marker").read_text() == "env" and (root / "Tests/scan.tif").read_text() == "picture")
check("requirements changed: installed; mac/ changed: the app built again", u.calls() == ["pip", "build"], u.calls())
check("the folder is exactly the release plus what was the person's own",
      {f: h for f, h in after.items() if f not in ("models/crop_model.json", "coolscan_app/extras/testmode.py", ".venv/marker", "Tests/scan.tif")}
      == {**{f: h for f, h in snapshot(new).items() if f != "models/crop_model.json"}, "RELEASE.json": after["RELEASE.json"]})
st = u.state()
check("the page is told to restart, and that there is a way back", st["restart"] and st["back"] == {"version": "1.0.0", "to": "1.5.0"} and not st["newer"], st)
check("the download is cleared away, the backup holds the old files", not (root / U.WORK / "new").exists()
      and (u.last_backup() / "files" / "README.md").read_text() == "one\n" and (u.last_backup() / "files" / "docs/old.md").is_file())
check("updating again: nothing to do", "newest" in u.install() and snapshot(root) == after)
msg = u.roll_back()
check("Go back puts every file back as it was", snapshot(root) == before, msg)
check("and says so; the backup is used up", "1.0.0 is back" in msg and u.last_backup() is None and u.state()["newer"])

# ---- a copy from a plain download (no file list): nothing is taken out, learned files are left
root = install("plain", from_release=False); before = snapshot(root); u = updater(root)
u.install()
check("plain download: updated, the old file stays, both learned files are kept", u.on_disk() == "1.5.0" and (root / "docs/old.md").is_file()
      and (root / "models/turn_model.json").read_text() == '{"made": "release"}')
u.roll_back(); check("plain download: Go back restores it", snapshot(root) == before)

# ---- what must stop an update, with nothing changed
def refused(name, words, prepare=None, **pub):
    root = install("r" + str(len(list(tmp.iterdir())))); before = snapshot(root); u = updater(root)
    publish(**pub)
    if prepare: prepare(root, u)
    try:
        said = u.install()
    except U.UpdateError as e:
        said = str(e)
    left = [p.name for p in (root / U.WORK).iterdir()] if (root / U.WORK).exists() else []
    check(name, words in said and snapshot(root) == before and left == [], (said, left))
    publish()
good = checksum.read_text()
def bad_sum(root, u): checksum.write_text("0" * 64 + "  x\n")
refused("a download that does not match its checksum is thrown away", "does not match its checksum", bad_sum); checksum.write_text(good)
refused("a release without a package is not put in", "no update package", assets=False)
refused("a package from another place is not downloaded", "somewhere other than", package_url="http://127.0.0.1:1/x.tar.gz")
refused("an older or the same version: nothing to do", "newest", tag="v1.0.0")
# ---- a copy made with git clone: git moves it to the release's tag, only straight forward
if shutil.which("git"):
    def git(where, *a):
        r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t.invalid", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *a], cwd=where, capture_output=True, text=True)
        assert r.returncode == 0, (a, r.stderr)
    up = tree(tmp / "upstream", "1.0.0")
    git(up, "init", "-q", "-b", "main"); git(up, "add", "-A"); git(up, "commit", "-qm", "one")
    for name in ("gitclone", "gitown", "gitpip"):
        git(tmp, "clone", "-q", str(up), name)
    for rel in listing(new):   # upstream goes on to 1.5.0 and tags it
        (up / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(new / rel, up / rel)
    (up / "docs/old.md").unlink(); git(up, "add", "-A"); git(up, "commit", "-qm", "two"); git(up, "tag", "v1.5.0")
    root = tmp / "gitclone"; (root / "coolscan_app/extras/testmode.py").write_text("# local only\n")
    u = updater(root); st = u.check()
    check("git: a clone is offered the update, with no Go back", st["git"] and st["newer"] and st["back"] is None)
    msg = u.install()
    check("git: moved to the release by git, local-only files stay", "1.5.0 is in (with git)" in msg and u.on_disk() == "1.5.0" and (root / "docs/new.md").is_file()
          and not (root / "docs/old.md").exists() and (root / "coolscan_app/extras/testmode.py").is_file() and not (root / U.WORK).exists(), msg)
    check("git: requirements and mac/ changed, so both were done", u.calls() == ["pip", "build"], u.calls())
    root = tmp / "gitown"; (root / "README.md").write_text("mine\n"); before = snapshot(root); u = updater(root)
    try: said = u.install()
    except U.UpdateError as e: said = str(e)
    check("git: changes of your own in the way: git refuses, nothing is changed", "Nothing was changed" in said and snapshot(root) == before, said)
    root = tmp / "gitpip"; (root / "coolscan.py").write_text((root / "coolscan.py").read_text() + "# mine\n"); before = snapshot(root); u = updater(root)
    u.pip_command = [sys.executable, "-c", "import sys; sys.exit('no network')"]
    try: said = u.install()
    except U.UpdateError as e: said = str(e)
    check("git: new packages cannot be installed: back where it was, own changes kept", "could not be installed" in said and snapshot(root) == before, said)
else:
    print("SKIP git is not installed here: the git clone checks were not run")
def failing_pip(root, u): u.pip_command = [sys.executable, "-c", "import sys; sys.exit('no network')"]
root = install("pipfail"); before = snapshot(root); u = updater(root); failing_pip(root, u)
try: said = u.install()
except U.UpdateError as e: said = str(e)
check("when the new packages cannot be installed, the old version is put back", "old version was put back" in said and snapshot(root) == before and u.last_backup() is None, said)

# a package that tries to write outside the folder, or into .venv
import io, tarfile
def evil(member):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as t:
        for name, text in (("RELEASE.json", json.dumps({"version": "1.5.0", "files": {}})), (member, "x")):
            i = tarfile.TarInfo(name); i.size = len(text); t.addfile(i, io.BytesIO(text.encode()))
    return data.getvalue()
for member in ("../outside.txt", "/abs.txt", ".venv/bin/python", ".git/config"):
    root = install("evil" + str(len(list(tmp.iterdir())))); u = updater(root); dest = root / U.WORK / "new"; dest.mkdir(parents=True)
    try: u._unpack(evil(member), dest, "1.5.0"); ok = False
    except U.UpdateError: ok = True
    check(f"a package holding {member} is refused", ok and not (tmp / "outside.txt").exists() and not (root / ".venv/bin").exists())

# no network at all
u = U.Updater(root=install("offline"), source="http://127.0.0.1:1", version="1.0.0"); st = u.check()
check("no answer from the network is said plainly", "could not be reached" in st["error"] and not st["newer"])
check("the real source is Coolscan's own GitHub page, over https", U.Updater(root=root, source="").api == "https://api.github.com/repos/keomegi/coolscan-mac-arm"
      and not U.Updater(root=root, source="")._allowed("https://github.com/someone/else/releases/download/v9/Coolscan-9.tar.gz")
      and U.Updater(root=root, source="")._allowed("https://github.com/keomegi/coolscan-mac-arm/releases/download/v1.5.0/Coolscan-1.5.0.tar.gz"))

# ---- the question asked at start: quiet, and not asked again within 12 hours
def quiet(u):
    u.check_quietly()
    for _ in range(100):
        if u.checked or not any(t.name != "MainThread" and t.is_alive() and t.daemon and "run" in repr(t) for t in threading.enumerate()): break
        time.sleep(0.05)
    time.sleep(0.3)
kept = Path(home) / ".coolscan-update-check.json"
u = U.Updater(root=root, source="http://127.0.0.1:1", version="1.0.0"); quiet(u)
check("at start, offline: nothing is said and nothing is kept", u.error == "" and u.latest is None and not kept.exists())
u = updater(install("quiet")); quiet(u)
check("at start: the newer version is found and the answer kept", u.state()["newer"] and kept.is_file())
publish(tag="v7.0.0"); u2 = updater(u.root); quiet(u2)
check("started again soon after: the kept answer is used, GitHub is not asked", u2.latest["version"] == "1.5.0")
d = json.loads(kept.read_text()); d["at"] -= 13 * 3600; kept.write_text(json.dumps(d)); u3 = updater(u.root); quiet(u3)
check("13 hours later: asked again", u3.latest["version"] == "7.0.0"); publish()
check("Check for updates always asks", updater(u.root).check()["latest"]["version"] == "1.5.0")

# ---- through the running app: the routes the Settings window uses, then a restart on the new version
root = install("app"); before = snapshot(root)
def start():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close()
    env = dict(os.environ, HOME=home, COOLSCAN_UPDATE_SOURCE=BASE, PYTHONDONTWRITEBYTECODE="1", COOLSCAN_TURN_BASE="off")
    proc = subprocess.Popen([sys.executable, str(root / "coolscan.py"), "--demo", "--no-browser", "--port", str(p)], env=env, cwd=root,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        try: urllib.request.urlopen(f"http://127.0.0.1:{p}/api/update", timeout=2); break
        except OSError: time.sleep(0.2)
    return proc, p
def call(p, path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{p}{path}", data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=30).read())
def wait(p):
    for _ in range(200):
        st = call(p, "/api/update")
        if not st["working"]: return st
        time.sleep(0.1)
    return st
# requirements and mac/ are the same in this release, so the real pip and the real build are not run
(new / "requirements.txt").write_text("numpy\n"); (new / "mac/build_app.sh").write_text("echo build\n")
package, checksum, _ = U.build_release(new, listing(new), site)
proc, p = start()
try:
    st = call(p, "/api/update")
    check("app: says its version, has not asked yet (pretend scanner: no question at start)", st["version"] == "1.0.0" and st["latest"] is None and st["auto"] is True, st)
    check("app: the page's script is served and adds the Updates tab", b"Updates" in urllib.request.urlopen(f"http://127.0.0.1:{p}/update.js").read()
          and b"/update.js" in urllib.request.urlopen(f"http://127.0.0.1:{p}/").read())
    st = call(p, "/api/update/check", {})
    check("app: Check for updates finds 1.5.0", st["newer"] and st["latest"]["version"] == "1.5.0", st)
    check("app: Update starts", call(p, "/api/update/install", {}).get("ok") is True)
    st = wait(p)
    check("app: the update went in and asks for a restart", st["restart"] and st["on_disk"] == "1.5.0" and "1.5.0 is in" in st["message"] and not st["error"], st)
    call(p, "/api/settings", {"update_check": False})
    check("app: the start-up question can be switched off", call(p, "/api/update")["auto"] is False)
finally:
    proc.terminate(); proc.wait(timeout=20)
proc, p = start()
try:
    st = call(p, "/api/update")
    check("app: after quitting and opening again it runs the new version", st["version"] == "1.5.0" and not st["restart"] and st["back"]["version"] == "1.0.0", st)
    check("app: the new version still serves its pages", call(p, "/api/state").get("version") is not None)
    call(p, "/api/update/back", {}); st = wait(p)
    check("app: Go back puts 1.0.0 back", st["on_disk"] == "1.0.0" and "1.0.0 is back" in st["message"] and snapshot(root) == before, st)
finally:
    proc.terminate(); proc.wait(timeout=20)

web.shutdown()
print("all passed" if not fails else f"{len(fails)} FAILED: " + "; ".join(fails))
sys.exit(1 if fails else 0)
