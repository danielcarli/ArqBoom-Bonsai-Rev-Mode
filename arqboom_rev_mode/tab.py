# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""The Rev Mode tab: a Blender workspace with the ribbon on top, the palettes at the left and one 3D viewport."""
import bpy

from . import views
from .i18n import tr

RIBBON_HEIGHT = 94                # pixels at Blender's normal interface size
COLLAPSED_HEIGHT = 34             # same, with only the row of tabs
PALETTE_WIDTH = 300
PROPERTIES_SHARE = 0.4           # of the height of the left column

fitted = {}                       # window pointer: size of the window and of the interface that the ribbon was fitted to
previous = {}                     # window pointer: name of the tab to go back to


def split(window, area, direction, factor):
    """Split an area, the first part being the bottom or the left. The positions are only right after the next redraw."""
    with bpy.context.temp_override(window=window, screen=window.screen, area=area, region=area.regions[-1]):
        bpy.ops.screen.area_split(direction=direction, factor=factor)


def redrawn(window):
    """Wait until Blender has given every area its place; until then a new one has no size."""
    yield
    while any(a.width < 2 or a.height < 2 for a in window.screen.areas):
        yield


def collapsed():
    addon = bpy.context.preferences.addons.get(__package__)
    return bool(addon and addon.preferences.collapsed)


def ribbon_height():
    return round((COLLAPSED_HEIGHT if collapsed() else RIBBON_HEIGHT) * bpy.context.preferences.system.ui_scale)


