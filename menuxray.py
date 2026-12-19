#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# MenuXRay - an X-ray for your application menu
# Copyright (c) 2026 MenuXRay contributors
# SPDX-License-Identifier: MIT
"""
MenuXRay - an X-ray for your application menu.

Plain GTK3 interface (no libhandy/libadwaita) with its own CSS to get the
modern GTK4 look, laid out as cards on a page. All the logic lives in
scanner.py. Translations use gettext (see i18n.py); the source language is
English.

Usage:
    python3 menuxray.py                 # built-in Adwaita theme (same look everywhere)
    python3 menuxray.py --system-theme  # follow the desktop's GTK theme
    python3 menuxray.py --dark | --light
"""

import argparse
import os
import sys
import threading

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import GLib  # noqa: E402

# The application ID is also the name the window announces to the desktop (the Wayland app_id and
# the X11 WM_CLASS). It must match the .desktop file, or the dock shows a generic icon for the
# running window. It has to be set BEFORE GTK starts, which is why it is here.
# packaging/build-deb.sh reads it.
APP_ID = "io.github.truck_vibe_builder.menuxray"
GLib.set_prgname(APP_ID)

from gi.repository import Gdk, GdkPixbuf, Gio, Gtk, Pango  # noqa: E402

import scanner  # noqa: E402
from i18n import _, ngettext  # noqa: E402
from launcher_dialog import open_launcher_dialog  # noqa: E402

APP_VERSION = "0.1.0"
GITHUB_URL = "https://github.com/truck-vibe-builder/MenuXRay"
DESKTOP_SPEC_URL = "https://specifications.freedesktop.org/desktop-entry-spec/latest/"
XDG_SPEC_URL = "https://specifications.freedesktop.org/basedir-spec/latest/"
APP_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(APP_DIR, "assets")


def load_pixbuf(path, size):
    """
    Load an image file at the given size.

    For SVG there is a second attempt that forces the SVG loader: on some systems
    GdkPixbuf fails to recognise an SVG from its first bytes ("unrecognised image
    format") even though the file is fine.
    """
    try:
        return GdkPixbuf.Pixbuf.new_from_file_at_size(path, size, size)
    except GLib.Error as first_error:
        if path.lower().endswith(".svg"):
            loader = None
            try:
                loader = GdkPixbuf.PixbufLoader.new_with_mime_type("image/svg+xml")
                loader.set_size(size, size)
                with open(path, "rb") as fh:
                    loader.write(fh.read())
                loader.close()
                pixbuf = loader.get_pixbuf()
                if pixbuf is not None:
                    return pixbuf
            except (GLib.Error, OSError):
                if loader is not None:
                    try:
                        loader.close()
                    except GLib.Error:
                        pass
        raise first_error


