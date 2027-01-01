#!/usr/bin/env python3
"""Offline Linux packages: programs and updates for Linux computers, from this box. README.md says how it fits together.

    offline-linux-packages update               get the newest packages from the internet, and offer them from this box
    offline-linux-packages update --from DRIVE  the same, from a drive that another box filled, with no internet
    offline-linux-packages save DRIVE           fill a drive for other boxes, with what this box has
    offline-linux-packages page                 make the page again

update says how much it will download, and asks first. --yes doesn't ask, and --sizes only says.

Only Python's standard library, for the Python of Debian 13. apt does the choosing and the checking (apt_client.py).
"""
import argparse
import gzip
import hashlib
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from email.utils import formatdate

import apt_client
import page

ROOT = os.environ.get("OFFLINE_LINUX_ROOT", "").rstrip("/")  # tests: a folder that stands in for the box's disk
HERE = os.path.dirname(os.path.abspath(__file__))
WWW = ROOT + "/library/www/offline-linux-packages"
STATE = ROOT + "/var/lib/offline-linux-packages"
SETTINGS = ROOT + "/etc/offline-linux-packages/settings.conf"
NAME = "Offline Linux packages"


def settings():
    found = {"VERSIONS": "ubuntu-26.04", "DESKTOPS": "xubuntu", "PROGRAMS": "all", "EXTRA": "", "ADDRESS": ""}
    if os.path.exists(SETTINGS):
        with open(SETTINGS, encoding="utf-8") as f:
            for line in f:
                line = line.split("#")[0].strip()
                if not line:
                    continue
                key, sign, value = line.partition("=")
                if not sign or key.strip() not in found:
                    sys.exit("%s: this isn't a setting: %s" % (SETTINGS, line))
                found[key.strip()] = value.strip().strip("\"'")
    if not re.fullmatch(r"[A-Za-z0-9.-]*(:\d+)?", found["ADDRESS"]):
        sys.exit("%s: ADDRESS must be a name like box.lan." % SETTINGS)
    for name in found["EXTRA"].split():
        if not re.fullmatch(r"[a-z0-9][a-z0-9.+-]+", name):
            sys.exit("%s: this isn't the name of a package: %s" % (SETTINGS, name))
    return found


def toml(path):
    with open(path, "rb") as f:
        return tomllib.load(f)


def versions(chosen):
    """The chosen Linux versions, each with its desktops and programs."""
    programs, found = toml(HERE + "/programs.toml"), {}
    wanted = list(programs) if chosen["PROGRAMS"] == "all" else chosen["PROGRAMS"].split()
    for name in wanted:
        if name not in programs:
            sys.exit("%s: PROGRAMS has %s, but there are only: %s." % (SETTINGS, name, ", ".join(programs)))
    for name in chosen["VERSIONS"].split():
        path = "%s/versions/%s.toml" % (HERE, name)
        if not re.fullmatch(r"[a-z0-9.-]+", name) or not os.path.exists(path):
            sys.exit("%s: VERSIONS has %s, but there are only: %s." % (
                SETTINGS, name, ", ".join(sorted(f[:-5] for f in os.listdir(HERE + "/versions")))))
        one = dict(toml(path), name=name)
        for desktop in chosen["DESKTOPS"].split():
            if desktop not in one["desktops"]:
                sys.exit("%s: DESKTOPS has %s, but for %s there are only: %s." % (SETTINGS, desktop, one["title"], ", ".join(one["desktops"])))
        one["groups"] = {"desktop " + d: one["system"] + one["desktops"][d] for d in chosen["DESKTOPS"].split()}
        one["programs"] = {p: programs[p] for p in programs if p in wanted and programs[p].get("source", "") in ("", *one["sources"])}
        one["groups"].update({"program " + p: about["packages"] for p, about in one["programs"].items()})
        one["groups"].update({"extra " + e: [e] for e in chosen["EXTRA"].split()})
        # A source that's only for one program is left alone when nobody wants that program.
        only = {about["source"] for about in programs.values() if "source" in about}
        used = {about["source"] for about in one["programs"].values() if "source" in about}
        one["sources"] = {s: about for s, about in one["sources"].items() if s in used or s not in only}
        one["pinned"] = {about["source"]: about["packages"] for about in one["programs"].values() if "source" in about}
        found[name] = one
    return found


