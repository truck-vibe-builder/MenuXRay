#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# MenuXRay - an X-ray for your application menu
# Copyright (c) 2026 MenuXRay contributors
# SPDX-License-Identifier: MIT
"""
scanner.py - MenuXRay logic, with no dependency on GTK.

Scans the folders that hold .desktop files (system, user, Flatpak, Snap),
parses each one, and detects orphans, overridden entries and entries that are
hidden from the menu.
"""

import glob
import os
import re
import shlex
import shutil
import subprocess
import unicodedata
from dataclasses import dataclass, field

from i18n import _

HOME = os.path.expanduser("~")
DATA_HOME = os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share")
USER_APPS = os.path.join(DATA_HOME, "applications")
MARK = "X-MenuXRay-Override=true"

FIELD_CODE = re.compile(r"%[a-zA-Z]")
APP_ID = re.compile(r"^[A-Za-z0-9_]+(\.[A-Za-z0-9_-]+)+$")
ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def pretty(path):
    """Replace the home folder with ~ to make paths easier to read."""
    if path and path.startswith(HOME + os.sep):
        return "~" + path[len(HOME):]
    return path


def current_desktops():
    raw = os.environ.get("XDG_CURRENT_DESKTOP", "")
    return [d.strip().lower() for d in raw.split(":") if d.strip()]


def _locales():
    """Locale candidates for localized keys, from most to least specific."""
    out = []
    langs = os.environ.get("LANGUAGE", "").split(":")
    langs += [os.environ.get("LC_ALL", ""), os.environ.get("LC_MESSAGES", ""),
              os.environ.get("LANG", "")]
    for lang in langs:
        lang = lang.split(".")[0].split("@")[0]
        if not lang or lang in ("C", "POSIX"):
            continue
        out.append(lang)
        if "_" in lang:
            out.append(lang.split("_")[0])
    seen, res = set(), []
    for item in out:
        if item not in seen:
            seen.add(item)
            res.append(item)
    return res


_LOCALES = _locales()