def find_app_icon():
    """menuxray.svg next to the code (assets/ or icons/), or installed in an icon folder."""
    candidates = [
        os.path.join(ASSETS_DIR, "menuxray.svg"),
        os.path.join(APP_DIR, "icons", "menuxray.svg"),
        os.path.join(APP_DIR, "menuxray.svg"),
        os.path.join(scanner.HOME, ".local", "share", "icons", "hicolor", "scalable", "apps", "menuxray.svg"),
        "/usr/local/share/icons/hicolor/scalable/apps/menuxray.svg",
        "/usr/share/icons/hicolor/scalable/apps/menuxray.svg",
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    print("Warning: menuxray.svg was not found. Looked in:\n  " + "\n  ".join(candidates),
          file=sys.stderr)
    return ""


ICON_FILE = find_app_icon()


def load_app_pixbuf(size):
    """The app icon as a pixbuf, or None (with the reason printed to the terminal)."""
    if not ICON_FILE:
        return None
    try:
        return load_pixbuf(ICON_FILE, size)
    except GLib.Error as exc:
        print("Warning: could not load the icon %s: %s" % (ICON_FILE, exc.message), file=sys.stderr)
        return None


# --------------------------------------------------------------------------
# UI helpers
# --------------------------------------------------------------------------

def clear(container):
    for child in container.get_children():
        container.remove(child)


def add_class(widget, *names):
    ctx = widget.get_style_context()
    for name in names:
        if name:
            ctx.add_class(name)


def label(text="", css=None, xalign=0.0, wrap=False, selectable=False, ellipsize=False):
    lab = Gtk.Label(label=text)
    lab.set_xalign(xalign)
    lab.set_yalign(0.5)
    if wrap:
        lab.set_line_wrap(True)
        lab.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    if ellipsize:
        lab.set_ellipsize(Pango.EllipsizeMode.END)
    if selectable:
        lab.set_selectable(True)
    if css:
        add_class(lab, *css.split())
    return lab


def chip(text, css=""):
    lab = Gtk.Label(label=text)
    add_class(lab, "mx-chip", css)
    lab.set_valign(Gtk.Align.CENTER)
    return lab


def dot(state):
    box = Gtk.Box()
    add_class(box, "mx-dot", "mx-dot-" + state)
    box.set_valign(Gtk.Align.CENTER)
    box.set_halign(Gtk.Align.CENTER)
    return box


def card(spacing=0, pad=False):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    add_class(box, "mx-card", "mx-pad" if pad else "")
    return box


def entry_state(e):
    if e.orphan:
        return "orphan"
    if not e.visible_in_menu:
        return "warn"
    return "ok"


def state_text(state):
    """What each status dot colour means (used by the legend and by the tooltips)."""
    return {
        "ok": _("Active and visible in the menu"),
        "warn": _("Not shown in the menu"),
        "orphan": _("Orphan: it can no longer run"),
    }[state]


def entry_chips(e, compact=False):
    chips = []
    origin = {
        "user": (_("User"), "mx-chip-user"),
        "system": (_("System"), ""),
        "flatpak": (_("Flatpak"), "mx-chip-pkg"),
        "snap": (_("Snap"), "mx-chip-pkg"),
        "appimage": (_("AppImage"), "mx-chip-pkg"),
    }[e.origin]
    if not (compact and e.origin in ("system", "user")):
        chips.append(origin)
    if e.terminal:
        chips.append((_("Terminal"), "mx-chip-term"))
    if not compact:
        if e.orphan:
            chips.append((_("Orphan"), "mx-chip-bad"))
        elif not e.visible_in_menu:
            chips.append((_("Not in menu"), ""))
        if e.shadowed_by:
            chips.append((_("Overridden"), ""))
    return chips


def make_image(icon, size):
    """Image for an app icon: theme name, absolute path, or a generic fallback."""
    img = Gtk.Image()
    img.set_pixel_size(size)
    theme = Gtk.IconTheme.get_default()

    def from_file(path):
        try:
            pb = load_pixbuf(path, size)
        except (GLib.Error, OSError):
            return False
        img.set_from_pixbuf(pb)
        return True

    if icon:
        if os.path.isabs(icon):
            if os.path.exists(icon) and from_file(icon):
                return img
        elif theme.has_icon(icon):
            img.set_from_icon_name(icon, Gtk.IconSize.DIALOG)
            return img
        else:
            found = scanner.find_icon_file(icon)
            if found and from_file(found):
                return img
    img.set_from_icon_name("application-x-executable", Gtk.IconSize.DIALOG)
    return img


def resolve_icon_path(icon):
    """Real icon file, shown in the details pane."""
    if not icon:
        return ""
    if os.path.isabs(icon):
        return icon if os.path.exists(icon) else ""
    info = Gtk.IconTheme.get_default().lookup_icon(icon, 64, 0)
    if info is not None and info.get_filename():
        return info.get_filename()
    return scanner.find_icon_file(icon)


def prop_row(key, value, mono=False):
    row = Gtk.Box(spacing=12)
    add_class(row, "mx-prop")
    k = label(key, css="mx-key")
    k.set_yalign(0.0)
    k.set_size_request(150, -1)
    v = label(value, css="mx-val mx-mono" if mono else "mx-val", wrap=True, selectable=True)
    v.set_yalign(0.0)
    row.pack_start(k, False, False, 0)
    row.pack_start(v, True, True, 0)
    return row


def fill_rows(box, rows):
    """Fill a box with (key, value, mono) rows separated by thin lines."""
    clear(box)
    for i, (key, value, mono) in enumerate(rows):
        if i:
            box.pack_start(Gtk.Separator(), False, False, 0)
        box.pack_start(prop_row(key, value, mono), False, False, 0)
    box.show_all()


class Group(Gtk.Box):
    """A titled card holding key/value rows (one group of information)."""

    def __init__(self, title):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.pack_start(label(title, css="mx-section"), False, False, 0)
        body = card()
        self.rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.extra = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        body.pack_start(self.rows, False, False, 0)
        body.pack_start(self.extra, False, False, 0)
        self.pack_start(body, False, False, 0)

    def fill(self, rows):
        fill_rows(self.rows, rows)
        clear(self.extra)
        self.set_visible(bool(rows))


# --------------------------------------------------------------------------
# Sidebar filters (one card per scope)
# --------------------------------------------------------------------------

SCOPES = [
    ("system", _("System"), "computer-symbolic"),
    ("user", _("User"), "user-home-symbolic"),
]

FILTERS = [
    ("all", _("All"), "view-list-symbolic", lambda e: True),
    ("flatpak", _("Flatpak"), "package-x-generic-symbolic", lambda e: e.origin == "flatpak"),
    ("snap", _("Snap"), "package-x-generic-symbolic", lambda e: e.origin == "snap"),
    ("appimage", _("AppImage"), "application-x-executable-symbolic", lambda e: e.origin == "appimage"),
    ("terminal", _("Terminal"), "utilities-terminal-symbolic", lambda e: e.terminal),
    None,
    ("orphan", _("Orphans"), "dialog-warning-symbolic", lambda e: e.orphan),
    ("hidden", _("Hidden"), "view-conceal-symbolic", lambda e: e.no_display or e.hidden),
    ("shadowed", _("Overrides"), "edit-copy-symbolic", lambda e: bool(e.shadowed_by or e.shadows)),
    ("otherde", _("Other desktop"), "video-display-symbolic", lambda e: e.de_hidden),
]
FILTER_FUNCS = {f[0]: f[3] for f in FILTERS if f}

FILTER_TIPS = {
    "all": _("Every entry in this group"),
    "flatpak": _("Apps installed as Flatpaks"),
    "snap": _("Apps installed as Snap packages"),
    "appimage": _("Shortcuts that launch an AppImage file"),
    "terminal": _("Apps that run inside a terminal window"),
    "orphan": _("Entries whose executable no longer exists"),
    "hidden": _("Entries that ask not to be shown in the menu (NoDisplay or Hidden)"),
    "shadowed": _("Entries that share the same ID with another file. Only one of them is used: "
                  "the one in the folder with the highest priority (the user folder wins over "
                  "the system ones)"),
    "otherde": _("Entries meant for other desktop environments (OnlyShowIn / NotShowIn)"),
}


class FilterRow(Gtk.ListBoxRow):
    def __init__(self, scope, key, text, icon):
        super().__init__()
        self.scope = scope
        self.key = key
        box = Gtk.Box(spacing=10)
        box.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON), False, False, 0)
        box.pack_start(label(text), True, True, 0)
        self.count = label("", css="mx-count", xalign=1.0)
        box.pack_end(self.count, False, False, 0)
        self.add(box)


class AppRow(Gtk.ListBoxRow):
    """One app = one card."""

    def __init__(self, entry):
        super().__init__()
        self.entry = entry
        self.haystack = " ".join([
            entry.name, entry.id, entry.exec_line, entry.comment, entry.generic_name,
            " ".join(entry.keywords), entry.path,
        ]).casefold()
        self.set_tooltip_text(scanner.pretty(entry.path))

        box = Gtk.Box(spacing=12)
        box.pack_start(make_image(entry.icon, 32), False, False, 0)

        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        text.set_valign(Gtk.Align.CENTER)
        text.pack_start(label(entry.name, css="mx-name", ellipsize=True), False, False, 0)
        text.pack_start(label(entry.id, css="mx-sub", ellipsize=True), False, False, 0)
        box.pack_start(text, True, True, 0)

        right = Gtk.Box(spacing=6)
        right.set_valign(Gtk.Align.CENTER)
        for txt, css in entry_chips(entry, compact=True)[:2]:
            right.pack_start(chip(txt, css), False, False, 0)
        state = entry_state(entry)
        status_dot = dot(state)
        status_dot.set_tooltip_text(state_text(state))
        right.pack_start(status_dot, False, False, 0)
        box.pack_end(right, False, False, 0)

        self.add(box)