def fit_ribbon(window):
    """Give the ribbon of the open tab the height of its buttons, moving the border below it."""
    screen = window.screen
    ribbon = max((a for a in screen.areas if a.type == "PROPERTIES"), key=lambda a: a.width, default=None)
    if ribbon is None or screen.show_fullscreen or not any(a.y < ribbon.y for a in screen.areas):
        return                                    # the user maximized an area, or closed the ones below
    fitted[window.as_pointer()] = signature(window)
    delta = ribbon.height - ribbon_height()
    if abs(delta) > 1:
        with bpy.context.temp_override(window=window, screen=screen):
            bpy.ops.screen.area_move(x=ribbon.x + ribbon.width // 2, y=ribbon.y - 1, delta=delta)


def signature(window):
    return window.width, window.height, bpy.context.preferences.system.ui_scale


def keep_fitted(window):
    """Blender stretches the ribbon with the window; the buttons keep their size. A height set by hand is left alone."""
    if fitted.get(window.as_pointer()) != signature(window):
        fit_ribbon(window)


def make_palette(area):
    """Turn the area into a Properties editor that shows the Tool tab alone, where our panels are."""
    area.type = "PROPERTIES"
    space = area.spaces.active
    space.context = "TOOL"
    space.show_region_header = False


def hide_tabs(window, area):
    bar = next((r for r in area.regions if r.type == "NAVIGATION_BAR"), None)
    if bar and bar.width > 1:
        with bpy.context.temp_override(window=window, screen=window.screen, area=area, region=bar):
            bpy.ops.screen.region_toggle(region_type="NAVIGATION_BAR")


def style_viewport(space):
    """White background, no grid, and element edges, as on a drawing. These settings belong to this viewport only."""
    shading, overlay = space.shading, space.overlay
    shading.type = "SOLID"
    shading.light = "STUDIO"
    shading.color_type = "MATERIAL"
    shading.background_type = "VIEWPORT"
    shading.background_color = views.PAPER
    shading.show_object_outline = True
    shading.object_outline_color = (0.1, 0.1, 0.1)
    shading.show_cavity = True
    shading.cavity_type = "SCREEN"
    shading.show_xray = False
    overlay.show_overlays = True
    overlay.show_wireframes, overlay.wireframe_threshold = False, 1.0
    for name in ("show_floor", "show_ortho_grid", "show_axis_x", "show_axis_y", "show_axis_z", "show_cursor", "show_text",
                 "show_object_origins", "show_relationship_lines"):
        setattr(overlay, name, False)
    space.show_region_header = False
    space.show_region_toolbar = False
    space.show_region_ui = False
    space.show_region_tool_header = True          # the options of the running tool, as in an options bar
    space.show_gizmo_navigate = True


class ARQREV_OT_enter(bpy.types.Operator):
    bl_idname = "arqrev.enter"
    bl_label = "Rev Mode"

    @classmethod
    def description(cls, context, properties):
        return tr("Open the Rev Mode tab: ribbon, properties and project browser")

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def execute(self, context):
        self.window = context.window
        if not context.workspace.get(views.MARK):
            previous[self.window.as_pointer()] = context.workspace.name
        self.base = context.workspace if views.view_area(context.screen) else next(
            (w for w in bpy.data.workspaces if not w.get(views.MARK) and any(views.view_area(s) for s in w.screens)), None)
        ready = views.rev_workspace()
        if self.base is None and ready is None:
            self.report({"ERROR"}, tr("No tab with a 3D viewport was found"))
            return {"CANCELLED"}
        self.steps, self.waited = (self.reopen(ready) if ready else self.build()), 0
        # a change of tab only takes effect on the next redraw, hence one step per timer tick
        self.timer = context.window_manager.event_timer_add(0.1, window=self.window)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type != "TIMER":
            return {"RUNNING_MODAL"}
        self.waited += 1
        try:
            if self.waited > 100:                 # about 10 s
                raise RuntimeError(tr("Blender did not switch tabs, please try again"))
            next(self.steps)
            return {"RUNNING_MODAL"}
        except StopIteration:
            result = {"FINISHED"}
        except (RuntimeError, ReferenceError) as error:
            self.report({"ERROR"}, str(error))
            result = {"CANCELLED"}
        context.window_manager.event_timer_remove(self.timer)
        return result

    def reopen(self, workspace):
        if self.window.workspace != workspace:
            self.window.workspace = workspace
        yield
        while self.window.workspace != workspace:
            yield
        yield from redrawn(self.window)
        fit_ribbon(self.window)

    def build(self):
        window = self.window
        if window.workspace != self.base:         # even setting the same tab again would clash with the duplicate below
            window.workspace = self.base
            yield
        before = set(bpy.data.workspaces)
        bpy.ops.workspace.duplicate()
        yield
        while not set(bpy.data.workspaces) - before:
            yield
        workspace = (set(bpy.data.workspaces) - before).pop()
        if window.workspace != workspace:
            window.workspace = workspace
        yield
        while window.workspace != workspace:
            yield
        for key in [k for k in workspace.keys() if k.startswith("arqboom_")]:   # copied from another of our tabs
            del workspace[key]
        workspace.name = tr("Rev Mode")
        yield
        viewport = views.view_area(window.screen)
        yield from self.close_others(viewport)
        viewport = views.view_area(window.screen)
        space = viewport.spaces.active
        with bpy.context.temp_override(**views.view_context(window)):
            if space.region_quadviews:
                bpy.ops.screen.region_quadview()
            if space.local_view:
                bpy.ops.view3d.localview(frame_selected=False)
        yield from redrawn(window)
        scale = bpy.context.preferences.system.ui_scale
        height = min(0.4, ribbon_height() / viewport.height)
        split(window, viewport, "HORIZONTAL", 1 - height)
        yield from redrawn(window)
        below, ribbon = sorted(window.screen.areas, key=lambda a: a.y)
        make_palette(ribbon)
        split(window, below, "VERTICAL", min(0.4, PALETTE_WIDTH * scale / below.width))
        yield from redrawn(window)
        left = min((a for a in window.screen.areas if a.type == "VIEW_3D"), key=lambda a: a.x)
        make_palette(left)
        split(window, left, "HORIZONTAL", 1 - PROPERTIES_SHARE)
        yield from redrawn(window)
        for area in window.screen.areas:
            if area.type == "PROPERTIES":
                hide_tabs(window, area)
        style_viewport(views.view_area(window.screen).spaces.active)
        fit_ribbon(window)
        workspace[views.MARK] = 1
        yield
        with bpy.context.temp_override(**views.view_context(window)):
            bpy.ops.wm.tool_set_by_id(name="builtin.select_box")
        if views.bonsai_tool():
            views.show(window, "PROJECT", "", bpy.context.window_manager.arqrev.cut_height)

    def close_others(self, viewport):
        """Leave a single area in the tab. An area can only be closed when a neighbour takes its place, hence the loop."""
        window = self.window
        while len(window.screen.areas) > 1:
            count = len(window.screen.areas)
            for area in [a for a in window.screen.areas if a != viewport]:
                with bpy.context.temp_override(window=window, screen=window.screen, area=area, region=area.regions[-1]):
                    try:
                        bpy.ops.screen.area_close()
                    except RuntimeError:
                        continue
                if len(window.screen.areas) < count:
                    break
            else:
                raise RuntimeError(tr("Blender could not arrange the tab. Try again from the BIM or Layout tab"))
            yield


class ARQREV_OT_leave(bpy.types.Operator):
    bl_idname = "arqrev.leave"
    bl_label = "Leave Rev Mode"

    @classmethod
    def description(cls, context, properties):
        return tr("Go back to the previous tab. The project stays open")

    def execute(self, context):
        workspaces = bpy.data.workspaces
        name = previous.get(context.window.as_pointer())
        target = workspaces.get(name) if name else None
        target = target or workspaces.get("BIM") or next((w for w in workspaces if not w.get(views.MARK)), None)
        if target:
            context.window.workspace = target
        return {"FINISHED"}


class ARQREV_OT_collapse(bpy.types.Operator):
    bl_idname = "arqrev.collapse"
    bl_label = "Collapse Ribbon"

    @classmethod
    def description(cls, context, properties):
        return tr("Show the buttons of the ribbon" if collapsed() else "Leave only the row of tabs, for more room on the screen")

    @classmethod
    def poll(cls, context):
        return bool(context.workspace.get(views.MARK))

    def execute(self, context):
        set_collapsed(context.window, not collapsed())
        return {"FINISHED"}


def set_collapsed(window, value):
    bpy.context.preferences.addons[__package__].preferences.collapsed = value
    bpy.context.preferences.is_dirty = True       # Blender keeps it for the next time
    fit_ribbon(window)


CLASSES = (ARQREV_OT_enter, ARQREV_OT_leave, ARQREV_OT_collapse)
