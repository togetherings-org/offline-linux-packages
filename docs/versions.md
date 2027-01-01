# Adding a program or a Linux version

## A program

Each program is a section of `box/programs.toml`. Its name is what the setting `PROGRAMS` uses.

| Line | What it's for |
|---|---|
| `title` | The program's name, as its makers write it |
| `en`, `fr` | What it's for, in one or two short sentences |
| `packages` | The packages to install, the main one first. Everything they need comes by itself |
| `icon` | The package that its picture is in, and the picture's name, without the ending |
| `source` | Only for a program from another place than the Linux version's own, such as Mozilla |

Check the names with `sudo offline-linux-packages update --sizes`, which says when one isn't there.

## A Linux version

Each one is a file in `box/versions`, and the file's name is what the setting `VERSIONS` uses.

| Line | What it's for |
|---|---|
| `title`, `also` | Its name on the page, and other names for the same system |
| `folder` | Its address: `ubuntu` is `/apt/ubuntu`. Ubuntu's versions share one. Debian's packages must never be in Ubuntu's folder |
| `suite`, `version`, `architecture` | Its code name, number, and processor type |
| `system` | What every computer needs, such as the kernel |
| `usual` | What a small install has already, to work out how much a program downloads |
| `[desktops]` | The desktops that the setting `DESKTOPS` chooses from |
| `[sources.NAME]` | Where its packages come from, and the key that signs them: a file in `box/keys`, or an address and a fingerprint |

Get a key from its maker's own package or page, and check its fingerprint in a second place. Try a new version on a real or
virtual computer before a release: each one is work to keep testing, so add one only when someone will use it.