# --------------------------------------------------------------------------
# Details pane (one card per group of information)
# --------------------------------------------------------------------------

class DetailsPane(Gtk.Box):
    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.win = win
        self.entry = None

        self.stack = Gtk.Stack()
        self.pack_start(self.stack, True, True, 0)
        self.stack.add_named(self._placeholder(), "empty")
        self.stack.add_named(self._loading(), "loading")
        self.stack.add_named(self._build_details(), "details")
        self.stack.set_visible_child_name("loading")

    # ----- construction -----
    def _placeholder(self):
        box = card(spacing=12)
        box.set_valign(Gtk.Align.FILL)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        inner.set_valign(Gtk.Align.CENTER)
        inner.set_vexpand(True)
        img = Gtk.Image.new_from_icon_name("system-search-symbolic", Gtk.IconSize.DIALOG)
        img.set_pixel_size(64)
        add_class(img, "mx-dim")
        inner.pack_start(img, False, False, 0)
        inner.pack_start(label(_("Select an app in the list to see everything about it."),
                               css="mx-dim", xalign=0.5), False, False, 0)
        box.pack_start(inner, True, True, 0)
        return box

    def _loading(self):
        box = card()
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        inner.set_valign(Gtk.Align.CENTER)
        inner.set_vexpand(True)
        spin = Gtk.Spinner()
        spin.set_size_request(32, 32)
        spin.start()
        inner.pack_start(spin, False, False, 0)
        inner.pack_start(label(_("Scanning the menu…"), css="mx-dim", xalign=0.5), False, False, 0)
        box.pack_start(inner, True, True, 0)
        return box

    def _build_details(self):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)

        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_shadow_type(Gtk.ShadowType.NONE)
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        outer.pack_start(self.scroll, True, True, 0)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        content.set_margin_end(8)
        self.scroll.add(content)

        # Header card
        head = card(pad=True)
        hbox = Gtk.Box(spacing=16)
        self.icon_holder = Gtk.Box()
        add_class(self.icon_holder, "mx-bigicon")
        self.icon_holder.set_valign(Gtk.Align.START)
        hbox.pack_start(self.icon_holder, False, False, 0)

        tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        tbox.set_valign(Gtk.Align.CENTER)
        self.title = label("", css="mx-title", wrap=True, selectable=True)
        self.subtitle = label("", css="mx-dim", wrap=True)
        self.chips_box = Gtk.Box(spacing=6)
        self.chips_box.set_margin_top(4)
        tbox.pack_start(self.title, False, False, 0)
        tbox.pack_start(self.subtitle, False, False, 0)
        tbox.pack_start(self.chips_box, False, False, 0)
        hbox.pack_start(tbox, True, True, 0)
        head.pack_start(hbox, False, False, 0)
        content.pack_start(head, False, False, 0)

        # Status banner
        self.banner = Gtk.Box(spacing=12)
        add_class(self.banner, "mx-banner")
        self.banner_icon = Gtk.Image()
        self.banner_icon.set_pixel_size(24)
        self.banner_icon.set_valign(Gtk.Align.START)
        self.banner.pack_start(self.banner_icon, False, False, 0)
        bbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.banner_title = label("", css="mx-banner-title")
        self.banner_text = label("", wrap=True, selectable=True)
        bbox.pack_start(self.banner_title, False, False, 0)
        bbox.pack_start(self.banner_text, False, False, 0)
        self.banner.pack_start(bbox, True, True, 0)
        content.pack_start(self.banner, False, False, 0)

        # Groups of information, one card each
        self.g_where = Group(_("Location"))
        self.g_run = Group(_("Execution"))
        self.g_icon = Group(_("Icon"))
        self.g_menu = Group(_("Menu and desktop"))
        for g in (self.g_where, self.g_run, self.g_icon, self.g_menu):
            content.pack_start(g, False, False, 0)

        # Description card
        dbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        dbox.pack_start(label(_("What it does"), css="mx-section"), False, False, 0)
        dcard = card(spacing=6, pad=True)
        self.desc_label = label("", css="mx-val", wrap=True, selectable=True)
        self.kw_label = label("", css="mx-val mx-dim", wrap=True, selectable=True)
        dcard.pack_start(self.desc_label, False, False, 0)
        dcard.pack_start(self.kw_label, False, False, 0)
        dbox.pack_start(dcard, False, False, 0)
        content.pack_start(dbox, False, False, 0)

        # .desktop actions
        self.g_actions = Group(_("Shortcut actions"))
        content.pack_start(self.g_actions, False, False, 0)

        # MIME types card
        self.mime_card = card(pad=True)
        self.mime_expander = Gtk.Expander(label=_("MIME types"))
        self.mime_label = label("", css="mx-val mx-mono", wrap=True, selectable=True)
        self.mime_label.set_margin_top(8)
        self.mime_expander.add(self.mime_label)
        self.mime_card.pack_start(self.mime_expander, False, False, 0)
        content.pack_start(self.mime_card, False, False, 0)

        # Action card
        bar = Gtk.Box(spacing=8)
        add_class(bar, "mx-card", "mx-actionbar")
        self.btn_test = Gtk.Button(label=_("Test run"))
        add_class(self.btn_test, "suggested-action")
        self.btn_test.connect("clicked", lambda b: self.win.action_test())
        self.btn_folder = Gtk.Button(label=_("Open folder"))
        self.btn_folder.connect("clicked", lambda b: self.win.action_folder())
        self.btn_copy = Gtk.Button(label=_("Copy path"))
        self.btn_copy.connect("clicked", lambda b: self.win.action_copy())
        self.btn_raw = Gtk.Button(label=_("View .desktop"))
        self.btn_raw.connect("clicked", lambda b: self.win.action_raw())
        for b in (self.btn_test, self.btn_folder, self.btn_copy, self.btn_raw):
            bar.pack_start(b, False, False, 0)

        self.btn_trash = Gtk.Button(label=_("Move to trash"))
        add_class(self.btn_trash, "destructive-action")
        self.btn_trash.connect("clicked", lambda b: self.win.action_trash())
        self.btn_hide = Gtk.Button(label=_("Hide from menu"))
        add_class(self.btn_hide, "destructive-action")
        self.btn_hide.connect("clicked", lambda b: self.win.action_hide())
        bar.pack_end(self.btn_trash, False, False, 0)
        bar.pack_end(self.btn_hide, False, False, 0)
        outer.pack_end(bar, False, False, 0)
        return outer

    # ----- state -----
    def show_loading(self):
        self.entry = None
        self.stack.set_visible_child_name("loading")

    def show_empty(self):
        self.entry = None
        self.stack.set_visible_child_name("empty")

    # ----- fill in -----
    def show_entry(self, e):
        self.entry = e
        self.stack.set_visible_child_name("details")
        self.scroll.get_vadjustment().set_value(0)

        clear(self.icon_holder)
        self.icon_holder.add(make_image(e.icon, 64))
        self.icon_holder.show_all()

        self.title.set_text(e.name)
        self.subtitle.set_text(e.generic_name or "; ".join(e.categories[:4]) or e.id)

        clear(self.chips_box)
        for txt, css in entry_chips(e):
            self.chips_box.pack_start(chip(txt, css), False, False, 0)
        self.chips_box.show_all()

        self._update_banner(e)
        self._rebuild_groups(e)
        self._update_description(e)
        self._update_buttons(e)

        threading.Thread(target=self._fetch_owners, args=(e,), daemon=True).start()

    def _update_banner(self, e):
        state = entry_state(e)
        ctx = self.banner.get_style_context()
        for s in ("ok", "warn", "orphan"):
            ctx.remove_class("mx-banner-" + s)
        ctx.add_class("mx-banner-" + state)

        lines = []
        if state == "orphan":
            icon, title = "dialog-error-symbolic", _("Orphan")
            lines.append(e.orphan_reason)
            if e.menu_issues:
                lines.append("")
                lines.append(_("It also does not appear in the menu:"))
                lines += ["• " + m for m in e.menu_issues]
        elif state == "warn":
            icon, title = "dialog-warning-symbolic", _("Not shown in the menu")
            lines += ["• " + m for m in e.menu_issues]
        else:
            icon, title = "emblem-ok-symbolic", _("Active and visible in the menu")
            if e.command_path:
                lines.append(_("Executable found at %s") % scanner.pretty(e.command_path))
            else:
                lines.append(_("Ready to use (D-Bus activation, no direct executable)."))
        self.banner_icon.set_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR)
        self.banner_icon.set_pixel_size(24)
        self.banner_title.set_text(title)
        self.banner_text.set_text("\n".join(lines))

    def _rebuild_groups(self, e):
        file_text = scanner.pretty(e.path)
        if e.realpath != e.path:
            file_text += "\n→ " + scanner.pretty(e.realpath)

        self.g_where.fill([
            (_("File"), file_text, True),
            (_("ID"), e.id, False),
            (_("Origin"), "%s  (%s)" % (e.origin_label, scanner.pretty(e.directory)), False),
        ])
        # Package owner arrives later, from a thread
        self.g_where.extra.pack_start(Gtk.Separator(), False, False, 0)
        self.g_where.extra.pack_start(prop_row(_("Package"), _("Fetching…")), False, False, 0)
        self.g_where.extra.show_all()

        run = [(_("Executable (Exec)"), e.exec_line or "—", True)]
        if e.command:
            run.append((_("Command"),
                        scanner.pretty(e.command_path) if e.command_path
                        else _("%s  (not found)") % e.command,
                        True))
        if e.try_exec:
            run.append((_("TryExec"), e.try_exec, True))
        if e.work_path:
            run.append((_("Working folder"), e.work_path, True))
        run.append((_("Runs in terminal"), _("Yes") if e.terminal else _("No"), False))
        self.g_run.fill(run)

        icon_file = resolve_icon_path(e.icon)
        if e.icon:
            icon_rows = [
                (_("Icon (name)"), e.icon, True),
                (_("Icon file"), scanner.pretty(icon_file) if icon_file else _("not found"), True),
            ]
        else:
            icon_rows = [(_("Icon"), _("— (no icon set)"), False)]
        self.g_icon.fill(icon_rows)

        menu = []
        if e.categories:
            menu.append((_("Categories"), "; ".join(e.categories), False))
        if e.wm_class:
            menu.append((_("Window class"), e.wm_class, True))
        if e.only_show_in:
            menu.append((_("Only show in"), "; ".join(e.only_show_in), False))
        if e.not_show_in:
            menu.append((_("Do not show in"), "; ".join(e.not_show_in), False))
        if e.shadowed_by:
            menu.append((_("Overridden by"), scanner.pretty(e.shadowed_by), True))
        if e.shadows:
            menu.append((_("Replaces"), "\n".join(scanner.pretty(p) for p in e.shadows), True))
        self.g_menu.fill(menu)

    def _update_description(self, e):
        self.desc_label.set_text(e.comment or _(
            "This shortcut has no description. "
            "Check the “Executable (Exec)” field and the package to find out what it is."))
        self.kw_label.set_text((_("Keywords: %s") % "; ".join(e.keywords)) if e.keywords else "")
        self.kw_label.set_visible(bool(e.keywords))

        self.g_actions.fill([(n, x or "—", True) for n, x in e.actions])

        self.mime_card.set_visible(bool(e.mime_types))
        self.mime_expander.set_label(_("MIME types (%d)") % len(e.mime_types))
        self.mime_label.set_text("\n".join(e.mime_types))

    def _update_buttons(self, e):
        usable = not e.invalid
        self.btn_test.set_sensitive(usable)
        self.btn_raw.set_sensitive(usable)
        hidden = scanner.is_menu_hidden(e)
        self.btn_hide.set_label(_("Show in menu") if hidden else _("Hide from menu"))
        self.btn_hide.set_sensitive(usable)
        self.btn_hide.set_tooltip_text(
            _("Creates or edits a file in ~/.local/share/applications.\n"
              "It never touches system files and can be undone."))
        self.btn_trash.set_visible(scanner.can_trash(e))

    # ----- owner (asynchronous) -----
    def _fetch_owners(self, e):
        result = scanner.owners(e)
        GLib.idle_add(self._apply_owners, e, result)

    def _apply_owners(self, e, result):
        if self.entry is not e:
            return False
        extra = self.g_where.extra
        clear(extra)
        rows = result or [(_("Package"), _("not identified"))]
        for k, v in rows:
            extra.pack_start(Gtk.Separator(), False, False, 0)
            extra.pack_start(prop_row(k, v), False, False, 0)
        extra.show_all()
        return False