def address(chosen):
    """The box's own name. IIAB puts it first on a line of /etc/hosts."""
    if chosen["ADDRESS"]:
        return chosen["ADDRESS"]
    found = re.search(r"^127\.0\.0\.1\s+([a-z0-9-]+(?:\.[a-z0-9-]+)+)\s+localhost\.localdomain\b", read(ROOT + "/etc/hosts"), re.M)
    return found.group(1) if found else "box.lan"


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def write(path, text):
    """Only when it's different, and in one move."""
    data = text.encode() if isinstance(text, str) else text
    try:
        with open(path, "rb") as f:
            if f.read() == data:
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "wb") as f:
        f.write(data)
    os.chmod(path + ".new", 0o644)
    os.replace(path + ".new", path)
    return True


def load():
    """What this box offers now: {version: {"files": {path: size}, "before": [paths], "programs": {...}, "date": ...}}."""
    return json.loads(read(STATE + "/published.json") or "{}")


def size(count):
    return "%.1f GB" % (count / 1e9) if count >= 1e9 else "%d MB" % round(count / 1e6)


# --- Signing: each box has a key of its own, made here, which never leaves it ---

def gpg(*args, data=None):
    home = STATE + "/signing"
    done = subprocess.run(["gpg", "--homedir", home, "--batch", "--no-tty", "--quiet", *args], input=data, capture_output=True)
    if done.returncode:
        sys.exit("gpg: " + done.stderr.decode(errors="replace").strip())
    return done.stdout


def fingerprint():
    """This box's key, made the first time it's needed."""
    home = STATE + "/signing"
    if not os.path.isdir(home):
        # Made beside its place and then moved, so a power cut can't leave half a key.
        new = tempfile.mkdtemp(dir=STATE, prefix="signing-")
        subprocess.run(["gpg", "--homedir", new, "--batch", "--no-tty", "--quiet", "--passphrase", "", "--quick-generate-key",
                        NAME + " on this box", "ed25519", "sign", "never"], check=True, capture_output=True)
        subprocess.run(["gpgconf", "--homedir", new, "--kill", "all"], check=False, capture_output=True)
        os.rename(new, home)
        print("Made this box's signing key")
    return re.search(r"^fpr:+([0-9A-F]{40}):", gpg("--list-secret-keys", "--with-colons").decode(), re.M).group(1)


# --- The file that connects a computer to this box: a small package with the box's address and key ---

