# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""Interface language. The source strings are in English; each other language is a dictionary in translations/.

The add-on has its own language setting because many people keep Blender itself in English.
"""
import locale

import bpy

from .translations import es, pt_br

LANGUAGES = {"PT": pt_br.STRINGS, "ES": es.STRINGS}


def preferences():
    addon = bpy.context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


def language():
    """EN, PT or ES. AUTO follows Blender's language, or the computer's when Blender is in English."""
    prefs = preferences()
    chosen = prefs.language if prefs else "AUTO"
    if chosen != "AUTO":
        return chosen
    for name in (bpy.app.translations.locale or "", locale.getlocale()[0] or ""):
        name = name.lower()
        if name.startswith("pt") or name.startswith("portuguese"):
            return "PT"
        if name.startswith("es") or name.startswith("spanish"):
            return "ES"
    return "EN"


def tr(text):
    """The text in the chosen language, or the text itself when it has no translation."""
    return LANGUAGES.get(language(), {}).get(text, text)
