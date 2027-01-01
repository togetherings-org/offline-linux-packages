#!/usr/bin/env python3
"""The page in a real browser, served by nginx with box/nginx.conf, from a made-up list of packages, and the settings that
the program refuses. No packages, and no internet. With SHOTS=folder, it keeps pictures of the page. With PAGE=folder (a
box's /library/www), it shows that box's page instead."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.environ.get("SHOTS")
folder = tempfile.mkdtemp()
os.chmod(folder, 0o755)
root = folder + "/box"
env = dict(os.environ, OFFLINE_LINUX_ROOT=root)
program = ["python3", root + "/usr/local/lib/offline-linux-packages/main.py"]
www = root + "/library/www/offline-linux-packages"
os.makedirs(root + "/etc/iiab/install-flags")
open(root + "/etc/iiab/install-flags/iiab-complete", "w").close()


def install():
    return subprocess.run([ROOT + "/install.sh"], env=env, check=True, capture_output=True, text=True).stdout


assert "Next, to get the packages" in install()
assert not os.path.exists(www + "/downloads/linux/index.html"), "no page before there are packages"
settings = root + "/etc/offline-linux-packages/settings.conf"
with open(settings) as f:
    first = f.read()
for wrong in ("VERSIONS=../main", "VERSIONS=ubuntu-4.10", "DESKTOPS=windows", "PROGRAMS=vlc nothing", "EXTRA=--purge", "ADDRESS=box.lan/x", "PROGRAM=vlc", "x"):
    with open(settings, "w") as f:
        f.write(first + wrong + "\n")
    done = subprocess.run([*program, "update", "--sizes"], env=env, capture_output=True, text=True)
    assert done.returncode and settings in done.stderr and "Traceback" not in done.stderr, (wrong, done.stderr)
with open(settings, "w") as f:
    f.write(first)
print("- wrong settings are refused, with the reason")

about = {"title": "A <b> & c", "en": "Does things.", "fr": "Fait des choses.", "packages": ["one", "two"], "version": "1:3.0.23+dfsg-1ubuntu2", "size": 5e6, "icon": ""}
state = {"ubuntu-26.04": {"title": "Ubuntu 26.04", "folder": "ubuntu", "suite": "resolute", "date": "2027-01-01", "files": {"pool/box/a.deb": 3},
                          "connect": {"path": "pool/box/a.deb", "package": "box-packages-1234abcd"}, "programs": {"a": about, "b": about}}}
os.makedirs(www + "/apt/ubuntu/pool/box")
with open(www + "/apt/ubuntu/pool/box/a.deb", "w") as f:
    f.write("deb")
os.makedirs(root + "/var/lib/offline-linux-packages")
with open(root + "/var/lib/offline-linux-packages/published.json", "w") as f:
    json.dump(state, f)
install()
assert "up to date" in install(), "a second run should change nothing"
if os.environ.get("PAGE"):
    shutil.rmtree(www)
    os.symlink(os.path.abspath(os.environ["PAGE"]) + "/offline-linux-packages", www)
with open(ROOT + "/box/nginx.conf", encoding="utf-8") as f:
    ours = f.read().replace("/library/www", root + "/library/www")
with open(folder + "/nginx.conf", "w", encoding="utf-8") as f:
    f.write("""%(user)s events {} pid %(d)s/pid; error_log %(d)s/error.log;
http { include /etc/nginx/mime.types; default_type text/html; access_log off;
  client_body_temp_path %(d)s/1; proxy_temp_path %(d)s/2; fastcgi_temp_path %(d)s/3; uwsgi_temp_path %(d)s/4; scgi_temp_path %(d)s/5;
  server { listen 127.0.0.1:8088; root /var/empty;
%(ours)s
  } }""" % {"d": folder, "ours": ours, "user": "user root;" if os.geteuid() == 0 else ""})
nginx = ["nginx", "-e", folder + "/error.log", "-c", folder + "/nginx.conf"]
subprocess.run(nginx, check=True)
web = "http://127.0.0.1:8088"


def get(path):
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(web + path, timeout=20) as answer:
            return answer.status, answer.headers["Content-Type"], answer.url
    except urllib.error.HTTPError as error:
        return error.code, "", ""


try:
    assert get("/downloads/linux/")[2] == web + "/downloads/linux"
    assert get("/downloads/linux/connect-ubuntu-26.04.deb")[1] == "application/vnd.debian.binary-package"
    for path in ("/downloads", "/downloads/linux/none", "/apt", "/apt/ubuntu/none", "/var/lib/offline-linux-packages/published.json"):
        assert get(path)[0] in (403, 404), path
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-proxy-server"])
        for theme, width in (("light", 1100), ("dark", 1100), ("light", 360), ("dark", 360)):
            page = browser.new_page(color_scheme=theme, viewport={"width": width, "height": 760}, locale="en-US")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("response", lambda r: r.status >= 400 and not r.url.endswith(("favicon.ico", "/downloads")) and errors.append(r.url))
            page.goto(web + "/downloads/linux")
            page.wait_for_load_state("networkidle")
            assert page.title() == "Linux programs" and page.locator("html").get_attribute("data-theme") == theme
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "too wide at %d" % width
            assert not errors, errors
            if SHOTS:
                page.screenshot(path="%s/%s-%d.png" % (SHOTS, theme, width), full_page=True)
        if not os.environ.get("PAGE"):
            assert page.get_by_text("A <b> & c").first.is_visible() and page.get_by_text("Version 3.0.23. About 5").first.is_visible()
            assert page.locator("a[href='apt:one,two']").count() == 2
        page = browser.new_page(locale="fr-FR")
        page.goto(web + "/downloads/linux")
        assert page.locator("h1").inner_text() == "Programmes Linux"
        page.get_by_role("button", name="English").click()
        assert page.locator("h1").inner_text() == "Linux programs"
        page = browser.new_context(java_script_enabled=False).new_page()
        page.goto(web + "/downloads/linux")
        assert page.locator("h1").inner_text() == "Linux programs"
        browser.close()
    print("- the page, in both themes and languages, on a computer and a phone, and without scripts")
finally:
    subprocess.run(nginx + ["-s", "stop"], check=False)
    shutil.rmtree(folder, ignore_errors=True)
print("All fine")
sys.exit(0)
