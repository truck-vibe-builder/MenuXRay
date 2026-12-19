<p align="center">
  <img src="assets/menuxray.svg" width="128" alt="MenuXRay icon">
</p>

<h1 align="center">MenuXRay</h1>

<p align="center">
  An X-ray for your Linux application menu: find out what every entry is, where it lives and whether it still works.
</p>

<p align="center">
  <a href="LICENSE">MIT License</a> ·
  <a href="https://github.com/truck-vibe-builder/MenuXRay/releases">Download</a> ·
  <a href="https://github.com/truck-vibe-builder/MenuXRay/issues">Report a problem</a>
</p>

<p align="center">
  <img src="docs/screenshots/main.png" alt="MenuXRay main window">
</p>

---

Your desktop menu is filled with entries from many places: system packages, your own
`~/.local/share/applications`, Flatpak, Snap, AppImage launchers, terminal tools. MenuXRay scans all of
them and shows, for each entry, **where the file is, what it runs, which package owns it, where its icon
is, and why it does (or does not) appear in your menu.**

It is a plain **GTK 3** app with its own CSS that gives it the modern GTK 4 / Adwaita look, so it looks the
same on GNOME, XFCE, LXQt or any other desktop, with no libadwaita or libhandy needed.

## Features

- Scans system, user, Flatpak (system and user) and Snap `.desktop` files, in XDG precedence order.
- Card-based layout: two cards on the left (**System** on top, **User** below), one card per app in the
  middle, and one card per group of information on the right, with the action buttons in their own card.
- Each scope card has its own filters with counters: All, Flatpak, Snap, AppImage, Terminal, Orphans,
  Hidden, Overrides, Other desktop (filters with nothing in them are hidden). Instant search by name,
  ID or command. Hover a filter to see what it means.
- Shows the file (and symlink target), ID, origin, `Exec`, resolved command, icon name and icon file,
  categories, MIME types, desktop actions and the owning package (`dpkg`, `rpm`, `pacman`, Flatpak, Snap).
- Detects **orphans**: missing executable or `TryExec`, uninstalled Flatpak apps, broken symlinks, invalid files.
- Explains **why an entry is not shown**: `NoDisplay`, `Hidden`, `OnlyShowIn` / `NotShowIn` for the current
  desktop, or overridden by another file with the same ID.
- A **Legend** card explains the status dots (green: active and visible in the menu, amber: not shown in the
  menu, red: orphan). Hovering a dot shows the same text.
- **New launcher** (the **+** in the User card, the main menu, or <kbd>Ctrl</kbd>+<kbd>N</kbd>): a window with
  text boxes for the fields of a `.desktop` file (name, description, command, icon, working folder, category,
  keywords, terminal) and buttons to pick the program, the icon file and the folder. The file is always
  written to `~/.local/share/applications`; system files are never touched, and a new launcher never
  reuses the ID of an existing entry.
- Actions: test run, open folder, copy path, view the raw `.desktop`, hide/show in the menu, move a
  user launcher to the trash.
- An **About** window (main menu, top right) with the version, what the app does, where the data comes
  from, the technologies used and the project link.

> [!NOTE]
> Hiding an entry never edits system files. MenuXRay creates (or edits) a file with the same ID in
> `~/.local/share/applications` and marks it, so showing the entry again simply removes that override.

## Install

There are two kinds of release, and both use the Python and GTK libraries of your system: a `.deb` package for
Debian and Ubuntu, and an installer for one user that needs no administrator rights.
[`packaging/RELEASES.txt`](packaging/RELEASES.txt) explains each one, and how it is built.

### From a release (Debian, Ubuntu and derivatives)