def connect_file(one, where, key, state):
    """Make the package, and return (its path in the repository, its own lines for the list)."""
    short = key[-8:].lower()
    name = "box-packages-" + short
    keyring = "/usr/share/keyrings/%s.gpg" % name
    files = {
        # 00: apt uses the first of two places that have the same version of a package, so the box comes before the internet.
        "/etc/apt/sources.list.d/00-%s.sources" % name:
            "# Programs and updates from the box at %s. To take it out: sudo apt remove %s\n"
            "Types: deb\nURIs: http://%s/apt/%s\nSuites: %s\nComponents: main\nArchitectures: %s\nSigned-By: %s\n"
            # A box or a laptop without internet can have the wrong date.
            "Check-Date: no\n" % (where, name, where, one["folder"], one["suite"], one["architecture"], keyring),
        keyring: gpg("--export", key)}
    if one["pinned"]:
        # Ubuntu's Firefox is only a pointer to a snap, with a higher version number. Mozilla's always have "~build" in theirs.
        files["/etc/apt/preferences.d/" + name] = "".join(
            "# Mozilla's own Firefox, in place of Ubuntu's snap\nPackage: %s\nPin: version /~build/\nPin-Priority: 1000\n" % " ".join(packages)
            for source, packages in one["pinned"].items() if source == "mozilla")
    # Many boxes have the same name, such as box.lan, and apt stops working with two keys for one address. So a computer has
    # one box of each name: connecting to another box named box.lan takes the first one's place.
    place = "box-packages-from-" + re.sub("[^a-z0-9.]+", "-", where.lower())
    check = ("#!/bin/sh\nset -e\n. /etc/os-release\nif [ \"${UBUNTU_CODENAME:-$VERSION_CODENAME}\" != %s ]; then\n"
             "    echo \"This file is for %s, and this computer has ${PRETTY_NAME:-something else}.\" >&2\n    exit 1\nfi\n") % (one["suite"], one["title"])
    about = ("Package: %s\nVersion: {}\nArchitecture: %s\nMaintainer: %s <nobody@%s>\nSection: admin\nPriority: optional\n"
             "Provides: %s\nConflicts: %s\nReplaces: %s\n"
             "Description: Programs and updates from the box at %s\n This computer then gets programs and updates from the box, with no internet.\n"
             " Remove this package to disconnect it.\n") % (name, one["architecture"], NAME, where, *[place] * 3, where)
    mark = hashlib.sha256(repr((sorted(files.items()), check, about)).encode()).hexdigest()
    last = state.get("connect", {})
    number = last.get("number", 0) + (last.get("mark") != mark)
    path = "pool/box/%s_%d_%s.deb" % (name, number, one["architecture"])
    target = "%s/apt/%s/%s" % (WWW, one["folder"], path)
    if not os.path.exists(target):
        with tempfile.TemporaryDirectory() as work:
            for place, text in files.items():
                write(work + place, text)
            write(work + "/DEBIAN/control", about.format(number))
            write(work + "/DEBIAN/preinst", check)
            os.chmod(work + "/DEBIAN/preinst", 0o755)
            for folder, _, _ in os.walk(work):
                os.chmod(folder, 0o755)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            subprocess.run(["dpkg-deb", "--root-owner-group", "--build", work, target], check=True, capture_output=True)
            os.chmod(target, 0o644)
    state["connect"] = {"mark": mark, "number": number, "package": name, "path": path}
    with open(target, "rb") as f:
        data = f.read()
    return path, about.format(number) + "Filename: %s\nSize: %d\nSHA256: %s\n" % (path, len(data), hashlib.sha256(data).hexdigest()), len(data)


# --- Offering the packages ---

def publish(one, packages, state, key, where):
    """Write the box's own list of these packages, signed with its key. Computers only ever see a whole one."""
    path, lines, count = connect_file(one, where, key, state)
    files = {path: count}
    lists = [lines]
    for package in sorted(packages.values(), key=lambda p: p["path"]):
        files[package["path"]] = package["size"]
        lists.append(re.sub(r"^Filename: .*$", lambda _: "Filename: " + package["path"], package["lines"], count=1, flags=re.M) + "\n")
    text = "\n".join(lists).encode()
    base = "%s/apt/%s" % (WWW, one["folder"])
    place = "%s/dists/%s" % (base, one["suite"])
    if read(place + "/main/binary-%s/Packages" % one["architecture"]).encode() != text:
        new = place + ".new"
        shutil.rmtree(new, ignore_errors=True)
        folder = "main/binary-%s/" % one["architecture"]
        forms = {folder + "Packages": text, folder + "Packages.gz": gzip.compress(text, mtime=0), folder + "Packages.xz": lzma.compress(text)}
        for name, data in forms.items():
            write(new + "/" + name, data)
        release = ("Origin: %s\nLabel: %s\nSuite: %s\nCodename: %s\nVersion: %s\nDate: %s\nArchitectures: %s\nComponents: main\n"
                   "Description: %s from a box\nSHA256:\n" % (NAME, NAME, one["suite"], one["suite"], one["version"],
                                                              formatdate(usegmt=True), one["architecture"], one["title"]))
        release += "".join(" %s %d %s\n" % (hashlib.sha256(data).hexdigest(), len(data), name) for name, data in forms.items())
        write(new + "/Release", release)
        write(new + "/InRelease", gpg("--local-user", key, "--digest-algo", "SHA512", "--clearsign", data=release.encode()))
        write(new + "/Release.gpg", gpg("--local-user", key, "--digest-algo", "SHA512", "--armor", "--detach-sign", data=release.encode()))
        shutil.rmtree(place + ".old", ignore_errors=True)
        if os.path.isdir(place):
            os.rename(place, place + ".old")
        os.rename(new, place)
        shutil.rmtree(place + ".old", ignore_errors=True)
        # A computer that read the last list may still ask for what was in it, so its files stay until the next update.
        state["before"] = sorted(set(state.get("files", {})) - set(files))
        state["date"] = time.strftime("%Y-%m-%d")
        print("%s: %d packages are ready" % (one["title"], len(files)))
    state.update(files=files, folder=one["folder"], suite=one["suite"], title=one["title"])


