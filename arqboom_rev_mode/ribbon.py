# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""The ribbon: tabs across the top of the window, each with groups of large buttons."""
import bpy

from . import quantities, tab, views
from .commands import COMMANDS, allowed, icon_id
from .i18n import preferences, tr

TABS = {                          # name, and groups of commands
    "ARCHITECTURE": ("Architecture", (
        ("wall", "door", "window", "column", "beam", "floor", "roof"),
        ("stair", "railing"),
        ("room",),
        ("component", "types"),
        ("new_level", "new_grid"),
    )),
    "ANNOTATE": ("Annotate", (
        ("measure",),
        ("plan_drawing", "section_drawing", "elevation_drawing"),
        ("dimension", "text", "leader", "level", "line"),
        ("tag", "tag_all"),
    )),
    "MODIFY": ("Modify", (
        ("select",),
        ("move", "copy", "rotate", "array", "mirror", "delete"),
        ("trim", "extend", "align", "offset", "split", "merge", "attach", "flip"),
        ("measure",),
    )),
    "QUANTITIES": ("Quantities", (
        ("quantities",),
        ("openings_schedule", "rooms_schedule", "pieces_schedule", "spreadsheet"),
    )),
    "VIEW": ("View", (
        ("plan_drawing", "section_drawing", "elevation_drawing"),
    )),
}
ICON_SCALE = 1.4                  # height of the large icons, in buttons
BUTTON_WIDTH = 4


TAB_ITEMS = [(key, name, "") for key, (name, _) in TABS.items()]


def draw_button(row, name, context):
    """A large icon with its name below; the whole of it is one button."""
    command = COMMANDS[name]
    column = row.column(align=True)
    column.ui_units_x = max(BUTTON_WIDTH, 0.55 * len(tr(command.label)))
    column.enabled = allowed(name, context)
    # the icon is drawn in a row of almost no height, so that the button that comes next covers it
    icon = column.row()
    icon.ui_units_y = 0.01
    icon.alignment = "CENTER"
    icon.template_icon(icon_value=icon_id(command.icon), scale=ICON_SCALE)
    cover = column.row(align=True)
    cover.scale_y = ICON_SCALE
    cover.operator("arqrev.command", text="", emboss=False).command = name
    column.operator("arqrev.command", text=tr(command.label), translate=False, emboss=False).command = name


def draw_view_options(row, context):
    override = views.view_context(context.window)
    if override is None:
        return
    space = override["space_data"]
    column = row.box().column(align=True)
    line = column.row(align=True)
    line.prop(space.shading, "type", text="", expand=True)
    line = column.row(align=True)
    line.prop(space.shading, "show_xray", text=tr("See Through"), translate=False, toggle=True)
    line.prop(space.overlay, "show_wireframes", text=tr("All Edges"), translate=False, toggle=True)
    column = row.box().column(align=True)
    column.prop(space, "show_region_header", text=tr("Blender Menus"), translate=False, toggle=True)
    column.prop(space, "show_region_toolbar", text=tr("Bonsai Toolbar"), translate=False, toggle=True)
    if preferences():
        row.box().column().prop(preferences(), "shortcuts", text=tr("Two-Letter Shortcuts"), translate=False)


class ARQREV_PT_ribbon(bpy.types.Panel):
    bl_space_type = "VIEW_3D"                     # the Tool tab of the Properties editor shows these panels too
    bl_region_type = "UI"
    bl_category = "Tool"
    bl_label = "Ribbon"
    bl_options = {"HIDE_HEADER"}
    bl_order = 0

    @classmethod
    def poll(cls, context):
        from .palettes import role

        return role(context) == "RIBBON"

    def draw(self, context):
        layout, state = self.layout, context.window_manager.arqrev
        bar = layout.split(factor=0.75)           # a spacer would push the groups below to the right as well
        row = bar.row(align=True)
        row.alignment = "LEFT"
        for name in ("open", "save", "undo", "redo"):
            button = row.row(align=True)
            button.enabled = allowed(name, context)
            button.operator("arqrev.command", text="", icon=COMMANDS[name].icon).command = name
        row.separator(factor=2)
        tabs = row.row(align=True)
        tabs.alignment = "LEFT"
        for key, (name, _) in TABS.items():
            part = tabs.row(align=True)
            part.ui_units_x = 6
            part.prop_enum(state, "tab", key, text=tr(name), translate=False)
        row.separator(factor=2)
        quantities.draw_state(row.row(), context)
        end = bar.row(align=True)
        end.alignment = "RIGHT"
        language = end.row(align=True)
        language.ui_units_x = 5
        language.menu("ARQREV_MT_language", text=tr("Language"), translate=False, icon="WORLD")
        end.operator("arqrev.leave", text=tr("Leave Rev Mode"), translate=False, icon="X")
        collapsed = tab.collapsed()
        end.operator("arqrev.collapse", text="", icon="TRIA_DOWN" if collapsed else "TRIA_UP")
        if collapsed:
            return

        row = layout.row()
        row.alignment = "LEFT"
        for buttons in TABS[state.tab][1]:
            line = row.box().row(align=True)
            for button in buttons:
                draw_button(line, button, context)
        if state.tab == "VIEW":
            draw_view_options(row, context)


CLASSES = (ARQREV_PT_ribbon,)
