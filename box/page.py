"""The page at /downloads/linux, in English and French. Everything that comes from a package or a setting is escaped."""
from html import escape


def both(en, fr, tag="span", name=""):
    name = ' class="%s"' % name if name else ""
    return '<%s%s lang="en">%s</%s><%s%s lang="fr">%s</%s>' % (tag, name, en, tag, tag, name, fr, tag)


def size(count, fr=False):
    if count >= 1e9:
        number = "%.1f" % (count / 1e9)
        return number.replace(".", ",") + "&nbsp;Go" if fr else number + "&nbsp;GB"
    return "%d&nbsp;%s" % (max(1, round(count / 1e6)), "Mo" if fr else "MB")


SHELL = """<!DOCTYPE html>
<!-- Offline Linux packages (github.com/togetherings-org/offline-linux-packages): made by "offline-linux-packages update".
     Changes here are lost. -->
<html lang="en" data-title-en="Linux programs" data-title-fr="Programmes Linux">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Linux programs</title>
<link rel="stylesheet" href="/downloads/linux/assets/page.css">
<script src="/downloads/linux/assets/page.js"></script>
</head>
<body>
<a class="skip" href="#main">%(skip)s</a>
<nav><div><a href="/home/">%(home)s</a> <a id="up" href="/downloads" hidden>%(up)s</a></div>
<button class="language" type="button" lang="en" data-language="fr" hidden><span lang="">Français</span></button><button class="language" type="button" lang="fr" data-language="en" hidden><span lang="">English</span></button></nav>
<main id="main" tabindex="-1">
<h1>%(title)s</h1>
%(body)s
</main>
</body>
</html>
"""


def names(words, last):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + (", " if last == "and" and len(words) > 2 else " ") + last + " " + words[-1]


def program(name, about):
    install = "sudo apt install " + " ".join(about["packages"])
    return ('<li>%s<div><h3>%s</h3>%s%s<a class="go" href="apt:%s">%s</a><br><code class="line">%s</code></div></li>' % (
        '<img class="icon" src="/downloads/linux/icons/%s" alt="">' % escape(about["icon"]) if about["icon"]
        else '<img class="icon" src="/downloads/linux/assets/linux.svg" alt="">',
        escape(about["title"]), both(escape(about["en"]), escape(about["fr"]), "p"),
        both("Version %s. About %s to download." % (escape(short(about["version"])), size(about["size"])),
             "Version %s. Environ %s à télécharger." % (escape(short(about["version"])), size(about["size"], True)), "p", "small"),
        escape(",".join(about["packages"])), both('Install<span class="heard"> %s</span>' % escape(about["title"]),
                                                 'Installer<span class="heard"> %s</span>' % escape(about["title"])), escape(install)))


def short(version):
    """A version as people know it: 3.0.23 for 1:3.0.23-1ubuntu2, and 3.3.0 for 4.~really3.3.0-1build1."""
    version = version.split(":", 1)[-1].rsplit("-", 1)[0]
    for mark in ("really",):
        version = version.split(mark)[-1]
    for mark in ("+", "~"):
        version = version.split(mark)[0]
    return version


def linux(shown):
    parts = []
    titles = [one["title"] for one in shown]
    also = [name for one in shown for name in one["also"]]
    parts.append(both(
        "Free programs and updates for computers with %s, from this box, with no internet." % escape(names(titles, "or")),
        "Des programmes gratuits et des mises à jour pour les ordinateurs sous %s, depuis cette box, sans Internet." % escape(names(titles, "ou")), "p"))
    if also:
        parts.append(both("That includes %s." % escape(names(also, "and")), "Cela comprend %s." % escape(names(also, "et")), "p", "small"))
    for one in shown:
        link, package, many = "/downloads/linux/connect-%s.deb" % one["name"], one["connect"]["package"], len(shown) > 1
        level = ' <span class="small">%s</span>' % escape(one["title"]) if many else ""
        parts.append("<h2>%s%s</h2>" % (both("1. Connect your computer to this box", "1. Connecter votre ordinateur à cette box"), level))
        parts.append(both("You do this once. You need the computer's administrator password.", "Cela se fait une seule fois. Il faut le mot de passe administrateur de l'ordinateur.", "p"))
        parts.append("<p><a class=\"go\" href=\"%s\" download>%s</a></p>" % (escape(link), both("Download the setup file", "Télécharger le fichier d'installation")))
        file = "connect-%s.deb" % one["name"]
        parts.append(both(
            "<li>Open the file, and choose Install. If it doesn't open, type this in the Terminal:<br><code class=\"line\">sudo apt install ./Downloads/%s</code></li>"
            "<li>Then check for updates, in Software Updater or in the Terminal:<br><code class=\"line\">sudo apt update &amp;&amp; sudo apt upgrade</code></li>" % escape(file),
            "<li>Ouvrez le fichier, et choisissez Installer. S'il ne s'ouvre pas, écrivez ceci dans le Terminal :<br><code class=\"line\">sudo apt install ./Téléchargements/%s</code></li>"
            "<li>Cherchez ensuite les mises à jour, dans le gestionnaire de mises à jour ou dans le Terminal :<br><code class=\"line\">sudo apt update &amp;&amp; sudo apt upgrade</code></li>" % escape(file), "ol"))
        if one["programs"]:
            parts.append("<h2>%s%s</h2>" % (both("2. Install programs", "2. Installer des programmes"), level))
            parts.append(both("If Install does nothing, type the line under it in the Terminal.", "Si Installer ne fait rien, écrivez la ligne en dessous dans le Terminal.", "p"))
            parts.append('<ul class="list">\n%s\n</ul>' % "\n".join(program(name, about) for name, about in one["programs"].items()))
        updates = (("All of the computer's updates come from this box too, if it has %s." % escape(names([d.capitalize() for d in one["desktops"]], "or")),
                    "Toutes les mises à jour de l'ordinateur viennent aussi de cette box, s'il a %s." % escape(names([d.capitalize() for d in one["desktops"]], "ou")))
                   if one["desktops"] else ("This box only has updates for the programs on this page.", "Cette box n'a des mises à jour que pour les programmes de cette page."))
        parts.append('<div class="more"><details><summary>%s</summary>%s</details>' % (
            both("How updates work", "Comment marchent les mises à jour"),
            both("%s It has what was newest on %s. With internet, the computer also gets what's newer, as before." % (updates[0], one["date"]),
                 "%s Elle a ce qui était le plus récent le %s. Avec Internet, l'ordinateur prend aussi ce qui est plus récent, comme avant." % (updates[1], one["date"]), "p")))
        parts.append('<details><summary>%s</summary>%s</details></div>' % (
            both("Disconnect your computer", "Déconnecter votre ordinateur"),
            both("In the Terminal: <code>sudo apt remove %s</code>. Your programs stay, and get their updates from the internet." % escape(package),
                 "Dans le Terminal : <code>sudo apt remove %s</code>. Vos programmes restent, et leurs mises à jour viennent d'Internet." % escape(package), "p")))
    return SHELL % {"skip": both("Skip to the programs", "Aller aux programmes"), "home": both("Home", "Accueil"), "up": both("Downloads", "Téléchargements"),
                    "title": both("Linux programs", "Programmes Linux"), "body": "\n".join(parts)}
