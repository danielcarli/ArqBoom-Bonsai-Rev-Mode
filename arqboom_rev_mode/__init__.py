# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""ArqBoom Bonsai Rev Mode: a Blender tab with a ribbon, a properties palette and a project browser for Bonsai.

It only arranges the interface: drawing and editing are done by Bonsai's own tools.
"""
from time import time

import bpy
from bpy.app.handlers import persistent

from . import annotate, commands, drawings, families, gridlines, modify, palettes, poche, quantities, ribbon, schedules, shortcuts, tab, tags, views
from .i18n import tr

MODULES = (commands, drawings, annotate, quantities, families, tags, schedules, modify, shortcuts, ribbon, palettes, tab)
known_objects = set()
undone = []                       # not empty when tick() has to look at the view again
hidden_panels = []                # Blender's own panels of the Tool tab, changed so as not to show in our palettes


def update_cut(self, context):
    if context.workspace and context.workspace.get(views.MARK):
        views.update_clip(context.window, self.cut_height)


def update_tab(self, context):
    """A click on a tab brings the buttons back when the ribbon is collapsed."""
    if tab.collapsed() and context.workspace and context.workspace.get(views.MARK):
        tab.set_collapsed(context.window, False)


def update_perspective(self, context):
    override = views.view_context(context.window)
    kind, _ = views.current(context.workspace)
    if override and context.workspace.get(views.MARK) and kind in views.ANGLES and kind != "PLAN":
        override["space_data"].region_3d.view_perspective = "PERSP" if self.perspective else "ORTHO"
        override["area"].tag_redraw()


def redraw(self=None, context=None):
    for window in bpy.context.window_manager.windows:
        if window.workspace.get(views.MARK):
            for area in window.screen.areas:
                area.tag_redraw()


def measure(name):
    return bpy.props.FloatProperty(name=name, subtype="DISTANCE", unit="LENGTH", precision=3, step=1)


class ARQREV_PG_state(bpy.types.PropertyGroup):
    tab: bpy.props.EnumProperty(name="Tab", items=ribbon.TAB_ITEMS, update=update_tab)
    cut_height: bpy.props.FloatProperty(name="Cut Height", subtype="DISTANCE", unit="LENGTH", default=1.2, min=0.1, max=10, precision=2, step=5,
                                        update=update_cut)
    quantities: bpy.props.StringProperty()         # see quantities.Watch
    show_plans: bpy.props.BoolProperty(name="Floor Plans", default=True)
    show_3d: bpy.props.BoolProperty(name="3D Views", default=True)
    show_isometrics: bpy.props.BoolProperty(name="Room Isometrics", default=True)
    show_elevations: bpy.props.BoolProperty(name="Elevations", default=False)
    show_rooms: bpy.props.BoolProperty(name="Rooms", default=False)
    show_categories: bpy.props.BoolProperty(name="Visible Categories", default=True)
    show_drawings: bpy.props.BoolProperty(name="Drawings", default=False)
    search: bpy.props.StringProperty(name="Search", options={"TEXTEDIT_UPDATE"})
    browser: bpy.props.EnumProperty(items=[("VIEWS", "Views", ""), ("FAMILIES", "Families", "")])
    perspective: bpy.props.BoolProperty(name="Perspective", default=False, update=update_perspective)
    kinds: bpy.props.StringProperty(default="Wall|Door")   # open branches of the families
    family: bpy.props.StringProperty()             # the last one selected in the browser
    # fields of the properties palette, and the values last read from the project
    signature: bpy.props.StringProperty()
    editable: bpy.props.StringProperty()
    name: bpy.props.StringProperty(name="Name")
    length: measure("Length")
    width: measure("Width")
    height: measure("Height")
    offset: measure("Base Offset")
    read_length: measure("Length")
    read_width: measure("Width")
    read_height: measure("Height")
    read_offset: measure("Base Offset")


class ARQREV_preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    language: bpy.props.EnumProperty(
        name="Language",
        items=[
            ("AUTO", "Automatic", "The language of Blender or, when Blender is in English, the language of the computer"),
            ("EN", "English", ""),
            ("PT", "Português (Brasil)", ""),
            ("ES", "Español", ""),
        ],
        update=redraw,
    )

    collapsed: bpy.props.BoolProperty(name="Collapsed Ribbon", options={"HIDDEN"})
    shortcuts: bpy.props.BoolProperty(name="Two-Letter Shortcuts", default=True)

    def draw(self, context):
        self.layout.prop(self, "language", text=tr("Language"), translate=False)
        self.layout.prop(self, "shortcuts", text=tr("Two-Letter Shortcuts"), translate=False)


class ARQREV_OT_language(bpy.types.Operator):
    bl_idname = "arqrev.language"
    bl_label = "Language"
    bl_options = {"INTERNAL"}

    language: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    def execute(self, context):
        context.preferences.addons[__package__].preferences.language = self.language
        context.preferences.is_dirty = True       # Blender keeps it for the next time
        workspace = views.rev_workspace()
        if workspace:
            workspace.name = tr("Rev Mode")
        return {"FINISHED"}


class ARQREV_MT_language(bpy.types.Menu):
    bl_label = "Language"

    def draw(self, context):
        chosen = context.preferences.addons[__package__].preferences.language
        for item in ARQREV_preferences.bl_rna.properties["language"].enum_items:
            name = tr("Automatic") if item.identifier == "AUTO" else item.name
            icon = "RADIOBUT_ON" if item.identifier == chosen else "RADIOBUT_OFF"
            self.layout.operator("arqrev.language", text=name, icon=icon, translate=False).language = item.identifier


CLASSES = (ARQREV_PG_state, ARQREV_preferences, ARQREV_OT_language, ARQREV_MT_language)


def draw_enter(self, context):
    if not context.workspace.get(views.MARK):
        self.layout.operator("arqrev.enter", text=tr("Rev Mode"), icon="WORKSPACE", translate=False)


def tick():
    """Keep the palettes and the isolated view up to date with what happens in the project."""
    global known_objects
    try:
        context = bpy.context
        window = next((w for w in context.window_manager.windows if w.workspace.get(views.MARK)), None)
        annotate.match_paper(window is not None)
        if window is None:
            return 1.0
        current = {o.session_uid for o in bpy.data.objects}
        new = current - known_objects
        if known_objects and new and len(new) < 200:
            views.include_new(window, [o for o in bpy.data.objects if o.session_uid in new])
        known_objects = current
        if undone:
            undone.clear()
            views.restore(window)
        tab.keep_fitted(window)
        with context.temp_override(window=window, screen=window.screen):
            changed = palettes.read_fields(bpy.context) | quantities.Watch.look(bpy.context, time())
            if poche.update(window, context.window_manager.arqrev.cut_height) | changed | tags.late():
                redraw()
            override = views.view_context(window)
            kind, _ = views.current(window.workspace)
            if override and kind in ("PLAN", "ROOM") and not override["space_data"].region_3d.use_clip_planes and views.bonsai_tool():
                views.update_clip(window, context.window_manager.arqrev.cut_height)
    except Exception as error:                    # the interface must never get in the way of the user's work
        print("ArqBoom Rev Mode:", error)
    return 0.3


@persistent
def project_opened(*_):
    """A new Blender file: forget the previous project."""
    known_objects.clear()
    shortcuts.register()


@persistent
def after_undo(*_):
    undone.append(True)


def not_in_rev_mode(cls, context):
    return palettes.role(context) is None


def outside(poll):
    def not_in_rev_mode_and_poll(cls, context):   # Blender crashes with any other argument here, even with a default
        return palettes.role(context) is None and poll(cls, context)

    return not_in_rev_mode_and_poll


def hide_blender_panels():
    """Keep Blender's own panels of the Tool tab out of our palettes; everywhere else they show as always."""
    for name in ("VIEW3D_PT_active_tool_duplicate", "VIEW3D_PT_tools_object_options", "WORKSPACE_PT_main"):
        cls = getattr(bpy.types, name, None)
        if cls is None:
            continue
        original = cls.__dict__.get("poll")
        if original is not None:
            cls.poll = classmethod(outside(original.__func__))
            hidden_panels.append((cls, original))
            continue
        cls.poll = classmethod(not_in_rev_mode)
        reload_panel(cls)                         # Blender only looks for poll() when the panel is registered
        hidden_panels.append((cls, None))


