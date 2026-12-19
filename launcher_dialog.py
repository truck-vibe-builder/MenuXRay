# -*- coding: utf-8 -*-
# MenuXRay - an X-ray for your application menu
# Copyright (c) 2026 MenuXRay contributors
# SPDX-License-Identifier: MIT
"""
launcher_dialog.py - the "New launcher" window.

Asks for the fields of a .desktop file (name, command, icon, ...) and returns
them; scanner.create_launcher() then writes the file to the user's own folder,
~/.local/share/applications. Nothing in the system folders is ever touched.
"""

import os

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

import scanner  # noqa: E402
from i18n import _  # noqa: E402


def _categories():
    """(Desktop Entry main category, label shown to the user)."""
    return [
        ("Utility", _("Utility")),
        ("Development", _("Development")),
        ("Office", _("Office")),
        ("Graphics", _("Graphics")),
        ("Network", _("Internet")),
        ("AudioVideo", _("Sound & Video")),
        ("Education", _("Education")),
        ("Game", _("Games")),
        ("Science", _("Science")),
        ("Settings", _("Settings")),
        ("System", _("System tools")),
    ]


def _field_label(text):
    lab = Gtk.Label(label=text)
    lab.set_xalign(1.0)
    lab.set_yalign(0.5)
    lab.get_style_context().add_class("mx-dim")
    return lab


def _small_label(css):
    lab = Gtk.Label()
    lab.set_xalign(0.0)
    lab.set_line_wrap(True)
    lab.get_style_context().add_class(css)
    return lab


def _attach_image_preview(chooser, load_pixbuf):
    """Show the picture in the file chooser while browsing for an icon."""
    img = Gtk.Image()
    img.show()
    chooser.set_preview_widget(img)

    def update(ch):
        path = ch.get_preview_filename()
        ok = False
        if path and os.path.isfile(path):
            try:
                img.set_from_pixbuf(load_pixbuf(path, 128))
                ok = True
            except (GLib.Error, OSError):
                pass
        ch.set_preview_widget_active(ok)

    chooser.connect("update-preview", update)


