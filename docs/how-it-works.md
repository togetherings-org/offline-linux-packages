# How it works

## On the box

1. **Choosing.** `box/apt_client.py` runs the box's own `apt` as if on an empty computer with the Linux version that we want:
   with files of its own in `/var/lib/offline-linux-packages/apt`, apart from the box's. It asks apt what each desktop and
   program needs, so apt's usual rules decide. Nothing is installed on the box, and its processor type doesn't matter: a
   Raspberry Pi can do this for Intel computers.
2. **Checking.** apt checks each list against its maker's key (`box/keys`, or one with a known fingerprint). The lists name each
   package's checksum, and every download is checked against it.
3. **Offering.** `box/main.py` writes a list of only the chosen packages, signed with the box's key, and puts it in place in one
   move. Packages that aren't needed any more stay until the next update, for computers that read the last list.

Only the newest version of each package is kept. If anything fails, computers still get what the box had.

**Why not Ubuntu's own list?** It names every package there is, so computers would ask the box for ones that it doesn't have.

**Why not aptly?** It was the plan at first. But it looks for what a program needs inside one list at a time, and Ubuntu has
three (the release, updates, and security), so updates to shared parts could be missed. apt looks at them together, is on every
box already, and can also read a drive with Ubuntu's signed lists.

## On a computer

The setup file is a package named `box-packages-` and the end of the box's key. It has:

- the box's address, in `/etc/apt/sources.list.d/00-box-packages-….sources`. `00` puts it before Ubuntu's own file, so a version
  that both have comes from the box. It has no higher priority on purpose: apt would then keep the box's older version when the
  internet has a newer one.
- the box's key, for that address only.
- a rule for Firefox, because the number of Ubuntu's snap version is higher than Mozilla's.

It refuses another Linux version, and another processor type. It's in the repository too, so computers get a new one when the
box's settings change.

`/apt/ubuntu` is the address that every connected computer has saved. **It must never change.**

## Not yet

- The program stores in some Linux versions (such as GNOME Software) show a program only when they have a description of it,
  which the box doesn't offer yet. The page, `apt`, and Synaptic work.
- The Install buttons use `apt:` links, which Xubuntu has a program for (AptURL). Where nothing happens, people type the line
  under the button.
