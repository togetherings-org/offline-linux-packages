"""What a Linux version needs, chosen and checked by apt itself, and getting it.

apt runs here as if on an empty computer of that version: with files of its own, apart from the box's. So its usual rules say
which packages a program needs, and it checks the lists against their makers' key, exactly as on a real one. The lists name
each package's checksum, which fetch() checks. Nothing is ever installed on the box.
"""
import concurrent.futures
import hashlib
import http.client
import os
import re
import shutil
import subprocess
import tarfile
import threading
import time
import urllib.parse
import urllib.request

ON_DRIVE = "offline-linux-packages"  # the folder on a drive


class Problem(Exception):
    """Something that the person running this should read."""


class Apt:
    def __init__(self, one, state, keys, drive=None):
        """one: a version, from main.versions(). drive: where a drive is, instead of the internet."""
        self.one, self.state, self.keys = one, state, keys
        self.drive = os.path.join(os.path.abspath(drive), ON_DRIVE) if drive else None
        self.home = "%s/apt/%s" % (state, one["name"])
        self.packages, self.groups = {}, {}

    # --- Setting it up ---

    def key(self, source):
        """The file with a source's key. Ours are beside this program. Others are fetched once, and have to be the right one."""
        if "key" in source:
            return "%s/%s" % (self.keys, source["key"])
        kept = "%s/keys/%s.asc" % (self.state, source["fingerprint"])
        if os.path.exists(kept):
            return kept
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        try:
            if self.drive:
                shutil.copyfile("%s/keys/%s.asc" % (self.drive, source["fingerprint"]), kept + ".new")
            else:
                with urllib.request.urlopen(source["key_address"], timeout=30) as answer, open(kept + ".new", "wb") as f:
                    f.write(answer.read(1 << 20))
        except OSError as error:
            raise Problem("Couldn't get the key for %s: %s" % (source["address"], error)) from error
        shown = subprocess.run(["gpg", "--batch", "--no-tty", "--show-keys", "--with-colons", kept + ".new"], capture_output=True, text=True).stdout
        if len(re.findall("^pub:", shown, re.M)) != 1 or re.findall(r"^fpr:+([0-9A-F]{40}):", shown, re.M)[:1] != [source["fingerprint"]]:
            os.remove(kept + ".new")
            raise Problem("The key for %s isn't the one that we know, so nothing from there can be trusted." % source["address"])
        os.chmod(kept + ".new", 0o644)
        os.replace(kept + ".new", kept)
        return kept

    def prepare(self):
        for folder in ("state/lists/partial", "cache/archives/partial", "empty"):
            os.makedirs("%s/%s" % (self.home, folder), exist_ok=True)
        open(self.home + "/status", "w").close()  # no packages: an empty computer
        with open(self.home + "/sources", "w", encoding="utf-8") as f:
            for name, source in self.one["sources"].items():
                f.write("Types: deb\nURIs: %s\nSuites: %s\nComponents: %s\nArchitectures: %s\nSigned-By: %s\n%s\n" % (
                    self.address(name), " ".join(source["suites"]), " ".join(source["components"]), self.one["architecture"], self.key(source),
                    # A drive's lists can be old, and the box's clock wrong.
                    "Check-Valid-Until: no\nCheck-Date: no\n" if self.drive else ""))
        with open(self.home + "/preferences", "w", encoding="utf-8") as f:
            for packages in self.one["pinned"].values():
                # Mozilla's Firefox, which always has "~build" in its version, in place of Ubuntu's, which is only a pointer to
                # a snap and has a higher number.
                f.write("Package: %s\nPin: version *~build*\nPin-Priority: 1000\n\n" % " ".join(packages))
        with open(self.home + "/apt.conf", "w", encoding="utf-8") as f:
            f.write("""Dir::Etc "%(h)s/empty"; Dir::Etc::main "/dev/null"; Dir::Etc::parts "/dev/null";
Dir::Etc::sourcelist "%(h)s/sources.sources"; Dir::Etc::sourceparts "%(h)s/empty";
Dir::Etc::preferences "%(h)s/preferences"; Dir::Etc::preferencesparts "%(h)s/empty";
Dir::State "%(h)s/state"; Dir::State::status "%(h)s/status"; Dir::Cache "%(h)s/cache";
APT::Architecture "%(a)s"; APT::Architectures { "%(a)s"; }; APT::Sandbox::User "root";
APT::Install-Recommends "true"; APT::Install-Suggests "false"; APT::Get::Assume-Yes "true";
Acquire::Languages "none"; Acquire::GzipIndexes "true"; Acquire::Retries "3"; APT::Update::Error-Mode "any";
""" % {"h": self.home, "a": self.one["architecture"]})
        os.replace(self.home + "/sources", self.home + "/sources.sources")

    def address(self, name):
        if self.drive:
            return "copy:" + urllib.parse.quote("%s/%s/%s" % (self.drive, self.one["name"], name))
        return self.one["sources"][name]["address"]

    def run(self, *command):
        return subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              env=dict(os.environ, APT_CONFIG=self.home + "/apt.conf", LC_ALL="C", DEBIAN_FRONTEND="noninteractive"))

    def lists(self):
        """apt's lists: (the file, its source's address, its address)."""
        found = self.run("apt-get", "indextargets", "--format", "$(FILENAME)|$(REPO_URI)|$(URI)", "Created-By: Packages")
        return [line.split("|") for line in found.stdout.splitlines()]

    # --- Choosing ---

    def choose(self, groups):
        """Get the newest lists, then ask apt what each group of packages needs: fills in packages and groups."""
        if self.drive and not os.path.isdir("%s/%s" % (self.drive, self.one["name"])):
            raise Problem("This drive doesn't have %s. On a box with internet, run: sudo offline-linux-packages save DRIVE" % self.one["title"])
        self.prepare()
        done = self.run("apt-get", "update")
        if done.returncode:
            raise Problem("Couldn't get the lists for %s:\n%s" % (self.one["title"], "\n".join(
                "  " + line for line in (done.stderr or done.stdout).splitlines()[:8])))
        known = self.read_lists()
        for group, names in groups.items():
            asked = self.run("apt-get", "install", "--print-uris", *names)
            if asked.returncode:
                why = " ".join(line[3:] for line in asked.stderr.splitlines() if line.startswith("E: "))
                # Programs come and go between releases. The rest of a desktop doesn't make sense without all of it.
                if group.startswith("desktop "):
                    raise Problem("%s can't be put together from these lists: %s" % (group, why))
                print("  leaving out %s: %s" % (group.split(" ", 1)[1], why))
                continue
            self.groups[group] = []
            for address in re.findall(r"^'([^']+)' ", asked.stdout, re.M):
                package = known[urllib.parse.unquote(address)]
                self.packages[package["path"]] = package
                self.groups[group].append(package["path"])
        return self.packages

    def usual(self, names):
        """The places of what a small install has already, if it's among what this box offers."""
        asked, here = self.run("apt-get", "install", "--print-uris", *names).stdout, {
            urllib.parse.unquote(p["address"]): p["path"] for p in self.packages.values()}
        return {here.get(urllib.parse.unquote(address)) for address in re.findall(r"^'([^']+)' ", asked, re.M)}

    def read_lists(self):
        """Every package in the lists, by its address. Its "path" is where it goes in the box's repository."""
        names = {self.address(name).rstrip("/"): name for name in self.one["sources"]}
        known = {}
        for file, base, _ in self.lists():
            base = base.rstrip("/")
            text = self.run("/usr/lib/apt/apt-helper", "cat-file", file)
            if text.returncode:
                raise Problem("Couldn't read %s" % file)
            for lines in text.stdout.split("\n\n"):
                fields = dict(re.findall(r"^(Package|Version|Filename|Size|SHA256): (.*)$", lines, re.M))
                if "Filename" not in fields or "SHA256" not in fields:
                    continue
                inside = os.path.normpath(fields["Filename"])
                if inside.startswith(("/", "..")):
                    raise Problem("%s has a package outside its folder: %s" % (base, inside))
                address = base + "/" + fields["Filename"]
                known[urllib.parse.unquote(address)] = {
                    "package": fields["Package"], "version": fields["Version"], "size": int(fields["Size"]), "sha256": fields["SHA256"],
                    "address": address, "lines": lines.strip("\n"), "inside": inside, "path": "pool/%s/%s" % (names[base], re.sub("^pool/", "", inside))}
        return known

    # --- Filling a drive ---

    def save(self, drive, base, files):
        """Copy the lists, as their makers signed them, and the packages. Returns how much was new."""
        self.drive = None
        self.prepare()
        place = "%s/%s/%s" % (os.path.abspath(drive), ON_DRIVE, self.one["name"])
        known = {p["path"]: p for p in self.read_lists().values()}
        lost = [path for path in files if not path.startswith("pool/box/") and path not in known]
        if lost:
            raise Problem("The lists on this box are newer than its packages. Run this first: sudo offline-linux-packages update")
        copies = []
        for file, source, address in self.lists():
            name = next(n for n in self.one["sources"] if self.address(n).rstrip("/") == source.rstrip("/"))
            inside = urllib.parse.unquote(address[len(source):]).lstrip("/")
            suite = inside.split("/")[1]
            # apt keeps lists packed in a way of its own. Unpacked, each is the file whose checksum its maker signed.
            target = "%s/%s/%s" % (place, name, inside)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as f:
                subprocess.run(["/usr/lib/apt/apt-helper", "cat-file", file], stdout=f, check=True)
            copies.append((target, target))
            signed = re.sub("_dists_%s_.*" % re.escape(suite), "_dists_%s_InRelease" % suite, file)
            copies.append((signed, "%s/%s/dists/%s/InRelease" % (place, name, suite)))
        for path in files:
            if path in known:
                copies.append(("%s/%s" % (base, path), "%s/%s/%s" % (place, path.split("/")[1], known[path]["inside"])))
        for source in self.one["sources"].values():
            if "fingerprint" in source:
                copies.append((self.key(source), "%s/%s/keys/%s.asc" % (os.path.abspath(drive), ON_DRIVE, source["fingerprint"])))
        fresh = [(a, b) for a, b in copies if a != b and ("/pool/" not in b or not os.path.exists(b) or os.path.getsize(a) != os.path.getsize(b))]
        need = sum(os.path.getsize(a) for a, _ in fresh)
        if need > shutil.disk_usage(drive).free:
            raise Problem("There isn't enough room on the drive: it needs %d MB." % (need / 1e6))
        for a, b in fresh:
            os.makedirs(os.path.dirname(b), exist_ok=True)
            shutil.copyfile(a, b + ".part")
            os.replace(b + ".part", b)
        # What this box doesn't have any more goes from the drive too. Only in our own folder there.
        keep = {b for _, b in copies}
        for folder, _, names in os.walk(place):
            for name in names:
                if os.path.join(folder, name) not in keep:
                    os.remove(os.path.join(folder, name))
        os.sync()
        return need