# --------------------------------------------------------------------------
# Main window
# --------------------------------------------------------------------------

class MainWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="MenuXRay")
        self.set_default_size(1240, 780)
        self.entries = []
        self.rows_by_path = {}
        self.counts = {}
        self.query = ""
        self.scope = "system"
        self.filter_key = "all"
        self.generation = 0
        self.toast_source = 0
        self.floating = {}      # independent windows that are open (About, .desktop viewers, ...)

        # Modern title bar
        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.set_title("MenuXRay")
        self.header = header
        self.set_titlebar(header)

        refresh = Gtk.Button.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON)
        refresh.set_tooltip_text(_("Rescan (F5)"))
        refresh.connect("clicked", lambda b: self.refresh())
        header.pack_start(refresh)

        # Main menu (About, Quit) - packed first so it ends up at the far right
        menu = Gio.Menu()
        launcher_section = Gio.Menu()
        launcher_section.append(_("New launcher…"), "app.new-launcher")
        menu.append_section(None, launcher_section)
        app_section = Gio.Menu()
        app_section.append(_("About MenuXRay"), "app.about")
        app_section.append(_("Quit"), "app.quit")
        menu.append_section(None, app_section)
        menu_btn = Gtk.MenuButton()
        menu_btn.set_image(Gtk.Image.new_from_icon_name("open-menu-symbolic", Gtk.IconSize.BUTTON))
        menu_btn.set_menu_model(menu)
        menu_btn.set_tooltip_text(_("Main menu"))
        header.pack_end(menu_btn)

        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text(_("Filter by name, ID or command…"))
        self.search.set_width_chars(34)
        self.search.connect("search-changed", self.on_search)
        header.pack_end(self.search)

        # Body
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(root)

        self.infobar = Gtk.InfoBar()
        self.infobar.set_show_close_button(True)
        self.infobar.set_no_show_all(True)
        self.infolabel = Gtk.Label()
        self.infolabel.set_line_wrap(True)
        self.infolabel.set_xalign(0)
        self.infobar.get_content_area().add(self.infolabel)
        self.infobar.connect("response", lambda b, r: b.hide())
        root.pack_start(self.infobar, False, False, 0)

        # The page colour goes on the content area AND on the body itself. The 12 px frame is
        # done with CSS padding (see .mx-body): a widget paints its own padding, but it never
        # paints its margins, which is what used to leave a frame in the window colour.
        add_class(root, "mx-page")
        body = Gtk.Box(spacing=12)
        add_class(body, "mx-page", "mx-body")
        root.pack_start(body, True, True, 0)

        # Left column: one filter card per scope (System on top, User below)
        self.filter_lists = {}
        self.filter_rows = {}
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        left.set_margin_end(2)
        for scope, title, icon in SCOPES:
            left.pack_start(self._build_filter_card(scope, title, icon), False, False, 0)
        lscroll = Gtk.ScrolledWindow()
        lscroll.set_shadow_type(Gtk.ShadowType.NONE)
        lscroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        lscroll.add(left)
        leftcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        leftcol.set_size_request(230, -1)
        leftcol.pack_start(lscroll, True, True, 0)
        leftcol.pack_start(self._build_legend(), False, False, 0)
        body.pack_start(leftcol, False, False, 0)

        # Middle column: one card per app
        self.list = Gtk.ListBox()
        self.list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        add_class(self.list, "mx-list")
        self.list.set_filter_func(self.filter_func)
        self.list.connect("row-selected", self.on_row_selected)
        ph = label(_("No application matches the filter."), css="mx-placeholder", xalign=0.5)
        ph.show()
        self.list.set_placeholder(ph)
        mscroll = Gtk.ScrolledWindow()
        mscroll.set_shadow_type(Gtk.ShadowType.NONE)
        mscroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        mscroll.set_size_request(390, -1)
        mscroll.add(self.list)
        self.list_scroll = mscroll
        body.pack_start(mscroll, False, False, 0)

        # Right column: one card per group of information
        self.details = DetailsPane(self)
        body.pack_start(self.details, True, True, 0)

        self.connect("key-press-event", self.on_key)
        self.show_all()
        self.infobar.hide()
        self.filter_lists["system"].select_row(self.filter_rows[("system", "all")])
        self.search.grab_focus()
        self.refresh()

    def _build_filter_card(self, scope, title, icon):
        box = card()
        head = Gtk.Box(spacing=8)
        add_class(head, "mx-card-head")
        head.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON), False, False, 0)
        head.pack_start(label(title, css="mx-card-title"), False, False, 0)
        if scope == "user":
            # New launchers only ever go to the user's own folder, so the button lives here
            add_btn = Gtk.Button.new_from_icon_name("list-add-symbolic", Gtk.IconSize.BUTTON)
            add_btn.set_relief(Gtk.ReliefStyle.NONE)
            add_btn.set_tooltip_text(_("New launcher…"))
            add_btn.connect("clicked", lambda b: self.action_new_launcher())
            head.pack_end(add_btn, False, False, 0)
        box.pack_start(head, False, False, 0)

        lb = Gtk.ListBox()
        lb.set_selection_mode(Gtk.SelectionMode.SINGLE)
        add_class(lb, "mx-filters")
        for item in FILTERS:
            if item is None:
                sep_row = Gtk.ListBoxRow()
                sep_row.set_selectable(False)
                sep_row.set_activatable(False)
                sep_row.add(Gtk.Separator())
                lb.add(sep_row)
                continue
            key, text, ficon, _fn = item
            row = FilterRow(scope, key, text, ficon)
            row.set_tooltip_text(FILTER_TIPS[key])
            self.filter_rows[(scope, key)] = row
            lb.add(row)
        lb.connect("row-selected", self.on_filter_selected)
        lb.connect("row-activated", self.on_filter_activated)
        self.filter_lists[scope] = lb
        box.pack_start(lb, False, False, 0)
        return box

    def _build_legend(self):
        """Card that explains the colours of the status dots."""
        box = card()
        head = Gtk.Box(spacing=8)
        add_class(head, "mx-card-head")
        head.pack_start(Gtk.Image.new_from_icon_name("dialog-information-symbolic", Gtk.IconSize.BUTTON),
                        False, False, 0)
        head.pack_start(label(_("Legend"), css="mx-card-title"), False, False, 0)
        box.pack_start(head, False, False, 0)

        rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        rows.set_margin_start(14)
        rows.set_margin_end(14)
        rows.set_margin_top(4)
        rows.set_margin_bottom(14)
        for state in ("ok", "warn", "orphan"):
            row = Gtk.Box(spacing=10)
            status_dot = dot(state)
            status_dot.set_valign(Gtk.Align.START)
            status_dot.set_margin_top(4)
            row.pack_start(status_dot, False, False, 0)
            text = label(state_text(state), css="mx-val", wrap=True)
            text.set_max_width_chars(24)
            row.pack_start(text, True, True, 0)
            rows.pack_start(row, False, False, 0)
        box.pack_start(rows, False, False, 0)
        return box

    # ----- shortcuts -----
    def on_key(self, _w, ev):
        ctrl = ev.state & Gdk.ModifierType.CONTROL_MASK
        if ctrl and ev.keyval in (Gdk.KEY_f, Gdk.KEY_F):
            self.search.grab_focus()
            return True
        if ev.keyval == Gdk.KEY_F5 or (ctrl and ev.keyval in (Gdk.KEY_r, Gdk.KEY_R)):
            self.refresh()
            return True
        return False

    # ----- messages -----
    def toast(self, text, error=False):
        self.infobar.set_message_type(Gtk.MessageType.ERROR if error else Gtk.MessageType.INFO)
        self.infolabel.set_text(text)
        self.infobar.show()
        self.infolabel.show()
        if self.toast_source:
            GLib.source_remove(self.toast_source)
        self.toast_source = GLib.timeout_add_seconds(7, self._hide_toast)

    def _hide_toast(self):
        self.infobar.hide()
        self.toast_source = 0
        return False

    # ----- loading data -----
    def refresh(self, keep_path=None):
        if keep_path is None and self.details.entry is not None:
            keep_path = self.details.entry.path
        self.generation += 1
        gen = self.generation
        self.details.show_loading()
        self.header.set_subtitle(_("Scanning…"))

        def work():
            entries = scanner.scan()
            GLib.idle_add(self.populate, entries, keep_path, gen)

        threading.Thread(target=work, daemon=True).start()

    def populate(self, entries, keep_path, gen):
        if gen != self.generation:
            return False
        self.entries = entries
        self.rows_by_path = {}
        for row in self.list.get_children():
            self.list.remove(row)

        # Counters; rows with nothing in them are hidden (except "All")
        self.counts = {}
        for (scope, key), row in self.filter_rows.items():
            count = sum(1 for e in entries if e.scope == scope and FILTER_FUNCS[key](e))
            self.counts[(scope, key)] = count
            row.count.set_text(str(count))
            row.set_visible(count > 0 or key == "all")

        # If the selected filter just became empty, go back to "All" of that card
        if self.filter_key != "all" and self.counts.get((self.scope, self.filter_key), 0) == 0:
            self.filter_lists[self.scope].select_row(self.filter_rows[(self.scope, "all")])

        it = iter(entries)

        def step():
            if gen != self.generation:
                return False
            for _n in range(40):
                try:
                    entry = next(it)
                except StopIteration:
                    self.finish_populate(keep_path)
                    return False
                row = AppRow(entry)
                row.show_all()
                self.rows_by_path[entry.path] = row
                self.list.add(row)
            return True

        GLib.idle_add(step)
        return False

    def finish_populate(self, keep_path):
        self.update_subtitle()
        row = self.rows_by_path.get(keep_path) if keep_path else None
        if row is not None:
            self.list.select_row(row)
            self.scroll_to_row(row)
        else:
            self.details.show_empty()

    def update_subtitle(self):
        total = len(self.entries)
        orphans = sum(1 for e in self.entries if e.orphan)
        shown = sum(1 for r in self.rows_by_path.values() if self.filter_func(r))
        if shown != total:
            text = _("%d of %d entries") % (shown, total)
        else:
            text = ngettext("%d entry", "%d entries", total) % total
        if orphans:
            text += "  ·  " + ngettext("%d orphan", "%d orphans", orphans) % orphans
        self.header.set_subtitle(text)

    # ----- filtering -----
    def filter_func(self, row):
        e = row.entry
        if e.scope != self.scope or not FILTER_FUNCS[self.filter_key](e):
            return False
        return not self.query or self.query in row.haystack

    def on_filter_selected(self, listbox, row):
        if row is None:
            return
        # Only one filter is active across both cards
        for other in self.filter_lists.values():
            if other is not listbox:
                other.unselect_all()
        self.scope = row.scope
        self.filter_key = row.key
        self.list.invalidate_filter()
        self.clear_selection()
        self.update_subtitle()

    def on_filter_activated(self, _listbox, _row):
        # Clicking the filter that is already selected does not change the selection,
        # but it should still take the app back to the "nothing selected" state.
        self.clear_selection()

    def clear_selection(self):
        """Nothing selected: the right column goes back to how it looks when the app starts."""
        self.list.unselect_all()
        self.details.show_empty()

    def on_search(self, entry):
        self.query = entry.get_text().strip().casefold()
        self.list.invalidate_filter()
        # An app that the search just hid from the list must not stay open on the right
        selected = self.list.get_selected_row()
        if selected is not None and not self.filter_func(selected):
            self.clear_selection()
        self.update_subtitle()

    def on_row_selected(self, _lb, row):
        if row is None:
            if self.entries:
                self.details.show_empty()
            return
        self.details.show_entry(row.entry)

    # ----- actions -----
    @property
    def current(self):
        return self.details.entry

    def open_floating(self, key, build):
        """
        Open an independent window, or bring it to the front if it is already open.
        These windows are not modal: each one can be moved on its own, and several can be open.
        """
        existing = self.floating.get(key)
        if existing is not None:
            existing.present()
            return existing
        win = build()
        self.floating[key] = win
        win.connect("destroy", lambda w: self.floating.pop(key, None))
        return win

    def select_filter(self, scope, key):
        self.filter_lists[scope].select_row(self.filter_rows[(scope, key)])

    def scroll_to_row(self, row):
        """Bring a card into view (best effort: the list must be laid out first)."""
        def do():
            try:
                coords = row.translate_coordinates(self.list, 0, 0)
                if coords:
                    self.list_scroll.get_vadjustment().set_value(max(0, coords[1] - 80))
            except Exception:  # noqa: BLE001
                pass
            return False
        GLib.timeout_add(150, do)

    def action_new_launcher(self):
        def taken_ids():
            return {e.id for e in self.entries}

        def create(fields):
            try:
                path = scanner.create_launcher(fields, taken_ids())
            except OSError as exc:
                self.toast(_("Could not create the launcher: %s") % exc, error=True)
                return
            self.toast(_("Launcher “%s” created: %s") % (fields["name"], scanner.pretty(path)))
            self.select_filter("user", "all")
            self.refresh(keep_path=path)

        self.open_floating("new-launcher", lambda: open_launcher_dialog(
            self, taken_ids, make_image, load_pixbuf, create))

    def action_test(self):
        e = self.current
        try:
            info = Gio.DesktopAppInfo.new_from_filename(e.path)
            if info is None:
                raise RuntimeError(_("GIO could not parse the .desktop file."))
            info.launch([], None)
            self.toast(_("“%s” was launched.") % e.name)
        except Exception as exc:  # noqa: BLE001
            self.toast(_("Could not launch “%s”: %s") % (e.name, exc), error=True)

    def action_folder(self):
        e = self.current
        folder = os.path.dirname(e.realpath if os.path.exists(e.realpath) else e.path)
        try:
            Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(folder).get_uri(), None)
        except GLib.Error as exc:
            self.toast(_("Could not open the folder: %s") % exc.message, error=True)

    def action_copy(self):
        e = self.current
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(e.path, -1)
        self.toast(_("Path copied: %s") % e.path)

    def action_raw(self):
        e = self.current
        try:
            text = scanner.read_text(e.path)
        except OSError as exc:
            self.toast(_("Could not read the file: %s") % exc, error=True)
            return

        def build():
            dlg = Gtk.Dialog(title=scanner.pretty(e.path), transient_for=self, destroy_with_parent=True)
            dlg.add_button(_("Close"), Gtk.ResponseType.CLOSE)
            dlg.set_default_size(780, 540)
            view = Gtk.TextView()
            view.set_editable(False)
            view.set_monospace(True)
            view.set_left_margin(14)
            view.set_right_margin(14)
            view.set_top_margin(12)
            view.set_bottom_margin(12)
            view.get_buffer().set_text(text)
            scroll = Gtk.ScrolledWindow()
            scroll.add(view)
            scroll.set_vexpand(True)
            dlg.get_content_area().pack_start(scroll, True, True, 0)
            dlg.connect("response", lambda d, r: d.destroy())
            dlg.show_all()
            return dlg

        # An independent window: it can be moved on its own, and one per file can be open
        self.open_floating("raw:" + e.path, build)

    def action_hide(self):
        e = self.current
        hide = not scanner.is_menu_hidden(e)
        try:
            target = scanner.set_hidden(e, hide)
        except (OSError, ValueError) as exc:
            self.toast(_("Could not change the entry: %s") % exc, error=True)
            return
        if hide:
            self.toast(_("“%s” hidden. File: %s") % (e.name, scanner.pretty(target)))
        elif target:
            self.toast(_("“%s” is visible in the menu again.") % e.name)
        else:
            self.toast(_("“%s” is visible again (override removed).") % e.name)
        self.refresh(keep_path=e.path)

    def action_trash(self):
        e = self.current
        dlg = Gtk.MessageDialog(transient_for=self, modal=True,
                                message_type=Gtk.MessageType.QUESTION,
                                buttons=Gtk.ButtonsType.CANCEL,
                                text=_("Move “%s” to the trash?") % e.name)
        dlg.format_secondary_text(
            _("Only the shortcut %s is moved. The application itself is not uninstalled.")
            % scanner.pretty(e.path))
        dlg.add_button(_("Move to trash"), Gtk.ResponseType.OK)
        answer = dlg.run()
        dlg.destroy()
        if answer != Gtk.ResponseType.OK:
            return
        try:
            Gio.File.new_for_path(e.path).trash(None)
        except GLib.Error as exc:
            self.toast(_("Could not move to the trash: %s") % exc.message, error=True)
            return
        self.toast(_("Shortcut “%s” moved to the trash.") % e.name)
        self.refresh(keep_path="")