def _unescape(value):
    mapping = {"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\"}
    return re.sub(r"\\([sntr\\])", lambda m: mapping[m.group(1)], value)


def _split_list(value):
    parts = re.split(r"(?<!\\);", value or "")
    return [p.replace("\\;", ";").strip() for p in parts if p.strip()]


def _truthy(value):
    return str(value).strip().lower() == "true"


# --------------------------------------------------------------------------
# Reading .desktop files
# --------------------------------------------------------------------------

def read_text(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def parse_desktop(text):
    """Return {group: {key: value}}. The last occurrence of a key wins, as in GLib's parser."""
    groups, current = {}, None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1]
            groups.setdefault(current, {})
            continue
        if current is None or "=" not in line:
            continue
        key, sep, value = line.partition("=")
        groups[current][key.strip()] = value.strip()
    return groups


def _localized(group, key):
    for loc in _LOCALES:
        value = group.get("%s[%s]" % (key, loc))
        if value:
            return _unescape(value)
    return _unescape(group.get(key, ""))


# --------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------

@dataclass
class Entry:
    id: str
    path: str
    realpath: str
    directory: str
    origin: str                 # user | system | flatpak | snap | appimage
    origin_label: str
    scope: str = "system"       # "system" or "user": where the folder lives
    name: str = ""
    generic_name: str = ""
    comment: str = ""
    exec_line: str = ""
    try_exec: str = ""
    work_path: str = ""
    icon: str = ""
    categories: list = field(default_factory=list)
    keywords: list = field(default_factory=list)
    mime_types: list = field(default_factory=list)
    only_show_in: list = field(default_factory=list)
    not_show_in: list = field(default_factory=list)
    actions: list = field(default_factory=list)      # [(name, exec)]
    extra: dict = field(default_factory=dict)        # X-* keys
    terminal: bool = False
    no_display: bool = False
    hidden: bool = False
    dbus_activatable: bool = False
    wm_class: str = ""
    command: str = ""           # main command extracted from Exec
    command_path: str = ""      # where it was found
    flatpak_id: str = ""
    orphan: bool = False
    orphan_reason: str = ""
    invalid: bool = False
    de_hidden: bool = False     # excluded from the current desktop environment
    shadowed_by: str = ""
    shadows: list = field(default_factory=list)
    menu_issues: list = field(default_factory=list)

    @property
    def visible_in_menu(self):
        return not self.menu_issues

    @property
    def sort_key(self):
        return (self.name or self.id).casefold()


# --------------------------------------------------------------------------
# Folders
# --------------------------------------------------------------------------

def search_dirs():
    """'applications' folders in XDG precedence order."""
    data_dirs = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    bases = [DATA_HOME] + [d for d in data_dirs.split(":") if d]
    bases += [
        os.path.join(HOME, ".local", "share", "flatpak", "exports", "share"),
        "/var/lib/flatpak/exports/share",
        "/var/lib/snapd/desktop",
    ]
    out, seen = [], set()
    for base in bases:
        folder = os.path.join(base, "applications")
        real = os.path.realpath(folder)
        if real in seen or not os.path.isdir(folder):
            continue
        seen.add(real)
        out.append(folder)
    return out


def classify_dir(folder):
    """Return (origin key, human-readable label) for an applications folder."""
    norm = os.path.normpath(folder)
    if "/flatpak/exports/" in norm + "/":
        if norm.startswith(HOME + os.sep):
            return "flatpak", _("Flatpak (user)")
        return "flatpak", _("Flatpak (system)")
    if norm.startswith("/var/lib/snapd/"):
        return "snap", _("Snap")
    if os.path.normpath(USER_APPS) == norm:
        return "user", _("User")
    return "system", _("System")


def dir_scope(folder):
    """'user' for folders in the home directory or in the user data folder, 'system' for the rest."""
    norm = os.path.normpath(folder)
    inside = (HOME + os.sep, os.path.normpath(DATA_HOME) + os.sep)
    return "user" if norm.startswith(inside) else "system"


def _iter_desktop_files(folder):
    for root, dirs, files in os.walk(folder, followlinks=True):
        dirs.sort()
        for name in sorted(files):
            if name.endswith(".desktop"):
                yield os.path.join(root, name)


# --------------------------------------------------------------------------
# Executable detection
# --------------------------------------------------------------------------

def _search_path():
    extra = [os.path.join(HOME, ".local", "bin"), os.path.join(HOME, "bin"),
             "/snap/bin", "/usr/local/bin", "/usr/games"]
    return os.pathsep.join([os.environ.get("PATH", "")] + extra)


def which(cmd, cwd=None):
    """Look for a command. Return its path, or '' if it is not found."""
    if not cmd:
        return ""
    cmd = os.path.expanduser(cmd)
    if os.sep in cmd:
        candidate = cmd
        if not os.path.isabs(candidate) and cwd:
            candidate = os.path.join(cwd, candidate)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
        return ""
    return shutil.which(cmd, path=_search_path()) or ""


SHELLS = ("sh", "bash", "dash", "zsh")

# Words of the shell language, and commands built into the shell. They are not programs, so they are
# never looked for on the disk: that is what made launchers like  bash -c 'export A=1 && wine game.exe'
# look like orphans ("export" does not exist as a file).
SHELL_WORDS = {"if", "then", "elif", "else", "fi", "for", "while", "until", "do", "done", "case", "esac",
               "in", "select", "function", "{", "}", "!", "[[", "]]", "time", "coproc"}
SHELL_BUILTINS = {"export", "cd", "set", "unset", "source", ".", ":", "eval", "exit", "return", "local",
                  "declare", "typeset", "readonly", "shift", "trap", "umask", "ulimit", "alias", "unalias",
                  "wait", "read", "pushd", "popd", "builtin", "command", "hash", "type", "let", "getopts",
                  "jobs", "fg", "bg", "disown", "times", "[", "test", "true", "false"}
SEPARATORS = {"&&", "||", ";", ";;", "|", "|&", "&", "(", ")"}


def _expand(word):
    """Expand ~ and $VARIABLES. Returns '' when the result cannot be known (it still has a $)."""
    value = os.path.expandvars(os.path.expanduser(word))
    return "" if ("$" in value or "`" in value) else value


def _split_script(script):
    """Split a shell script into simple commands, each one a list of words."""
    lexer = shlex.shlex(script.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        tokens = list(lexer)
    except ValueError:                      # unbalanced quotes: do our best
        tokens = script.split()
    commands, words, skip = [], [], False
    for token in tokens:
        if skip:                            # the target of a redirection (> file)
            skip = False
        elif token in SEPARATORS:
            if words:
                commands.append(words)
            words = []
        elif token[0] in "<>" or token.startswith("&>"):
            if words and words[-1].isdigit():      # the 2 of  2>/dev/null
                words.pop()
            skip = True
        else:
            words.append(token)
    if words:
        commands.append(words)
    return commands


def _analyse(command_lines, cwd, depth=0):
    """
    The programs that a list of simple commands runs: [(program, arguments, folder it runs in)].
    Shell built-ins and shell words are left out, and so is anything that cannot be known without
    running the script (a program written as $SOMETHING).
    """
    found = []
    folder_known = True
    for words in command_lines:
        words = list(words)
        # leading assignments (A=1), shell words (then, do...), env and exec
        while words:
            word = words[0]
            if ASSIGN.match(word) or word in SHELL_WORDS:
                words.pop(0)
            elif os.path.basename(word) == "env":
                words.pop(0)
                while words and (words[0].startswith("-") or ASSIGN.match(words[0])):
                    words.pop(0)
            elif word == "exec":
                words.pop(0)
                while words and words[0].startswith("-"):
                    words.pop(0)
            else:
                break
        if not words:
            continue
        word, args = words[0], words[1:]

        if word == "cd":                    # later relative paths start from the new folder
            target = _expand(args[0]) if args else ""
            if target:
                cwd = target if os.path.isabs(target) or not cwd else os.path.join(cwd, target)
                folder_known = True
            else:
                folder_known = False
            continue
        if word in SHELL_BUILTINS:
            continue

        program = _expand(word)
        if not program:
            continue
        if os.sep in program and not os.path.isabs(program) and not folder_known:
            continue
        if os.path.basename(program) in SHELLS and "-c" in args and depth < 3:
            index = args.index("-c")
            if index + 1 < len(args):
                inner = _analyse(_split_script(args[index + 1]), cwd, depth + 1)
                found.extend(inner or [(program, args, cwd)])
                continue
        found.append((program, args, cwd))
    return found


def _commands(exec_line, cwd=None):
    """The programs that an Exec line runs, in order: [(program, arguments, folder it runs in)]."""
    text = FIELD_CODE.sub("", exec_line or "").strip()
    try:
        parts = shlex.split(text)
    except ValueError:
        parts = text.split()
    return _analyse([parts] if parts else [], cwd)


def _flatpak_installed(app_id):
    for base in ("/var/lib/flatpak/app", os.path.join(HOME, ".local", "share", "flatpak", "app")):
        if os.path.isdir(os.path.join(base, app_id)):
            return True
    return False


def _check_exec(entry):
    cwd = entry.work_path or None
    commands = _commands(entry.exec_line, cwd)
    entry.command = commands[0][0] if commands else ""

    if entry.try_exec:
        if not which(entry.try_exec, cwd):
            entry.orphan = True
            entry.orphan_reason = _("The TryExec “%s” was not found on the system.") % entry.try_exec
            return

    if not commands:
        if entry.dbus_activatable:
            return
        entry.orphan = True
        entry.orphan_reason = _("The .desktop file has no usable Exec line.")
        return

    for index, (cmd, rest, where) in enumerate(commands):
        found = which(cmd, where)
        if index == 0:
            entry.command_path = found
        if not found:
            entry.orphan = True
            entry.orphan_reason = _("The executable “%s” does not exist on the system.") % cmd
            return

        if os.path.basename(cmd) == "flatpak" and "run" in rest:
            after = rest[rest.index("run") + 1:]
            for token in after:
                if not token.startswith("-") and APP_ID.match(token):
                    entry.flatpak_id = token
                    if not _flatpak_installed(token):
                        entry.orphan = True
                        entry.orphan_reason = _("The Flatpak app “%s” is no longer installed.") % token
                        return
                    break


# --------------------------------------------------------------------------
# Loading one entry
# --------------------------------------------------------------------------

def _load_entry(path, folder, origin, label):
    rel = os.path.relpath(path, folder)
    entry = Entry(
        id=rel.replace(os.sep, "-"),
        path=path,
        realpath=os.path.realpath(path),
        directory=folder,
        origin=origin,
        origin_label=label,
        scope=dir_scope(folder),
    )
    entry.name = entry.id

    if not os.path.exists(path):
        entry.orphan = True
        entry.invalid = True
        entry.orphan_reason = _("Broken symbolic link: the target file no longer exists.")
        return entry

    try:
        groups = parse_desktop(read_text(path))
    except OSError as exc:
        entry.invalid = True
        entry.orphan = True
        entry.orphan_reason = _("Could not read the file (%s).") % exc
        return entry

    main = groups.get("Desktop Entry")
    if main is None:
        entry.invalid = True
        entry.orphan = True
        entry.orphan_reason = _("Invalid .desktop file: the [Desktop Entry] group is missing.")
        return entry

    entry.name = _localized(main, "Name") or entry.id
    entry.generic_name = _localized(main, "GenericName")
    entry.comment = _localized(main, "Comment")
    entry.exec_line = main.get("Exec", "")
    entry.try_exec = main.get("TryExec", "")
    entry.work_path = main.get("Path", "")
    entry.icon = main.get("Icon", "")
    entry.categories = _split_list(main.get("Categories", ""))
    entry.keywords = _split_list(_localized(main, "Keywords"))
    entry.mime_types = _split_list(main.get("MimeType", ""))
    entry.only_show_in = _split_list(main.get("OnlyShowIn", ""))
    entry.not_show_in = _split_list(main.get("NotShowIn", ""))
    entry.terminal = _truthy(main.get("Terminal", "false"))
    entry.no_display = _truthy(main.get("NoDisplay", "false"))
    entry.hidden = _truthy(main.get("Hidden", "false"))
    entry.dbus_activatable = _truthy(main.get("DBusActivatable", "false"))
    entry.wm_class = main.get("StartupWMClass", "")
    entry.extra = {k: v for k, v in main.items() if k.startswith("X-")}

    for action in _split_list(main.get("Actions", "")):
        group = groups.get("Desktop Action " + action, {})
        entry.actions.append((_localized(group, "Name") or action, group.get("Exec", "")))

    # AppImage: detected from the Exec line or from X-AppImage keys
    low = entry.exec_line.lower()
    if origin in ("user", "system") and (".appimage" in low or "X-AppImage-Version" in entry.extra
                                          or entry.id.startswith("appimagekit")):
        entry.origin = "appimage"
        entry.origin_label = _("AppImage")

    desktops = current_desktops()
    if desktops:
        only = [d.lower() for d in entry.only_show_in]
        nots = [d.lower() for d in entry.not_show_in]
        if only and not any(d in only for d in desktops):
            entry.de_hidden = True
        if any(d in nots for d in desktops):
            entry.de_hidden = True

    _check_exec(entry)
    return entry


def _compute_menu_issues(entry):
    issues = []
    if entry.no_display:
        issues.append(_("NoDisplay=true: the app asks not to be shown in the menu."))
    if entry.hidden:
        issues.append(_("Hidden=true: the entry is marked as deleted."))
    if entry.de_hidden:
        shown = ";".join(entry.only_show_in)
        hidden = ";".join(entry.not_show_in)
        if shown:
            issues.append(_("OnlyShowIn=%s: does not include the current desktop.") % shown)
        if hidden:
            issues.append(_("NotShowIn=%s: excludes the current desktop.") % hidden)
    if entry.shadowed_by:
        issues.append(_("Overridden by another file with the same ID: %s") % pretty(entry.shadowed_by))
    entry.menu_issues = issues


def scan():
    """Scan everything and return the list of entries."""
    entries, by_id = [], {}
    for folder in search_dirs():
        origin, label = classify_dir(folder)
        for path in _iter_desktop_files(folder):
            entry = _load_entry(path, folder, origin, label)
            winner = by_id.get(entry.id)
            if winner is None:
                by_id[entry.id] = entry
            else:
                entry.shadowed_by = winner.path
                winner.shadows.append(entry.path)
            entries.append(entry)
    for entry in entries:
        _compute_menu_issues(entry)
    entries.sort(key=lambda e: e.sort_key)
    return entries


# --------------------------------------------------------------------------
# Icons (fallback when the GTK icon theme cannot find one)
# --------------------------------------------------------------------------

def find_icon_file(icon):
    if not icon:
        return ""
    if os.path.isabs(icon):
        return icon if os.path.exists(icon) else ""
    bases = [
        os.path.join(HOME, ".local", "share", "icons"),
        os.path.join(HOME, ".local", "share", "flatpak", "exports", "share", "icons"),
        "/var/lib/flatpak/exports/share/icons",
        "/usr/share/icons",
    ]
    sizes = ["scalable", "512x512", "256x256", "128x128", "96x96", "64x64", "48x48", "32x32"]
    for base in bases:
        for size in sizes:
            for ext in ("svg", "png", "xpm"):
                hit = os.path.join(base, "hicolor", size, "apps", "%s.%s" % (icon, ext))
                if os.path.exists(hit):
                    return hit
    for ext in ("svg", "png", "xpm"):
        hit = "/usr/share/pixmaps/%s.%s" % (icon, ext)
        if os.path.exists(hit):
            return hit
    for pattern in ("/usr/share/icons/*/*/apps/%s.*", "/usr/share/icons/*/apps/*/%s.*"):
        hits = glob.glob(pattern % icon)
        if hits:
            return hits[0]
    return ""


# --------------------------------------------------------------------------
# Who owns it (package) - can be slow, call from a thread
# --------------------------------------------------------------------------

def _run(cmd):
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
        return res.returncode, res.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def _package_of(path):
    """Try dpkg, rpm and pacman. Return the package name, or ''."""
    if not path:
        return ""
    candidates = [path]
    real = os.path.realpath(path)
    if real != path:
        candidates.append(real)
    for cand in candidates:
        if shutil.which("dpkg"):
            code, out = _run(["dpkg", "-S", cand])
            if code == 0 and out:
                pkgs = sorted({line.split(":")[0] for line in out.splitlines() if ":" in line})
                if pkgs:
                    return ", ".join(pkgs)
        elif shutil.which("rpm"):
            code, out = _run(["rpm", "-qf", cand])
            if code == 0 and out and "not owned" not in out:
                return out.splitlines()[0]
        elif shutil.which("pacman"):
            code, out = _run(["pacman", "-Qo", "-q", cand])
            if code == 0 and out:
                return out.splitlines()[0]
    return ""


def owners(entry):
    """List of (label, text) saying which packages own the shortcut and the binary."""
    result = []
    if entry.origin == "flatpak":
        app_id = entry.extra.get("X-Flatpak") or entry.flatpak_id or entry.id[:-len(".desktop")]
        result.append((_("Package"), _("Flatpak: %s") % app_id))
        return result
    if entry.origin == "snap":
        name = entry.extra.get("X-SnapInstanceName") or entry.id.split("_")[0]
        result.append((_("Package"), _("Snap: %s") % name))
        return result
    if entry.origin == "appimage":
        result.append((_("Package"), _("AppImage (standalone file, no package manager)")))
        return result

    pkg = _package_of(entry.path)
    if pkg:
        result.append((_("Package of the shortcut"), pkg))
    elif entry.origin == "user":
        result.append((_("Package of the shortcut"), _("none (created by the user or by an app)")))
    else:
        result.append((_("Package of the shortcut"), _("not identified")))

    if entry.command_path:
        bpkg = _package_of(entry.command_path)
        if bpkg:
            result.append((_("Package of the binary"), bpkg))
        elif entry.command_path.startswith(HOME):
            result.append((_("Package of the binary"), _("none (file in the home folder)")))
    return result


# --------------------------------------------------------------------------
# Hide / show (always through a user file, always reversible)
# --------------------------------------------------------------------------

def _set_key(text, key, value, marker=False):
    lines = text.split("\n")
    start = None
    for i, line in enumerate(lines):
        if line.strip() == "[Desktop Entry]":
            start = i
            break
    if start is None:
        raise ValueError(_("The file has no [Desktop Entry] group."))
    end = len(lines)
    for i in range(start + 1, len(lines)):
        if lines[i].strip().startswith("["):
            end = i
            break
    done = False
    for i in range(start + 1, end):
        if lines[i].strip().startswith(key + "="):
            lines[i] = "%s=%s" % (key, value)
            done = True
            break
    insert = []
    if not done:
        insert.append("%s=%s" % (key, value))
    if marker:
        insert.append(MARK)
    lines[start + 1:start + 1] = insert
    return "\n".join(lines)


def is_menu_hidden(entry):
    return entry.no_display or entry.hidden


def set_hidden(entry, hide):
    """
    Hide or show the entry in the menu.
    Never touches system files: it creates or edits ~/.local/share/applications/<id>.
    Returns the path of the user file, or '' if the override was removed.
    """
    os.makedirs(USER_APPS, exist_ok=True)
    target = os.path.join(USER_APPS, entry.id)
    value = "true" if hide else "false"

    if os.path.lexists(target):
        text = read_text(target)
        if not hide and MARK in text:
            os.remove(target)          # it was our own override: back to the original
            return ""
        new_text = _set_key(text, "NoDisplay", value)
        if os.path.islink(target):
            os.unlink(target)
    else:
        new_text = _set_key(read_text(entry.path), "NoDisplay", value, marker=True)

    with open(target, "w", encoding="utf-8") as fh:
        fh.write(new_text if new_text.endswith("\n") else new_text + "\n")
    os.chmod(target, 0o644)
    return target


def can_trash(entry):
    """Only shortcuts that live in the user's own applications folder."""
    return (entry.origin in ("user", "appimage")
            and os.path.normpath(entry.directory) == os.path.normpath(USER_APPS))


# --------------------------------------------------------------------------
# Creating a launcher (always in the user's own folder)
# --------------------------------------------------------------------------

def slugify(name):
    """'My Cool App!' -> 'my-cool-app' (ASCII, safe for a file name)."""
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii").lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "launcher"


def launcher_id(name, taken=()):
    """
    File name for a new launcher. Never reuses an ID that already exists anywhere
    (system, Flatpak, Snap or user), so a new launcher can never replace another entry.
    """
    base = slugify(name)
    n = 1
    while True:
        candidate = base + ("" if n == 1 else "-%d" % n) + ".desktop"
        if candidate not in taken and not os.path.lexists(os.path.join(USER_APPS, candidate)):
            return candidate
        n += 1


def check_command(exec_line, work_path=""):
    """Return (program, path where it was found or ''). A program that is missing is returned first."""
    commands = _commands(exec_line, work_path or None)
    if not commands:
        return "", ""
    for program, _args, where in commands:
        if not which(program, where):
            return program, ""
    program, _args, where = commands[0]
    return program, which(program, where)


def quote_exec(path):
    """Quote a file path so it can be used in an Exec line."""
    if re.search(r"[\s\"'`$\\<>~|&;*?#()]", path):
        for char in ("\\", '"', "`", "$"):
            path = path.replace(char, "\\" + char)
        return '"%s"' % path
    return path


def _escape_value(value):
    return value.replace("\\", "\\\\").replace("\r", " ").replace("\n", " ")


def build_launcher_text(fields):
    """Text of a .desktop file from the fields typed in the 'New launcher' window."""
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        "Version=1.0",
        "Name=" + _escape_value(fields["name"]),
    ]
    if fields.get("comment"):
        lines.append("Comment=" + _escape_value(fields["comment"]))
    lines.append("Exec=" + fields["exec"].replace("\r", " ").replace("\n", " "))
    if fields.get("icon"):
        lines.append("Icon=" + _escape_value(fields["icon"]))
    if fields.get("path"):
        lines.append("Path=" + fields["path"])
    lines.append("Terminal=" + ("true" if fields.get("terminal") else "false"))
    lines.append("Categories=%s;" % (fields.get("category") or "Utility"))
    words = [w.strip() for w in re.split(r"[;,]", fields.get("keywords", "")) if w.strip()]
    if words:
        lines.append("Keywords=%s;" % ";".join(_escape_value(w) for w in words))
    return "\n".join(lines) + "\n"


def create_launcher(fields, taken_ids=()):
    """Write a new launcher to ~/.local/share/applications. Returns its path."""
    os.makedirs(USER_APPS, exist_ok=True)
    path = os.path.join(USER_APPS, launcher_id(fields["name"], set(taken_ids)))
    with open(path, "x", encoding="utf-8") as fh:      # "x": never overwrite a file
        fh.write(build_launcher_text(fields))
    os.chmod(path, 0o644)
    return path


if __name__ == "__main__":
    # Quick command-line check: python3 scanner.py
    items = scan()
    print("%d entries" % len(items))
    for it in items:
        flags = []
        if it.orphan:
            flags.append("ORPHAN")
        if it.terminal:
            flags.append("terminal")
        if it.shadowed_by:
            flags.append("overridden")
        if not it.visible_in_menu:
            flags.append("not in menu")
        print("%-6s %-8s %-35s %s" % (it.scope, it.origin, it.name[:35], " ".join(flags)))
