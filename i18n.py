# -*- coding: utf-8 -*-
# MenuXRay - an X-ray for your application menu
# Copyright (c) 2026 MenuXRay contributors
# SPDX-License-Identifier: MIT
"""
i18n.py - gettext setup for MenuXRay.

All messages in the code are written in English (they are the gettext msgids).
A Portuguese (Portugal) translation ships in locale/pt_PT. When the system
language is pt_PT the app is shown in Portuguese; in every other language it
stays in English, because gettext falls back to the msgid when no catalogue is
found.

Usage in other modules:
    from i18n import _, ngettext
"""

import gettext
import os

DOMAIN = "menuxray"

_HERE = os.path.dirname(os.path.abspath(__file__))

# Looked up in order: next to the source (running from a checkout), then the
# usual system locations (installed from a package).
LOCALE_DIRS = (
    os.path.join(_HERE, "locale"),
    "/usr/local/share/locale",
    "/usr/share/locale",
)


def _load():
    for localedir in LOCALE_DIRS:
        try:
            return gettext.translation(DOMAIN, localedir=localedir)
        except OSError:
            continue
    return gettext.NullTranslations()


_translation = _load()


def _(message):
    return _translation.gettext(message)


def ngettext(singular, plural, n):
    return _translation.ngettext(singular, plural, n)
