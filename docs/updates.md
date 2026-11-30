# Updates

**Settings › Updates** brings a newer version of Coolscan in without downloading and setting it up again.

- **Check for updates** asks GitHub for the latest release of
  [keomegi/coolscan-mac-arm](https://github.com/keomegi/coolscan-mac-arm/releases) and shows what is new.
  Nothing else is sent, and nothing is downloaded yet.
- **Update to …** downloads the release, checks it against its checksum, keeps a copy of every file it
  replaces, and puts the new files in. Then quit Coolscan and open it again.
- **Go back to …** puts the version from before the last update back.
- **Look for updates when the app starts** (on): one question to GitHub at start, at most once in
  12 hours. The ⚙ button gets a blue ring when a newer version is out. Offline, nothing happens.

An update is refused while the scanner is busy.

**What the checksum is good for.** The download comes from GitHub over https, and the checksum comes
from the same release. So it catches a damaged or cut-off download, not a release that someone who
got into the GitHub account has replaced. Releases are not signed.

## What is never touched

Pictures, rolls and settings are not in the app folder, so an update cannot reach them. In the app
folder, only files that belong to a release are changed: `.venv`, `logs`, `Tests`, test mode and
anything else you added stay. What auto crop and auto rotate have learned (`models/`) is kept;
those files are only replaced when you never changed them.

## What else an update does

- If `requirements.txt` changed, it installs what the new version needs into `.venv`. If that fails,
  the old version is put back.
- If anything in `mac/` changed, it builds `Coolscan.app` again (when the app is in `~/Applications`
  or `/Applications`). If that fails, it says so: run `bash mac/build_app.sh` yourself.

The copies for Go back are in `.updates` in the app folder; the last three are kept.

## A folder made with `git clone`

There the update is done by git: a fast-forward to the release's tag. If the folder has commits or
changes of its own in the way, git refuses and nothing is changed; update it yourself with
`git pull`. There is no Go back button: go back with git.

## Publishing a release (for the maintainer)

1. Set the number in `coolscan_app/version.py`, commit, push.
2. `python3 tools/make_release.py` writes `dist/Coolscan-<version>.tar.gz` and its `.sha256` from
   what is committed.
3. Publish the release as tag `v<version>` with both files attached (the script prints the `gh`
   command). The release notes are what people read before they update.

A release without those two files is shown as new, but cannot be put in from the app.

## Tested

With a pretend release served from the same computer (`checks/scripts/update_test.py`,
`checks/page/page_updates.js`). Not yet tested against a real release on GitHub, and the rebuild of
`Coolscan.app` after an update has not been run on a Mac.