def tidy(state):
    """Take out the packages that no version needs any more, and the lists of versions that aren't chosen."""
    keep, suites = set(), set()
    for one in state.values():
        keep |= {"%s/%s" % (one["folder"], path) for path in [*one["files"], *one.get("before", [])]}
        suites.add("%s/dists/%s" % (one["folder"], one["suite"]))
    freed, base = 0, WWW + "/apt"
    for folder, _, names in os.walk(base, topdown=False):
        inside = os.path.relpath(folder, base)
        for name in names:
            path = os.path.join(inside, name)
            if ("/pool/" in path and path not in keep) or ("/dists/" in path and "/".join(path.split("/")[:3]) not in suites):
                freed += os.path.getsize(os.path.join(folder, name))
                os.remove(os.path.join(folder, name))
        if inside != "." and not os.listdir(folder):
            os.rmdir(folder)
    if freed > 1e6:
        print("Took out %s of old packages" % size(freed))


def update(options):
    chosen = settings()
    wanted, state, where = versions(chosen), load(), address(chosen)
    os.makedirs(STATE, exist_ok=True)
    os.chmod(STATE, 0o755)
    plans, missing = {}, {}
    for name, one in wanted.items():
        print("%s: checking what's new" % one["title"], flush=True)
        try:
            plans[name] = apt_client.Apt(one, STATE, HERE + "/keys", options.drive)
            packages = plans[name].choose(one["groups"])
        except apt_client.Problem as problem:
            sys.exit("%s\nNothing has changed: computers still get what this box had." % problem)
        for package in packages.values():
            path = "%s/apt/%s/%s" % (WWW, one["folder"], package["path"])
            if not os.path.exists(path) or os.path.getsize(path) != package["size"]:
                missing[path] = package
        total = sum(p["size"] for p in packages.values())
        print("  %d packages, %s in all" % (len(packages), size(total)))
    download = sum(p["size"] for p in missing.values())
    print("To download: %s" % (size(download) if missing else "nothing"))
    if options.sizes:
        for name, plan in plans.items():
            for group, paths in plan.groups.items():
                print("  %-28s %s" % (group, size(sum(plan.packages[p]["size"] for p in paths))))
        return
    os.makedirs(WWW, exist_ok=True)
    room = shutil.disk_usage(WWW).free
    if download + 1e9 > room:
        sys.exit("There isn't enough room: it needs %s, and 1 GB left over, and there's %s." % (size(download), size(room)))
    if download > 20e6 and not options.yes and not options.drive:
        try:
            answer = input("Go ahead? [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            sys.exit("Nothing has changed.")
    try:
        apt_client.fetch(missing)
    except apt_client.Problem as problem:
        sys.exit("%s\nRun this again to carry on from here. Until then, computers get what this box had." % problem)
    key = fingerprint()
    for name, one in wanted.items():
        mine = state.setdefault(name, {})
        publish(one, plans[name].packages, mine, key, where)
        mine["programs"] = programs(one, plans[name])
    for name in set(state) - set(wanted):
        print("%s isn't in the settings any more, so it's going" % state.pop(name)["title"])
    write(STATE + "/published.json", json.dumps(state, indent=1))
    tidy(state)
    make_page(chosen, state)


def programs(one, plan):
    """What the page says about each program: its version, how much a computer downloads, and its picture."""
    have = plan.usual(one["usual"])
    found = {}
    for name, about in one["programs"].items():
        paths = plan.groups.get("program " + name)
        if not paths:
            continue
        main = next(plan.packages[p] for p in paths if plan.packages[p]["package"] == about["packages"][0])
        found[name] = {"title": about["title"], "en": about["en"], "fr": about["fr"], "packages": about["packages"],
                       "version": main["version"], "size": sum(plan.packages[p]["size"] for p in set(paths) - have | {main["path"]}),
                       "icon": picture(name, about["icon"], one, plan, paths)}
    return found


def picture(name, icon, one, plan, paths):
    """A program's own picture, out of its package."""
    source = next((p for p in paths if plan.packages[p]["package"] == icon[0]), None)
    if not source:
        return ""
    best = apt_client.picture("%s/apt/%s/%s" % (WWW, one["folder"], source), icon[1])
    if not best:
        return ""
    ending, data = best
    write("%s/downloads/linux/icons/%s.%s" % (WWW, name, ending), data)
    return "%s.%s" % (name, ending)


def make_page(chosen, state):
    """The page at /downloads/linux, and the files that connect a computer, under names that people can read."""
    shown = []
    for name, one in versions(chosen).items():
        mine = state.get(name)
        if not mine:
            continue
        link = "%s/downloads/linux/connect-%s.deb" % (WWW, name)
        with open("%s/apt/%s/%s" % (WWW, mine["folder"], mine["connect"]["path"]), "rb") as f:
            write(link, f.read())
        shown.append(dict(mine, name=name, also=one["also"], desktops=chosen["DESKTOPS"].split(), size=sum(mine["files"].values())))
    path = WWW + "/downloads/linux/index.html"
    if shown:
        if write(path, page.linux(shown)):
            print("Made the page at /downloads/linux")
    elif os.path.exists(path):
        os.remove(path)


def save(options):
    """Fill a drive with what this box has: the lists as Ubuntu signed them, and the packages."""
    state, wanted = load(), versions(settings())
    if not os.path.isdir(options.drive):
        sys.exit("There's no folder at %s." % options.drive)
    if not state:
        sys.exit("This box has no packages yet. Run this first: sudo offline-linux-packages update")
    for name, one in wanted.items():
        if name not in state:
            sys.exit("This box doesn't have %s yet. Run this first: sudo offline-linux-packages update" % one["title"])
        try:
            count = apt_client.Apt(one, STATE, HERE + "/keys").save(options.drive, "%s/apt/%s" % (WWW, one["folder"]), state[name]["files"])
        except apt_client.Problem as problem:
            sys.exit(str(problem))
        print("%s: copied %s" % (one["title"], size(count)))
    print("The drive is ready. On the other box: sudo offline-linux-packages update --from DRIVE")


def main():
    parser = argparse.ArgumentParser(prog="offline-linux-packages", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("update")
    one.add_argument("--from", dest="drive", metavar="DRIVE")
    one.add_argument("--yes", action="store_true")
    one.add_argument("--sizes", action="store_true")
    commands.add_parser("save").add_argument("drive", metavar="DRIVE")
    commands.add_parser("page")
    options = parser.parse_args()
    if not ROOT and os.geteuid() != 0:
        sys.exit("Please run it with sudo.")
    if options.command == "update":
        update(options)
    elif options.command == "save":
        save(options)
    else:
        make_page(settings(), load())


if __name__ == "__main__":
    main()