# --------------------------------------------------------------------------
# About dialog
# --------------------------------------------------------------------------

def link(url, text):
    """Markup for a clickable link."""
    return '<a href="%s">%s</a>' % (GLib.markup_escape_text(url), GLib.markup_escape_text(text))


def about_text(markup, css=None):
    lab = Gtk.Label()
    lab.set_markup(markup)
    lab.set_line_wrap(True)
    lab.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    lab.set_justify(Gtk.Justification.CENTER)
    lab.set_xalign(0.5)
    if css:
        add_class(lab, *css.split())
    return lab


def build_about(parent):
    """Build and show the About window (independent, not modal) and return it."""
    esc = GLib.markup_escape_text
    dlg = Gtk.Dialog(title=_("About MenuXRay"), transient_for=parent, destroy_with_parent=True)
    dlg.set_default_size(540, 740)
    dlg.add_button(_("Close"), Gtk.ResponseType.CLOSE)

    scroll = Gtk.ScrolledWindow()
    scroll.set_shadow_type(Gtk.ShadowType.NONE)
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_vexpand(True)
    dlg.get_content_area().pack_start(scroll, True, True, 0)

    col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    for side, size in (("start", 32), ("end", 32), ("top", 24), ("bottom", 12)):
        getattr(col, "set_margin_" + side)(size)
    scroll.add(col)

    # Logo, name and version
    logo = Gtk.Image()
    pixbuf = load_app_pixbuf(112)
    if pixbuf is not None:
        logo.set_from_pixbuf(pixbuf)
    else:
        # Installed under the name "menuxray"? Otherwise a generic icon.
        name = "menuxray" if Gtk.IconTheme.get_default().has_icon("menuxray") else "system-search"
        logo.set_from_icon_name(name, Gtk.IconSize.DIALOG)
        logo.set_pixel_size(96)
    col.pack_start(logo, False, False, 0)
    col.pack_start(about_text(esc("MenuXRay"), css="mx-about-title"), False, False, 0)
    col.pack_start(about_text(esc(_("Version %s") % APP_VERSION + "  ·  " + _("October 2026")),
                              css="mx-dim"), False, False, 0)

    # What it does and where the data comes from
    col.pack_start(about_text(esc(_(
        "An X-ray for your application menu. See what every entry is, where it lives, "
        "which package owns it and whether it still works. Hide the entries you do not "
        "want, safely and reversibly."))), False, False, 6)
    col.pack_start(about_text(esc(_(
        "Designed for Linux desktops with GTK 3, such as GNOME, XFCE and LXQt."))), False, False, 0)
    col.pack_start(about_text(esc(_(
        "The entries come from the .desktop files described by the %(desktop)s, found in the "
        "folders defined by the %(basedir)s: system, user, Flatpak and Snap.")) % {
            "desktop": link(DESKTOP_SPEC_URL, _("Desktop Entry Specification")),
            "basedir": link(XDG_SPEC_URL, _("XDG Base Directory Specification")),
        }), False, False, 0)
    col.pack_start(about_text(esc(_(
        "The package that owns each entry is found with dpkg, rpm or pacman, "
        "when one of them is installed."))), False, False, 0)

    # Technologies used
    heading = about_text("<b>%s</b>" % esc(_("Technologies used")))
    heading.set_xalign(0.0)
    heading.set_justify(Gtk.Justification.LEFT)
    heading.set_margin_top(8)
    col.pack_start(heading, False, False, 0)

    tech = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    tech.set_margin_start(10)
    for text in (
        _("Python 3 and PyGObject"),
        _("GTK 3 with the built-in Adwaita theme and custom CSS for a GTK 4 look"),
        _("GLib and GIO to launch apps and move files to the trash"),
        _("freedesktop.org Desktop Entry and XDG specifications"),
        _("Symbolic icons from your desktop's icon theme (Adwaita by default)"),
    ):
        row = Gtk.Box(spacing=8)
        bullet = Gtk.Label(label="•")
        bullet.set_yalign(0.0)
        row.pack_start(bullet, False, False, 0)
        item = label(text, wrap=True)
        item.set_yalign(0.0)
        row.pack_start(item, True, True, 0)
        tech.pack_start(row, False, False, 0)
    col.pack_start(tech, False, False, 0)

    note = about_text(esc(_(
        "The icon is original artwork inspired by the style of the Papirus icon theme; "
        "nothing was copied from it.")), css="mx-dim")
    note.set_margin_top(6)
    col.pack_start(note, False, False, 0)

    col.pack_start(about_text(esc(_("GitHub: %s")) % link(GITHUB_URL, GITHUB_URL.replace("https://", ""))),
                   False, False, 6)

    dlg.connect("response", lambda d, r: d.destroy())
    dlg.show_all()
    return dlg