Download `menuxray_<version>_all.deb` from the
[releases page](https://github.com/truck-vibe-builder/MenuXRay/releases) and install it. `apt` also
installs the dependencies:

```bash
sudo apt install ./menuxray_0.1.0_all.deb
```

Then start **MenuXRay** from your menu, or run `menuxray` in a terminal. To remove it:

```bash
sudo apt remove menuxray
```

### For your user only (any Linux, no administrator rights)

Download `menuxray-<version>-install.sh` from the
[releases page](https://github.com/truck-vibe-builder/MenuXRay/releases) and run it:

```bash
sh menuxray-0.1.0-install.sh
```

It needs Python 3, PyGObject and GTK 3; the installer checks them and tells you how to install what is missing.
To remove MenuXRay: `sh menuxray-0.1.0-install.sh --uninstall`.

### Build the releases yourself

```bash
git clone https://github.com/truck-vibe-builder/MenuXRay.git
cd MenuXRay
./packaging/build-deb.sh
./packaging/build-sh.sh
```

The results go to the `releases/` folder; see [`packaging/RELEASES.txt`](packaging/RELEASES.txt) for what each
builder needs and produces.

### Run from the source folder

```bash
sudo apt install python3-gi gir1.2-gtk-3.0
python3 menuxray.py
```

## Requirements

- Python 3.8 or newer
- GTK 3 and PyGObject (`python3-gi`, `gir1.2-gtk-3.0`)
- Recommended: `librsvg2-common` (shows the SVG icon) and `adwaita-icon-theme`
- Optional: `dpkg`, `rpm` or `pacman` (to show which package owns an entry; used automatically if present)

## Usage

```bash
menuxray                    # built-in Adwaita theme: same look everywhere
menuxray --system-theme     # follow the desktop's GTK theme
menuxray --dark             # or --light
menuxray --version
```

Keyboard: <kbd>Ctrl</kbd>+<kbd>F</kbd> search, <kbd>F5</kbd> / <kbd>Ctrl</kbd>+<kbd>R</kbd> rescan,
<kbd>Ctrl</kbd>+<kbd>N</kbd> new launcher, <kbd>Ctrl</kbd>+<kbd>Q</kbd> quit.

## Try it safely

From a checkout of the source:

```bash
# On a throwaway copy of your own launchers (nothing touches your real menu)
tmp="$(mktemp -d)"
mkdir -p "$tmp/applications"
cp -a ~/.local/share/applications/. "$tmp/applications/" 2>/dev/null
XDG_DATA_HOME="$tmp" python3 menuxray.py
rm -rf "$tmp"
```

Runs the app on a **throwaway copy** of your own launchers. Everything the app writes (hiding or showing
entries, new launchers, the trash) goes to a temporary folder that is deleted when you close the app, so your
real `~/.local/share` and your real menu stay exactly as they were. The system folders are only ever read.

To start with an **empty** user area instead, drop the `mkdir` and `cp` lines:

```bash
tmp="$(mktemp -d)"
XDG_DATA_HOME="$tmp" python3 menuxray.py
rm -rf "$tmp"
```

Add `--dark`, `--light` or `--system-theme` after `menuxray.py` to change the theme.

Things worth trying:

1. Create launchers with the **+** in the User card: a normal one (command `true`), one with a command that does
   not exist (it shows up under **Orphans** with a red dot), one set to run in a terminal, one with a custom icon.
2. Create two launchers with the same name and check that the second one gets a number in its file name.
3. **Hide** an app from the System card, then look at the **Hidden** and **Overrides** filters, and **Show** it again.
4. Hide, show and trash one of the (copied) launchers in the User card, then press <kbd>F5</kbd> to rescan.
5. Search by name, ID or command, switch between the filters and read the tooltips.

> [!WARNING]
> **Test run** really starts the application, sandbox or not. Use it on harmless things (for example a launcher
> with the command `true`, or `notify-send hello`), not on apps that change data.

## Project layout

```
MenuXRay/
├── menuxray.py          the GTK 3 interface
├── scanner.py           scanning and analysis logic (no GTK)
├── launcher_dialog.py   the "New launcher" window
├── i18n.py              gettext setup
├── babel.cfg            pybabel extraction config
├── style.css            the GTK 4 / Adwaita-style look
├── assets/              the application icon (see assets/README.md)
├── po/                  translation sources (menuxray.pot, pt_PT.po)
├── locale/              compiled translations (menuxray.mo)
├── docs/screenshots/    screenshots used in this README and the package listing
├── packaging/           the release builders and RELEASES.txt, which explains them
├── .gitignore
└── LICENSE
```

`scanner.py` has no GTK dependency; run `python3 scanner.py` for a quick text report.

## Contributing

Bug reports, ideas and pull requests are welcome. The app only ever writes to `~/.local/share/applications`
(and the trash), so please keep it that way, and try your changes in a sandbox (see “Try it safely” above).

## Third-party components

MenuXRay includes no third-party code, fonts or artwork. It runs on top of the following software, which is
installed separately on your system. License names are the ones declared by each project.

| Component | Used for | License |
|---|---|---|
| [Python 3](https://www.python.org/) | The language and its standard library | PSF License |
| [GTK 3](https://www.gtk.org/) | The user interface, including its built-in Adwaita theme | LGPL-2.1-or-later |
| [PyGObject](https://pygobject.gnome.org/) | Python bindings for GTK, GLib, GIO, GdkPixbuf and Pango | LGPL-2.1-or-later |
| [GLib / GIO](https://gitlab.gnome.org/GNOME/glib) | Launching apps, opening folders, moving files to the trash | LGPL-2.1-or-later |
| [GdkPixbuf](https://gitlab.gnome.org/GNOME/gdk-pixbuf) | Loading images and icons | LGPL-2.1-or-later |
| [Pango](https://pango.gnome.org/) | Text layout | LGPL-2.0-or-later |
| [librsvg](https://gitlab.gnome.org/GNOME/librsvg) (optional) | Lets GdkPixbuf read SVG images, such as the application icon | LGPL-2.1-or-later |
| [Adwaita icon theme](https://gitlab.gnome.org/GNOME/adwaita-icon-theme) (optional) | Symbolic icons, when the system theme lacks them | LGPL-3.0-or-later or CC-BY-SA-3.0 |
| dpkg, rpm, pacman (optional) | Run as separate programs to find which package owns a file | GPL-2.0-or-later |

It follows the [Desktop Entry](https://specifications.freedesktop.org/desktop-entry-spec/latest/) and
[XDG Base Directory](https://specifications.freedesktop.org/basedir-spec/latest/) specifications from
freedesktop.org, and uses `dpkg-deb` as its build tool; none of them is distributed with the program.

The application icon is original artwork, covered by the license of this project. It is inspired only by the
*style* of the [Papirus](https://github.com/PapirusDevelopmentTeam/papirus-icon-theme) icon theme (flat colours,
rounded square, simple glyph); nothing was copied from it or from any other icon theme, so its license (GPL-3.0)
does not apply here.

GNOME, GTK, Flatpak, Snap, AppImage, Ubuntu and Debian belong to their respective owners. MenuXRay is an
independent project and is not affiliated with or endorsed by them.

## License

[MIT](LICENSE) © 2026 MenuXRay contributors