def open_launcher_dialog(parent, get_taken_ids, make_image, load_pixbuf, on_create):
    """
    Open the "New launcher" window and return it.

    It is a normal, independent window (not modal): it can be moved on its own and the
    main window stays usable. Nothing blocks; when the user presses "Create launcher" and
    the fields are valid, on_create(fields) is called and the window closes.

    get_taken_ids  function returning the IDs that already exist (a new file never replaces one)
    make_image     function (icon, size) -> Gtk.Image, used for the icon preview
    load_pixbuf    function (path, size) -> GdkPixbuf.Pixbuf, used by the file chooser preview
    on_create      function called with the dict of fields
    """
    dlg = Gtk.Dialog(title=_("New launcher"), transient_for=parent, destroy_with_parent=True,
                     use_header_bar=1)
    dlg.set_default_size(580, -1)
    dlg.add_button(_("Cancel"), Gtk.ResponseType.CANCEL)
    create_btn = dlg.add_button(_("Create launcher"), Gtk.ResponseType.OK)
    create_btn.get_style_context().add_class("suggested-action")
    dlg.set_default_response(Gtk.ResponseType.OK)

    grid = Gtk.Grid()
    grid.set_column_spacing(12)
    grid.set_row_spacing(10)
    for side in ("start", "end", "top", "bottom"):
        getattr(grid, "set_margin_" + side)(24)
    dlg.get_content_area().add(grid)

    def entry(placeholder=""):
        e = Gtk.Entry()
        e.set_hexpand(True)
        e.set_activates_default(True)
        if placeholder:
            e.set_placeholder_text(placeholder)
        return e

    def choose_button():
        return Gtk.Button(label=_("Choose…"))

    row = 0

    # Name
    name_entry = entry()
    grid.attach(_field_label(_("Name")), 0, row, 1, 1)
    grid.attach(name_entry, 1, row, 2, 1)
    row += 1

    # Description
    comment_entry = entry(_("Optional: what does it do?"))
    grid.attach(_field_label(_("Description")), 0, row, 1, 1)
    grid.attach(comment_entry, 1, row, 2, 1)
    row += 1

    # Command + file button
    cmd_entry = entry(_("Command to run, for example: my-app --option"))
    cmd_btn = choose_button()
    grid.attach(_field_label(_("Command")), 0, row, 1, 1)
    grid.attach(cmd_entry, 1, row, 1, 1)
    grid.attach(cmd_btn, 2, row, 1, 1)
    row += 1
    cmd_status = _small_label("mx-dim")
    grid.attach(cmd_status, 1, row, 2, 1)
    row += 1

    # Icon: preview + entry + file button
    icon_box = Gtk.Box(spacing=8)
    icon_holder = Gtk.Box()
    icon_entry = entry(_("Icon name or file"))
    icon_box.pack_start(icon_holder, False, False, 0)
    icon_box.pack_start(icon_entry, True, True, 0)
    icon_btn = choose_button()
    grid.attach(_field_label(_("Icon")), 0, row, 1, 1)
    grid.attach(icon_box, 1, row, 1, 1)
    grid.attach(icon_btn, 2, row, 1, 1)
    row += 1

    # Working folder
    path_entry = entry(_("Optional"))
    path_btn = choose_button()
    grid.attach(_field_label(_("Working folder")), 0, row, 1, 1)
    grid.attach(path_entry, 1, row, 1, 1)
    grid.attach(path_btn, 2, row, 1, 1)
    row += 1

    # Category
    combo = Gtk.ComboBoxText()
    for key, text in _categories():
        combo.append(key, text)
    combo.set_active_id("Utility")
    grid.attach(_field_label(_("Category")), 0, row, 1, 1)
    grid.attach(combo, 1, row, 2, 1)
    row += 1

    # Keywords
    kw_entry = entry(_("Words separated by ;"))
    grid.attach(_field_label(_("Keywords")), 0, row, 1, 1)
    grid.attach(kw_entry, 1, row, 2, 1)
    row += 1

    # Terminal
    terminal_check = Gtk.CheckButton(label=_("Run in a terminal"))
    grid.attach(terminal_check, 1, row, 2, 1)
    row += 1

    # Where it will be saved, and errors
    info = _small_label("mx-dim")
    info.set_margin_top(6)
    grid.attach(info, 0, row, 3, 1)
    row += 1
    error = _small_label("mx-text-bad")
    grid.attach(error, 0, row, 3, 1)

    # ----- behaviour -----
    state = {"timer": 0, "chooser": None}

    def update_info(*args):
        name = name_entry.get_text().strip()
        if name:
            new_id = scanner.launcher_id(name, get_taken_ids())
            info.set_text(_("Will be saved as %s")
                          % scanner.pretty(os.path.join(scanner.USER_APPS, new_id)))
        else:
            info.set_text("")

    def update_command_status(*args):
        text = cmd_entry.get_text().strip()
        ctx = cmd_status.get_style_context()
        ctx.remove_class("mx-text-bad")
        ctx.remove_class("mx-dim")
        if not text:
            cmd_status.set_text("")
            return
        cmd, found = scanner.check_command(text, path_entry.get_text().strip())
        if found:
            cmd_status.set_text(_("Executable found at %s") % scanner.pretty(found))
            ctx.add_class("mx-dim")
        elif cmd:
            cmd_status.set_text(_("The executable “%s” does not exist on the system.") % cmd)
            ctx.add_class("mx-text-bad")
        else:
            cmd_status.set_text("")

    def draw_icon():
        state["timer"] = 0
        for child in icon_holder.get_children():
            icon_holder.remove(child)
        icon_holder.add(make_image(icon_entry.get_text().strip(), 32))
        icon_holder.show_all()
        return False

    def update_icon(*args):
        # Wait a moment after typing, so the icon search does not run on every key
        if state["timer"]:
            GLib.source_remove(state["timer"])
        state["timer"] = GLib.timeout_add(250, draw_icon)

    def choose(title, action, target, accept_label, image_filter=False, start=None):
        if state["chooser"] is not None:           # one file chooser at a time
            state["chooser"].present()
            return
        chooser = Gtk.FileChooserDialog(title=title, transient_for=dlg, action=action,
                                        destroy_with_parent=True)
        chooser.add_button(_("Cancel"), Gtk.ResponseType.CANCEL)
        chooser.add_button(accept_label, Gtk.ResponseType.ACCEPT)
        folder = start if start and os.path.isdir(start) else os.path.expanduser("~")
        chooser.set_current_folder(folder)
        if image_filter:
            flt = Gtk.FileFilter()
            flt.set_name(_("Images"))
            for mime in ("image/svg+xml", "image/png", "image/x-xpixmap"):
                flt.add_mime_type(mime)
            for pattern in ("*.svg", "*.svgz", "*.png", "*.xpm"):
                flt.add_pattern(pattern)
            chooser.add_filter(flt)
            _attach_image_preview(chooser, load_pixbuf)

        def on_chooser_response(ch, response):
            state["chooser"] = None
            chosen = (ch.get_filename() or "") if response == Gtk.ResponseType.ACCEPT else ""
            ch.destroy()
            if chosen:
                target(chosen)

        chooser.connect("response", on_chooser_response)
        state["chooser"] = chooser
        chooser.show()

    cmd_btn.connect("clicked", lambda b: choose(
        _("Choose the program to run"), Gtk.FileChooserAction.OPEN,
        lambda p: cmd_entry.set_text(scanner.quote_exec(p)), _("Open"), start="/usr/bin"))
    icon_btn.connect("clicked", lambda b: choose(
        _("Choose an icon"), Gtk.FileChooserAction.OPEN,
        icon_entry.set_text, _("Open"), image_filter=True,
        start=os.path.join(scanner.HOME, ".local", "share", "icons")))
    path_btn.connect("clicked", lambda b: choose(
        _("Choose the working folder"), Gtk.FileChooserAction.SELECT_FOLDER,
        path_entry.set_text, _("Select")))

    name_entry.connect("changed", update_info)
    cmd_entry.connect("changed", update_command_status)
    path_entry.connect("changed", update_command_status)
    icon_entry.connect("changed", update_icon)

    def close():
        if state["timer"]:
            GLib.source_remove(state["timer"])
            state["timer"] = 0
        dlg.destroy()

    def on_response(_dlg, response):
        if response != Gtk.ResponseType.OK:        # Cancel, Esc or the close button
            close()
            return
        if not name_entry.get_text().strip():
            error.set_text(_("Please enter a name."))
            name_entry.grab_focus()
            return
        if not cmd_entry.get_text().strip():
            error.set_text(_("Please enter the command to run."))
            cmd_entry.grab_focus()
            return
        fields = {
            "name": name_entry.get_text().strip(),
            "comment": comment_entry.get_text().strip(),
            "exec": cmd_entry.get_text().strip(),
            "icon": icon_entry.get_text().strip(),
            "path": path_entry.get_text().strip(),
            "terminal": terminal_check.get_active(),
            "category": combo.get_active_id() or "Utility",
            "keywords": kw_entry.get_text().strip(),
        }
        close()
        on_create(fields)

    def on_destroy(_widget):
        # Also covers the window being closed because its parent was closed
        if state["timer"]:
            GLib.source_remove(state["timer"])
            state["timer"] = 0

    dlg.connect("response", on_response)
    dlg.connect("destroy", on_destroy)
    draw_icon()
    dlg.show_all()
    name_entry.grab_focus()
    return dlg