# --------------------------------------------------------------------------
# Application
# --------------------------------------------------------------------------

class App(Gtk.Application):
    def __init__(self, args):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.args = args
        self.window = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        GLib.set_application_name("MenuXRay")
        self.set_app_icon()
        self.setup_theme()
        self.load_css()
        theme = Gtk.IconTheme.get_default()
        for extra in (os.path.join(scanner.HOME, ".local/share/flatpak/exports/share/icons"),
                      "/var/lib/flatpak/exports/share/icons"):
            if os.path.isdir(extra):
                theme.append_search_path(extra)

        about = Gio.SimpleAction.new("about", None)
        about.connect("activate", self.on_about)
        self.add_action(about)
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda a, p: self.quit())
        self.add_action(quit_action)
        self.set_accels_for_action("app.quit", ["<Primary>q"])
        new_launcher = Gio.SimpleAction.new("new-launcher", None)
        new_launcher.connect("activate", lambda a, p: self.window and self.window.action_new_launcher())
        self.add_action(new_launcher)
        self.set_accels_for_action("app.new-launcher", ["<Primary>n"])

    def set_app_icon(self):
        """Window icon: the SVG, or the installed "menuxray" icon, or a generic one."""
        pixbufs = [pb for pb in (load_app_pixbuf(n) for n in (32, 48, 64, 128)) if pb is not None]
        if pixbufs:
            Gtk.Window.set_default_icon_list(pixbufs)
        elif Gtk.IconTheme.get_default().has_icon("menuxray"):
            Gtk.Window.set_default_icon_name("menuxray")
        else:
            Gtk.Window.set_default_icon_name("system-search")

    def on_about(self, _action, _param):
        self.window.open_floating("about", lambda: build_about(self.window))

    def setup_theme(self):
        settings = Gtk.Settings.get_default()
        if self.args.system_theme:
            if self.args.dark:
                settings.set_property("gtk-application-prefer-dark-theme", True)
            return
        current = settings.get_property("gtk-theme-name") or ""
        dark = bool(settings.get_property("gtk-application-prefer-dark-theme")) or "dark" in current.lower()
        if self.args.dark:
            dark = True
        if self.args.light:
            dark = False
        settings.set_property("gtk-theme-name", "Adwaita")
        settings.set_property("gtk-application-prefer-dark-theme", dark)

    def load_css(self):
        provider = Gtk.CssProvider()
        try:
            provider.load_from_path(os.path.join(APP_DIR, "style.css"))
        except GLib.Error as exc:
            print("Warning: could not load style.css: %s" % exc.message, file=sys.stderr)
            return
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        if self.window is None:
            self.window = MainWindow(self)
        self.window.present()


def main():
    parser = argparse.ArgumentParser(description="MenuXRay - an X-ray for your application menu")
    parser.add_argument("--system-theme", action="store_true",
                        help="use the desktop's GTK theme instead of the built-in Adwaita")
    parser.add_argument("--dark", action="store_true", help="force the dark theme")
    parser.add_argument("--light", action="store_true", help="force the light theme")
    parser.add_argument("--version", action="version", version="MenuXRay " + APP_VERSION)
    args, _unknown = parser.parse_known_args()
    # Makes the window class match the .desktop file (StartupWMClass), so the desktop
    # shows the right icon and groups the windows under it.
    Gdk.set_program_class(APP_ID)
    return App(args).run([sys.argv[0]])


if __name__ == "__main__":
    sys.exit(main())
