# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""Two-letter shortcuts, as W A for a wall. They only work in the 3D viewport of the Rev Mode tab, and can be turned off."""
import bpy

from . import views
from .commands import COMMANDS, allowed
from .i18n import preferences, tr

KEYS = {
    "WA": "wall", "DR": "door", "WN": "window", "CL": "column", "BM": "beam", "SB": "floor", "RF": "roof", "ST": "stair", "RL": "railing",
    "CM": "component", "RM": "room", "LL": "new_level", "GR": "new_grid",
    "MV": "move", "CO": "copy", "RO": "rotate", "DE": "delete", "AR": "array", "MM": "mirror", "OF": "offset", "SL": "split", "TR": "trim",
    "EX": "extend", "AL": "align", "MD": "select", "AT": "attach",
    "DI": "dimension", "TX": "text", "TG": "tag", "ME": "measure",
}
WAIT = 2.0                        # s for the second letter
added = []                        # (keymap, item)


def of(command):
    """The letters of a command, or an empty text."""
    return next((keys for keys, name in KEYS.items() if name == command), "")


def turned_on():
    prefs = preferences()
    return bool(prefs and prefs.shortcuts)


class ARQREV_OT_shortcut(bpy.types.Operator):
    bl_idname = "arqrev.shortcut"
    bl_label = "Two-Letter Shortcut"
    bl_options = {"INTERNAL"}

    first: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def poll(cls, context):                       # when it answers False the key does what it does in the rest of Blender
        return bool(context.workspace and context.workspace.get(views.MARK) and context.mode == "OBJECT" and turned_on() and views.bonsai_tool())

    def invoke(self, context, event):
        choices = [f"{keys}: {tr(COMMANDS[name].label)}" for keys, name in KEYS.items() if keys[0] == self.first]
        if not choices:
            return {"PASS_THROUGH"}
        context.workspace.status_text_set("     ".join(choices))
        self.timer = context.window_manager.event_timer_add(WAIT, window=context.window)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type in {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE", "LEFT_SHIFT", "RIGHT_SHIFT"} or event.value == "RELEASE":
            return {"PASS_THROUGH"}
        if event.type == "TIMER" and self.timer.time_duration < WAIT:
            return {"PASS_THROUGH"}
        self.cancel(context)
        name = KEYS.get(self.first + event.type)
        if name is None:
            return {"CANCELLED"}
        if allowed(name, context):
            bpy.ops.arqrev.command("INVOKE_DEFAULT", True, command=name)
        else:
            needs = "Open a drawing first" if COMMANDS[name].needs == "drawing" else "Select an element first"
            self.report({"WARNING"}, f"{tr(COMMANDS[name].label)}: {tr(needs)}")
        return {"FINISHED"}

    def cancel(self, context):
        context.workspace.status_text_set(None)
        context.window_manager.event_timer_remove(self.timer)


def register():
    """Of the keys that add-ons give to a keymap, Blender looks at the last ones first. So this runs again when the tab opens,
    in case Bonsai was turned on later: it has a G in the same keymap."""
    unregister()
    keymaps = bpy.context.window_manager.keyconfigs.addon
    if keymaps is None:                           # Blender without a window
        return
    keymap = keymaps.keymaps.new(name="Object Mode")
    for letter in sorted({keys[0] for keys in KEYS}):
        item = keymap.keymap_items.new("arqrev.shortcut", letter, "PRESS")
        item.properties.first = letter
        added.append((keymap, item))


def unregister():
    for keymap, item in added:
        keymap.keymap_items.remove(item)
    added.clear()


CLASSES = (ARQREV_OT_shortcut,)
