<p align="center">
  <img src="assets/menuxray.svg" width="128" alt="MenuXRay icon">
</p>

<h1 align="center">MenuXRay</h1>

<p align="center">
  An X-ray for your application menu: find out what every entry is, where it lives and whether it still works.
</p>

<p align="center">
  <a href="LICENSE">MIT License</a> ·
  <a href="https://github.com/truck-vibe-builder/MenuXRay/releases">Download</a> ·
  <a href="https://github.com/truck-vibe-builder/MenuXRay/issues">Report a problem</a>
</p>

<p align="center">
  <img src="docs/screenshots/main.png" width="820" alt="MenuXRay main window">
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
