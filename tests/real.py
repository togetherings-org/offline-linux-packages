#!/usr/bin/env python3
"""The whole thing with real packages: a stand-in box gets them from Ubuntu, and a real Ubuntu 26.04 system that can only
reach the box connects to it and installs programs. Then the same for a second box with no internet, from a drive. It also
tries packages and lists that someone has changed, which everything has to refuse.

Needs root, debootstrap, nginx, and the internet. Downloads about 250 MB. TESTS_WORK keeps the small Ubuntu system for next
time. TESTS_FIREFOX=no leaves Firefox out, where Mozilla's server can't be reached. With SHOTS=folder, it keeps the page.
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.environ.get("TESTS_WORK") or tempfile.mkdtemp()
FIREFOX = os.environ.get("TESTS_FIREFOX") != "no"
OFFLINE = {"http_proxy": "http://127.0.0.1:1", "https_proxy": "http://127.0.0.1:1", "no_proxy": "box.lan,127.0.0.1"}
temp = tempfile.mkdtemp()
os.chmod(temp, 0o755)
checks = 0


def run(*command, ok=True, env=None, **more):
    done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=dict(os.environ, LC_ALL="C.UTF-8", **(env or {})), **more)
    if ok is not None and (done.returncode == 0) != ok:
        sys.exit("%s should have %s:\n%s" % (" ".join(command), "worked" if ok else "failed", done.stdout[-3000:]))
    return done.stdout


def check(right, what, shown=""):
    global checks
    checks += 1
    if not right:
        sys.exit("wrong: %s\n%s" % (what, shown[-3000:]))


class Box:
    def __init__(self, name):
        self.root = "%s/%s" % (temp, name)
        os.makedirs(self.root + "/etc/iiab/install-flags")
        open(self.root + "/etc/iiab/install-flags/iiab-complete", "w").close()
        self.www = self.root + "/library/www/offline-linux-packages"
        self.repository = self.www + "/apt/ubuntu"
        run(ROOT + "/install.sh", env={"OFFLINE_LINUX_ROOT": self.root})

    def set(self, **lines):
        path = self.root + "/etc/offline-linux-packages/settings.conf"
        with open(path) as f:
            text = f.read()
        for key, value in lines.items():
            text = re.sub("^%s=.*$" % key, "%s=%s" % (key, value), text, flags=re.M)
        with open(path, "w") as f:
            f.write(text)

    def do(self, *args, ok=True, env=None):
        return run("python3", self.root + "/usr/local/lib/offline-linux-packages/main.py", *args, ok=ok, env=dict({"OFFLINE_LINUX_ROOT": self.root}, **(env or {})))


class Client:
    """A real Ubuntu 26.04 system. Its official sources can't be reached."""
    def __init__(self, name):
        self.root = "%s/%s" % (temp, name)
        base = WORK + "/ubuntu-26.04"
        if not os.path.exists(base + "/done"):
            shutil.rmtree(base, ignore_errors=True)
            # Every Ubuntu release uses the same script there, and an older debootstrap doesn't know the newest one's name.
            run("debootstrap", "--variant=minbase", "--keyring=%s/box/keys/ubuntu.gpg" % ROOT, "resolute", base,
                "http://archive.ubuntu.com/ubuntu", "/usr/share/debootstrap/scripts/gutsy")
            open(base + "/done", "w").close()
        run("cp", "-a", base, self.root)
        self.write("/etc/hosts", "127.0.0.1 localhost box.lan\n")
        self.write("/etc/apt/sources.list", "")
        self.official("http://127.0.0.1:1/ubuntu")
        self.write("/etc/apt/apt.conf.d/99test", 'APT::Sandbox::User "root"; Acquire::Retries "0";\n')

    def write(self, path, text):
        with open(self.root + path, "w") as f:
            f.write(text)

    def official(self, address):
        """Ubuntu's own sources, in the file where a new Ubuntu 26.04 has them."""
        self.write("/etc/apt/sources.list.d/ubuntu.sources", "Types: deb\nURIs: %s\nSuites: resolute\nComponents: main\n"
                   "Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n" % address)

    def do(self, *command, ok=True, env=None):
        clean = {k: "" for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY")}
        return run("chroot", self.root, *command, ok=ok, env=dict(clean, DEBIAN_FRONTEND="noninteractive", PATH="/usr/sbin:/usr/bin:/sbin:/bin", TMPDIR="/tmp",
                                                                              **(dict(env, no_proxy="box.lan") if env else {})))

    def connect(self, box):
        shutil.copy(box.www + "/downloads/linux/connect-ubuntu-26.04.deb", self.root + "/tmp/connect.deb")
        return self.do("apt-get", "install", "-y", "/tmp/connect.deb")


def serve(box):
    with open(ROOT + "/box/nginx.conf", encoding="utf-8") as f:
        ours = f.read().replace("/library/www", box.root + "/library/www")
    with open(temp + "/nginx.conf", "w", encoding="utf-8") as f:
        f.write("""user root; pid %s/pid; error_log %s/error.log; events {}
http { include /etc/nginx/mime.types; default_type text/html; access_log %s/access.log; server { listen 127.0.0.1:80; server_name box.lan; root /var/empty;
%s
} }""" % (temp, temp, temp, ours))
    run("nginx", "-c", temp + "/nginx.conf", *(["-s", "reload"] if os.path.exists(temp + "/pid") else []))


def main():
    wanted = "drawing" + (" firefox" if FIREFOX else "")
    first = Box("first")
    first.set(DESKTOPS="", PROGRAMS=wanted, EXTRA="hello no-such-package")
    said = first.do("update", "--yes")
    check("leaving out no-such-package" in said, "it should say what it leaves out", said)
    again = first.do("update")
    check("To download: nothing" in again and "are ready" not in again, "a second update should change nothing", again)
    serve(first)
    print("- a box gets packages from Ubuntu, and a second update changes nothing")

    laptop = Client("laptop")
    laptop.do("apt-get", "update", ok=None)
    laptop.do("apt-get", "install", "-y", "hello", ok=False)
    laptop.connect(first)
    said = laptop.do("apt-get", "update", ok=None)
    check("http://box.lan/apt/ubuntu resolute" in said and "NO_PUBKEY" not in said and "not signed" not in said, "apt should trust the box's list", said)
    laptop.do("apt-get", "install", "-y", "hello", "drawing")
    check("Hello" in laptop.do("hello"), "hello should run")
    check(os.path.exists(laptop.root + "/usr/bin/drawing"), "Drawing should be installed")
    print("- a real Ubuntu system connects, and installs programs from the box alone")
    if FIREFOX:
        said = laptop.do("apt-cache", "policy", "firefox")
        check("~build" in re.search("Candidate: (.*)", said).group(1), "Firefox should be Mozilla's", said)
        laptop.do("apt-get", "install", "-y", "firefox")
        # Its own parts are in its own folder.
        said = laptop.do("env", "LD_LIBRARY_PATH=/usr/lib/firefox", "ldd", "/usr/lib/firefox/libxul.so")
        lost = [line.strip() for line in said.splitlines() if "not found" in line]
        check("libgtk-3" in said and not lost, "Firefox should have everything it needs", "\n".join(lost))
        # This small system has no /proc or home folder of its own, which Firefox wants.
        run("mount", "-t", "proc", "proc", laptop.root + "/proc")
        try:
            said = laptop.do("env", "HOME=/tmp", "firefox", "--version", ok=None)
        finally:
            run("umount", laptop.root + "/proc")
        check("Mozilla Firefox" in said, "Firefox should run", said)
        print("- Firefox from Mozilla, and not Ubuntu's snap")

    # With the same version on the box and on the internet, it comes from the box.
    laptop.official("http://archive.ubuntu.com/ubuntu")
    online = {k: v for k, v in os.environ.items() if k.lower() in ("http_proxy", "https_proxy")}
    laptop.do("apt-get", "update", env=online)
    said = laptop.do("apt-cache", "policy", "hello")
    check("box.lan" in said and "archive.ubuntu.com" in said, "both places should have it", said)
    laptop.do("apt-get", "clean")
    said = laptop.do("apt-get", "install", "--reinstall", "--print-uris", "-y", "hello")
    check("http://box.lan/" in said and "archive.ubuntu.com" not in said, "it should come from the box", said)
    print("- what the box has comes from the box, also when there's internet")

    package = glob.glob(first.repository + "/pool/ubuntu/main/h/hello/hello_*.deb")[0]
    laptop.do("rm", "/etc/apt/sources.list.d/ubuntu.sources")
    laptop.do("apt-get", "remove", "-y", "hello")
    laptop.do("apt-get", "clean")
    with open(package, "rb") as f:
        good = f.read()
    with open(package, "wb") as f:
        f.write(good[:-4] + b"bad!")
    said = laptop.do("apt-get", "install", "-y", "hello", ok=False)
    check("Hash Sum mismatch" in said, "a changed package should be refused", said)
    with open(package, "wb") as f:
        f.write(good)
    lists = first.repository + "/dists/resolute"
    shutil.copytree(lists, temp + "/lists")
    with open(lists + "/InRelease") as f:
        signed = f.read()
    with open(lists + "/InRelease", "w") as f:
        f.write(signed.replace("Origin: Offline", "Origin: Offlime"))
    said = laptop.do("apt-get", "update", ok=None)
    check(re.search("isn't signed|not signed|[Ss]ignature|BADSIG", said), "a changed list should be refused", said)
    shutil.rmtree(lists)
    shutil.move(temp + "/lists", lists)
    said = laptop.do("apt-get", "update")
    print("- changed packages and lists are refused")

    other = Client("other")
    other.write("/etc/os-release", 'PRETTY_NAME="Ubuntu 24.04"\nVERSION_CODENAME=noble\n')
    shutil.copy(first.www + "/downloads/linux/connect-ubuntu-26.04.deb", other.root + "/tmp/connect.deb")
    said = other.do("dpkg", "-i", "/tmp/connect.deb", ok=False)
    check("This file is for Ubuntu 26.04, and this computer has Ubuntu 24.04" in said, "another version should be refused", said)
    print("- the setup file refuses another Linux version")

    drive = temp + "/drive"
    os.mkdir(drive)
    second = Box("second")
    second.set(DESKTOPS="", PROGRAMS=wanted, EXTRA="hello")
    check("doesn't have Ubuntu 26.04" in second.do("update", "--from", drive, ok=False, env=OFFLINE), "an empty drive")
    first.do("save", drive)
    said = first.do("save", drive)
    second.do("update", ok=False, env=OFFLINE)
    check(not os.path.exists(second.www + "/apt"), "a failed update should leave nothing")
    on_drive = glob.glob(drive + "/offline-linux-packages/ubuntu-26.04/ubuntu/pool/main/h/hello/hello_*.deb")[0]
    with open(on_drive, "wb") as f:
        f.write(good[:-4] + b"bad!")
    said = second.do("update", "--from", drive, ok=False, env=OFFLINE)
    check("isn't the file in the signed list" in said, "a changed package on a drive should be refused", said)
    with open(on_drive, "wb") as f:
        f.write(good)
    signed_by_ubuntu = drive + "/offline-linux-packages/ubuntu-26.04/ubuntu/dists/resolute/InRelease"
    with open(signed_by_ubuntu) as f:
        text = f.read()
    with open(signed_by_ubuntu, "w") as f:
        f.write(text.replace("Label: Ubuntu", "Label: Ubumtu"))
    said = second.do("update", "--from", drive, ok=False, env=OFFLINE)
    check("Nothing has changed" in said, "a changed list on a drive should be refused", said)
    with open(signed_by_ubuntu, "w") as f:
        f.write(text)
    second.do("update", "--from", drive, env=OFFLINE)
    serve(second)
    far = Client("far")
    far.connect(second)
    far.do("apt-get", "update", ok=None)
    far.do("apt-get", "install", "-y", "hello")
    check("Hello" in far.do("hello"), "hello should run there too")
    print("- a box with no internet, from a drive, which is refused when someone has changed it")

    def boxes():
        return laptop.do("sh", "-c", "ls /etc/apt/sources.list.d/00-box-packages-*").count("\n")
    # Another box with the same name takes the first one's place. One with another name sits beside it.
    laptop.connect(second)
    check(boxes() == 1, "only one box named box.lan")
    laptop.do("apt-get", "update")
    second.set(ADDRESS="other.lan")
    second.do("update", "--from", drive, env=OFFLINE)
    laptop.write("/etc/hosts", "127.0.0.1 localhost box.lan other.lan\n")
    laptop.connect(first)
    laptop.connect(second)
    check(boxes() == 2, "two boxes with different names")
    check("http://other.lan/apt/ubuntu resolute" in laptop.do("apt-get", "update", ok=None), "the second box's own name")
    laptop.do("sh", "-c", "apt-get remove -y 'box-packages-*'")
    check("00-box" not in laptop.do("ls", "/etc/apt/sources.list.d"), "disconnecting")
    laptop.do("dpkg", "--status", "drawing")
    print("- connecting to two boxes, and disconnecting")

    first.set(EXTRA="")
    first.do("update")
    check(os.path.exists(package), "an old package should stay until the next update")
    first.set(PROGRAMS="drawing", EXTRA="cowsay")
    first.do("update", "--yes")
    check(not os.path.exists(package), "then it should go")
    if os.environ.get("SHOTS"):
        shutil.copytree(first.www, os.environ["SHOTS"] + "/www", dirs_exist_ok=True)
    said = run(ROOT + "/install.sh", "--remove", env={"OFFLINE_LINUX_ROOT": first.root})
    check(not [f for f in glob.glob(first.root + "/**", recursive=True) if "offline-linux" in f], "taking it away", said)
    print("- old packages go, and taking it all away")


try:
    main()
finally:
    if os.path.exists(temp + "/pid"):
        subprocess.run(["nginx", "-c", temp + "/nginx.conf", "-s", "stop"], check=False)
    shutil.rmtree(temp, ignore_errors=True)
print("All fine: %d checks" % checks)
