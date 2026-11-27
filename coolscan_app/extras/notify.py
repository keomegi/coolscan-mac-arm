"""Telling the person a strip is done: a banner, one of their shortcuts, or ntfy."""

import ssl
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote


def _osascript(lines, *args):
    """Run a few lines of AppleScript with arguments (so no text needs escaping)."""
    cmd = ["osascript"]
    for line in lines:
        cmd += ["-e", line]
    run = subprocess.run(cmd + list(args), capture_output=True, text=True, timeout=30)
    if run.returncode != 0:
        lines = (run.stderr or "").strip().splitlines()
        raise RuntimeError(lines[-1][:200] if lines else f"osascript ended with code {run.returncode}")


def send_banner(title, text):
    """A notification banner on this Mac."""
    _osascript(["on run argv", "display notification (item 2 of argv) with title (item 1 of argv)", "end run"],
               title, text)


def send_shortcut(name, text):
    """Run one of the person's own shortcuts (the Shortcuts app on this Mac), with the message as its input."""
    import tempfile
    with tempfile.TemporaryDirectory(prefix="coolscan-msg-") as tmp:
        note = Path(tmp) / "Coolscan message.txt"
        note.write_text(text, encoding="utf-8")
        run = subprocess.run(["shortcuts", "run", name, "--input-path", str(note)],
                             capture_output=True, text=True, timeout=120)
    if run.returncode != 0:
        lines = (run.stderr or run.stdout or "").strip().splitlines()
        raise RuntimeError(lines[-1][:200] if lines else f"shortcuts ended with code {run.returncode}")


def list_shortcuts():
    """The names of the person's shortcuts, for the list under the field. Empty when this is not a Mac."""
    try:
        run = subprocess.run(["shortcuts", "list"], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return []
    if run.returncode != 0:
        return []
    return sorted({line.strip() for line in run.stdout.splitlines() if line.strip()}, key=str.lower)


def send_ntfy(topic, title, text):
    """A push through ntfy (https://ntfy.sh, or the person's own server when a full address is given)."""
    topic = topic.strip()
    url = topic if topic.startswith(("https://", "http://")) else "https://ntfy.sh/" + quote(topic, safe="")
    data = text.encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Title": title}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as reply:
            reply.read()
        return
    except urllib.error.URLError as e:
        if not isinstance(e.reason, ssl.SSLCertVerificationError):
            raise
        first = e
    # "unable to get local issuer certificate": a Python from python.org comes without the root certificates
    # until its "Install Certificates.command" has been run. The server is still checked, with the certifi
    # package where it is installed, else by the Mac's own curl, which uses the Mac's certificates.
    try:
        import certifi
    except ImportError:
        certifi = None
    if certifi is not None:
        context = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(req, timeout=15, context=context) as reply:
            reply.read()
        return
    curl = "/usr/bin/curl"
    if not Path(curl).exists():
        raise first
    run = subprocess.run([curl, "-sS", "--fail", "--max-time", "15", "-X", "POST", "-H", "Title: " + title,
                          "--data-binary", "@-", url], input=data, capture_output=True, timeout=25)
    if run.returncode != 0:
        raise OSError(run.stderr.decode("utf-8", "replace").strip() or f"curl ended with {run.returncode}")