def show_blender_panels():
    while hidden_panels:
        cls, original = hidden_panels.pop()
        if original is not None:
            cls.poll = original
        else:
            del cls.poll
            reload_panel(cls)


def reload_panel(cls):
    children = [c for c in map(lambda n: getattr(bpy.types, n), dir(bpy.types)) if getattr(c, "bl_parent_id", "") == cls.__name__]
    for c in (*children, cls):
        bpy.utils.unregister_class(c)
    for c in (cls, *children):
        bpy.utils.register_class(c)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    for module in MODULES:
        for c in module.CLASSES:
            bpy.utils.register_class(c)
    bpy.types.WindowManager.arqrev = bpy.props.PointerProperty(type=ARQREV_PG_state)
    hide_blender_panels()
    poche.register()
    gridlines.register()
    tags.register()
    shortcuts.register()
    bpy.types.UI_MT_button_context_menu.prepend(drawings.draw_context_menu)
    bpy.types.VIEW3D_MT_editor_menus.append(draw_enter)
    bpy.app.handlers.load_post.append(project_opened)
    bpy.app.handlers.undo_post.append(after_undo)
    bpy.app.handlers.redo_post.append(after_undo)
    bpy.app.timers.register(tick, first_interval=1, persistent=True)


def unregister():
    annotate.stop()
    annotate.match_paper(False)
    poche.unregister()
    gridlines.unregister()
    tags.unregister()
    shortcuts.unregister()
    for window in bpy.context.window_manager.windows:      # what a command that was waiting for a click leaves behind
        window.cursor_modal_restore()
    for workspace in bpy.data.workspaces:
        workspace.status_text_set(None)
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
    bpy.app.handlers.load_post.remove(project_opened)
    bpy.app.handlers.undo_post.remove(after_undo)
    bpy.app.handlers.redo_post.remove(after_undo)
    bpy.types.UI_MT_button_context_menu.remove(drawings.draw_context_menu)
    bpy.types.VIEW3D_MT_editor_menus.remove(draw_enter)
    show_blender_panels()
    del bpy.types.WindowManager.arqrev
    for module in reversed(MODULES):
        for c in reversed(module.CLASSES):
            bpy.utils.unregister_class(c)
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
    commands.free_icons()
