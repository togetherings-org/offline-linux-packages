#!/usr/bin/env bash
# Puts Offline Linux packages on an Internet-in-a-Box (IIAB): the "offline-linux-packages" command, and the web server's
# section for /downloads/linux and /apt. Safe to run again. It downloads no packages: "sudo offline-linux-packages update"
# does. See README.md.
#
#   sudo ./install.sh            install or update it
#   sudo ./install.sh --remove   take it away, with the packages and this box's signing key
#
# Test mode: OFFLINE_LINUX_ROOT=/some/folder ./install.sh writes everything under that folder, and reloads nothing.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="${OFFLINE_LINUX_ROOT:-}"
root="${root%/}"
program=/usr/local/lib/offline-linux-packages
command=/usr/local/bin/offline-linux-packages
www=/library/www/offline-linux-packages
settings=/etc/offline-linux-packages/settings.conf
nginx=/etc/nginx/conf.d/offline-linux-packages.conf
remove=no
changed=0

case ${1:-} in
    "") ;;
    --remove) remove=yes ;;
    *) sed -n '2,10s/^# \{0,1\}//p' "$0"; exit 2 ;;
esac
if [[ -z $root && $EUID -ne 0 ]]; then
    echo "Please run: sudo $0 $*" >&2
    exit 1
fi
if [[ ! -f $root/etc/iiab/install-flags/iiab-complete ]]; then
    echo "IIAB isn't installed here, or its installer hasn't finished. Install IIAB first." >&2
    exit 1
fi

say() {
    echo "  $1"
    changed=1
}

# put FROM TO MODE: copy a file, only if it's missing or different.
put() {
    if cmp -s "$1" "$root$2" && [[ $(stat -c %a "$root$2") == "$3" ]]; then return; fi
    install -D -m "$3" "$1" "$root$2"
    say "wrote $2"
}

# take PATH: remove a file or folder of ours, if it's there.
take() {
    if [[ -e $root$1 ]]; then
        rm -rf "${root:?}$1"
        say "removed $1"
    fi
}

# The web server only gets a file that it accepts: if it refuses the new one, the old one comes back.
nginx_apply() {
    if [[ -n $root ]]; then return; fi
    if ! nginx -t -q; then
        if [[ -f $kept/nginx ]]; then cp "$kept/nginx" "$nginx"; else rm -f "$nginx"; fi
        echo "The web server doesn't accept our settings, so its files are back as they were." >&2
        exit 1
    fi
    if systemctl is-active -q nginx; then systemctl reload nginx; fi
}

if [[ $remove == no ]]; then
    echo "Offline Linux packages $(cat "$here/VERSION")${root:+ (test mode, in $root)}"
else
    echo "Taking Offline Linux packages away:"
fi

kept="$(mktemp -d)"
trap 'rm -rf "$kept"' EXIT
if [[ -f $root$nginx ]]; then cp "$root$nginx" "$kept/nginx"; fi

if [[ $remove == yes ]]; then
    take "$nginx"
    nginx_apply
    take "$command"
    take "$program"
    take "$www"
    take /var/lib/offline-linux-packages
    take /etc/offline-linux-packages
    if [[ $changed -eq 0 ]]; then
        echo "  it isn't here"
    else
        echo "Computers that were connected keep their programs. On each one: sudo apt remove 'box-packages-*'"
    fi
    exit 0
fi

# What it uses. A stock IIAB may not have gpg.
if [[ -z $root ]] && ! command -v gpg >/dev/null; then
    apt-get install -y -qq --no-install-recommends gnupg >/dev/null
    say "installed gnupg"
fi
for file in main.py apt_client.py page.py programs.toml; do
    put "$here/box/$file" "$program/$file" 644
done
for file in "$here"/box/versions/* "$here"/box/keys/*; do
    put "$file" "$program/${file#"$here"/box/}" 644
done
put "$here/VERSION" "$program/VERSION" 644
put "$here/box/offline-linux-packages.sh" "$command" 755
for file in "$here"/box/page/*; do
    put "$file" "$www/downloads/linux/assets/${file##*/}" 644
done
# The admin's file, so it's only written once.
if [[ ! -e $root$settings ]]; then put "$here/box/settings.conf" "$settings" 644; fi
put "$here/box/nginx.conf" "$nginx" 644
if ! cmp -s "$kept/nginx" "$root$nginx"; then nginx_apply; fi

OFFLINE_LINUX_ROOT="$root" python3 "$root$program/main.py" page
if [[ $changed -eq 0 ]]; then echo "  up to date"; fi
if [[ ! -f $root/var/lib/offline-linux-packages/published.json ]]; then
    echo "Next, to get the packages: sudo offline-linux-packages update"
fi
