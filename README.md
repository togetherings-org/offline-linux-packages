# Offline Linux packages

Programs and updates for Linux computers, from an [Internet-in-a-Box](https://internet-in-a-box.org) (IIAB), with no internet.
The box keeps a copy of the packages that its computers need, and each update is downloaded once, not once for each computer.

- **`/downloads/linux`** is a page where people connect a computer to the box, and then install programs.
- **`/apt`** is the repository that the connected computers use by themselves.

| Version | Which computers | Room on the box |
|---|---|---|
| Ubuntu 26.04 | Xubuntu, Ubuntu, Kubuntu, Lubuntu, and Ubuntu MATE, on Intel and AMD | About 2.4 GB for Xubuntu and every program |

This repository has no packages, only what each box needs to get them: a small file for each Linux version, and a list of
programs. [What's planned](https://github.com/togetherings-org/plans/issues/89) has the rest, such as Linux Mint and Debian.

## Put it on a box

You need a box with IIAB. In a copy of this repository on the box:

```
sudo ./install.sh
sudo offline-linux-packages update
```

`update` says how much it will download, and asks before it starts. If the internet stops halfway, run it again: it carries on
from there. Then open `/downloads/linux` on the box.

| Command | What it does |
|---|---|
| `sudo offline-linux-packages update` | Gets the newest packages, and takes out old ones. Run it now and then, when the box has internet |
| `sudo offline-linux-packages update --sizes` | Only says how much there is, and how much is new |
| `sudo offline-linux-packages save DRIVE` | Fills a USB drive for boxes without internet |
| `sudo offline-linux-packages update --from DRIVE` | Gets everything from that drive |
| `sudo offline-linux-packages page` | Makes the page again |

`/etc/offline-linux-packages/settings.conf` says which Linux versions, desktops, and programs the box has. You can add any
other package from Ubuntu with `EXTRA`.

`sudo ./install.sh --remove` takes everything away, with the packages and the box's signing key.

## A box with no internet

1. Plug a USB drive into a box that has internet, and run `sudo offline-linux-packages save /media/usb0` there. The drive needs
   about 2.5 GB free.
2. Plug it into the other box, and run `sudo offline-linux-packages update --from /media/usb0`.

The drive carries Ubuntu's own signed lists, so the other box refuses a package or a list that someone has changed, whoever
made the drive. Both boxes need the same settings, or the second one leaves out what the drive doesn't have.

## On the computers

People open a small setup file from the page, once. It's an ordinary package that adds the box's address and its key. From
then on:

- **Programs install with everything they need,** from the page, or with `sudo apt install`.
- **Updates come from the box,** and from the internet too when the computer has it. When both have the same version, it comes
  from the box.
- **The computer only accepts what the box signed.** Each box makes a key of its own, which never leaves it.
- **Another box:** open that box's setup file too. Two boxes with different names sit side by side. When both are named
  `box.lan`, the new one takes the first one's place, since apt can't have two keys for one address.
- **To disconnect it,** remove the package. The page says how.

Snaps can't come from a box. That's why Firefox here is Mozilla's own, and not Ubuntu's.

## More

- [docs/how-it-works.md](docs/how-it-works.md): how the box chooses, checks, and offers packages, and why it's made this way
- [docs/versions.md](docs/versions.md): how to add a program or a Linux version

## Tests

```
python3 tests/page.py        # the page and the settings (nginx, and Playwright's Chromium)
sudo python3 tests/real.py   # real packages, and a real Ubuntu system (debootstrap, nginx, and the internet)
```

## License

[MIT](LICENSE), for what's in this repository. Each package has its own license. Ubuntu and the programs' names and pictures
belong to their makers, who didn't make or endorse this.