# --- Getting the files ---

def fetch(missing):
    """Get each package to its place: {path: package}. Carries on with one that was cut off, and checks every one."""
    total, got, lock = sum(p["size"] for p in missing.values()), [0, 0], threading.Lock()

    def count(amount):
        with lock:
            got[0] += amount
            part = got[0] * 20 // max(1, total)
            if part > got[1] and total > 20e6:
                got[1] = part
                print("  %d%% of %d MB" % (min(100, part * 5), total / 1e6), flush=True)

    def one(path, package):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        part, why = path + ".part", ""
        for attempt in range(4):
            start = os.path.getsize(part) if os.path.exists(part) else 0
            try:
                if start < package["size"]:
                    # apt's name for a folder on this computer is "copy:".
                    request = urllib.request.Request(re.sub("^copy:", "file:", package["address"]), headers={"Range": "bytes=%d-" % start} if start else {})
                    with urllib.request.urlopen(request, timeout=60) as answer:
                        again = start and getattr(answer, "status", 200) == 206
                        with open(part, "ab" if again else "wb") as f:
                            while block := answer.read(1 << 18):
                                f.write(block)
                                count(len(block))
                digest = hashlib.sha256()
                with open(part, "rb") as f:
                    while block := f.read(1 << 20):
                        digest.update(block)
                if digest.hexdigest() == package["sha256"]:
                    os.chmod(part, 0o644)
                    os.replace(part, path)
                    return
                if os.path.getsize(part) >= package["size"]:
                    os.remove(part)
                why = "it isn't the file in the signed list"
            except (OSError, http.client.HTTPException) as error:
                why = str(error)
            time.sleep(attempt)
        raise Problem("Couldn't get %s: %s" % (os.path.basename(path), why))

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        waiting = [pool.submit(one, path, package) for path, package in missing.items()]
        try:
            for done in concurrent.futures.as_completed(waiting):
                done.result()
        except Problem:
            pool.shutdown(cancel_futures=True)
            raise


def picture(package, name):
    """The picture called NAME in a package: (ending, its bytes), or None. The largest one up to 256 pixels."""
    best = (0, None)
    with subprocess.Popen(["dpkg-deb", "--fsys-tarfile", package], stdout=subprocess.PIPE) as process:
        with tarfile.open(fileobj=process.stdout, mode="r|") as tar:
            for member in tar:
                found = re.search(r"/(?:(\d+)x\d+/apps/|(scalable)/apps/|pixmaps/|icons/(?:default/)?|images/)?%s\.(png|svg)$" % re.escape(name), member.name)
                if not found or not member.isfile() or member.size > 500_000:
                    continue
                score = 300 if found.group(2) else int(found.group(1) or 1)
                if score <= 300 and score > best[0]:
                    best = (score, (found.group(3), tar.extractfile(member).read()))
        process.stdout.read()
    return best[1]
