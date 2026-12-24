#!/usr/bin/env python3
"""Build the SD card zip for this port.

Downloads the port zip pinned in port.lock, checks its SHA-256, drops the
x86_64 builds (the Flip only runs aarch64) and the paths listed in drop.txt,
and lays the Flip files from files/ over it. names.txt gives the launcher the game's own name on the
Flip's Ports list and copies the port's cover into .media/ as its box art.
Everything lands under "Roms/Ports (PORTS)/", so the zip unpacks straight
onto the root of the Flip's SD card.

No game data is downloaded or packaged. The owner adds their own copy.

Usage: build.py [--out FILE]
"""

import argparse
import hashlib
import io
import os
import sys
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PREFIX = "Roms/Ports (PORTS)/"


def pin():
    with open(os.path.join(HERE, "port.lock"), encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if line:
                sha, url = line.split()
                return sha, url
    sys.exit("port.lock has no pin")


def names():
    """(upstream launcher, name on the Flip, box art path) or None."""
    path = os.path.join(HERE, "names.txt")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                parts = [p.strip() for p in line.split("|")]
                if len(parts) != 3 or not all(parts):
                    sys.exit("names.txt: expected 'launcher | title | art': " + line)
                return tuple(parts)
    return None


def drops():
    """Upstream paths to leave out; a trailing / drops a whole folder."""
    path = os.path.join(HERE, "drop.txt")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [l.strip() for l in f if l.strip() and not l.startswith("#")]


def dropped(name, rules):
    return any(name == r or (r.endswith("/") and name.startswith(r)) for r in rules)


def fetch(sha, url):
    cache = os.path.join(HERE, ".cache")
    os.makedirs(cache, exist_ok=True)
    path = os.path.join(cache, os.path.basename(url).replace(".zip", "") + "-" + sha[:12] + ".zip")
    if not os.path.exists(path):
        print("download " + url, file=sys.stderr)
        with urllib.request.urlopen(url) as r, open(path + ".part", "wb") as f:
            f.write(r.read())
        os.replace(path + ".part", path)
    with open(path, "rb") as f:
        data = f.read()
    got = hashlib.sha256(data).hexdigest()
    if got != sha:
        os.remove(path)
        sys.exit("SHA-256 %s does not match the pin %s" % (got, sha))
    return data


def flip_files():
    root = os.path.join(HERE, "files")
    for base, _dirs, files in os.walk(root):
        for name in files:
            full = os.path.join(base, name)
            yield os.path.relpath(full, root).replace(os.sep, "/"), full


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(
        HERE, "dist", os.path.basename(HERE.rstrip("/")) + ".zip"))
    args = ap.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)

    sha, url = pin()
    named = names()
    rules = drops()
    ours = dict(flip_files())
    written = set()
    tmp = args.out + ".part"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as out:
        with zipfile.ZipFile(io.BytesIO(fetch(sha, url))) as z:
            upstream = set(z.namelist())
            for r in rules:
                if not any(dropped(n, [r]) for n in upstream):
                    sys.exit("drop.txt: %s is not in the port" % r)
            for info in z.infolist():
                name = info.filename
                if named and name == named[0]:
                    name = named[1] + ".sh"
                # Some upstream zips list a file twice; keep the first copy.
                if (info.is_dir() or "x86_64" in name or name in ours or name in written
                        or dropped(info.filename, rules)):
                    continue
                out.writestr(PREFIX + name, z.read(info))
                written.add(name)
            if named:
                launcher, title, art = named
                if launcher not in upstream and title + ".sh" not in ours:
                    sys.exit("names.txt: %s is not in the port" % launcher)
                if art in ours:
                    with open(ours[art], "rb") as f:
                        picture = f.read()
                elif art in upstream:
                    picture = z.read(art)
                else:
                    sys.exit("names.txt: box art %s is not in the port" % art)
                ext = os.path.splitext(art)[1].lower()
                out.writestr(PREFIX + ".media/" + title + ext, picture)
        for name, full in sorted(ours.items()):
            out.write(full, PREFIX + name)
            written.add(name)
    if named and named[0] != named[1] + ".sh" and named[0] in written:
        sys.exit("names.txt: %s is still in the zip under its old name" % named[0])
    os.replace(tmp, args.out)
    print(args.out)


if __name__ == "__main__":
    main()
