# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""Dimensions, texts and lines on the open drawing, placed by clicking. The annotations themselves are Bonsai's."""
import blf
import bpy
import gpu
from bpy_extras.view3d_utils import location_3d_to_region_2d, region_2d_to_origin_3d, region_2d_to_vector_3d
from gpu_extras.batch import batch_for_shader
from mathutils import Vector
from mathutils.geometry import intersect_line_plane, intersect_point_line

from . import views
from .i18n import tr

SNAP = 12                         # pixels between the pointer and a corner for the corner to be used
RING = [(0, 0)] + [(x * 9, y * 9) for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (-0.7, 0.7), (0.7, -0.7), (-0.7, -0.7))]
CROSS = 0.08                      # m
WHITE, BLACK = (1, 1, 1, 1), (0.02, 0.02, 0.02, 1)
COLOUR = (0.0, 0.45, 0.85, 1.0)
# clicks that each kind of annotation needs, and what to ask for at each one
STEPS = {
    "DIMENSION": ("Click the first point", "Click the second point. Shift: keep it straight", "Click where the dimension line goes"),
    "LINEWORK": ("Click the first point", "Click the second point. Shift: keep it straight"),
    "TEXT_LEADER": ("Click what the text is about", "Click where the text goes"),
    "TEXT": ("Click where the text goes",),
    "SECTION_LEVEL": ("Click the level to mark",),
    "TAG": ("Click a door, a window, a room or any other piece",),
}


class Pointer:
    """Turns the mouse position into a point on the plane of the drawing, close to the corners of what is drawn there."""

    def __init__(self, context, camera):
        self.region, self.view, self.scene = context.region, context.region_data, context.scene
        self.depsgraph = context.evaluated_depsgraph_get()
        self.camera = camera
        matrix = camera.matrix_world
        self.forward = -(matrix.to_3x3() @ Vector((0, 0, 1))).normalized()
        # annotations sit just in front of the camera, as Bonsai puts them
        self.plane = matrix.translation + self.forward * (camera.data.clip_start + 0.05)

    def piece(self, x, y):
        """The objects under the mouse, the nearest first."""
        found = []
        for dx, dy in RING:
            origin = self.free((x + dx, y + dy))
            hit = origin and self.scene.ray_cast(self.depsgraph, origin, self.forward, distance=self.camera.data.clip_end)
            if hit and hit[0] and hit[4].original not in found:
                found.append(hit[4].original)
        return found

    def on_plane(self, point):
        return point - self.forward * (point - self.plane).dot(self.forward)

    def pixel(self, point):
        return location_3d_to_region_2d(self.region, self.view, point)

    def at(self, x, y):
        """(point, snapped)"""
        best, distance, edge, edge_distance = None, SNAP, None, SNAP / 2
        mouse = Vector((x, y))
        for dx, dy in RING:
            origin = self.free((x + dx, y + dy))
            if origin is None:
                continue
            hit, _, _, face, obj, matrix = self.scene.ray_cast(self.depsgraph, origin, self.forward, distance=self.camera.data.clip_end)
            if not hit or obj.type != "MESH":
                continue
            mesh = obj.evaluated_get(self.depsgraph).data
            if not 0 <= face < len(mesh.polygons):
                continue
            corners = [self.on_plane(matrix @ mesh.vertices[i].co) for i in mesh.polygons[face].vertices]
            pixels = [self.pixel(c) for c in corners]
            if None in pixels:
                continue
            for corner, pixel in zip(corners, pixels):
                if (pixel - mouse).length < distance:
                    best, distance = corner, (pixel - mouse).length
            for i, pixel in enumerate(pixels):
                if (pixel - pixels[i - 1]).length < 1:
                    continue
                near, share = intersect_point_line(mouse, pixels[i - 1], pixel)
                gap = (near.to_2d() - mouse).length
                if 0 <= share <= 1 and gap < edge_distance:
                    edge, edge_distance = corners[i - 1].lerp(corners[i], share), gap
        if best or edge:
            return best or edge, True
        return self.free((x, y)), False

    def free(self, position):
        origin = region_2d_to_origin_3d(self.region, self.view, position)
        direction = region_2d_to_vector_3d(self.region, self.view, position)
        return intersect_line_plane(origin, origin + direction, self.plane, self.forward)


def straight(first, second, camera):
    """The second point moved to be exactly beside or above the first one."""
    axes = camera.matrix_world.to_3x3()
    right, up = axes.col[0].normalized(), axes.col[1].normalized()
    way = second - first
    x, y = way.dot(right), way.dot(up)
    return first + (right * x if abs(x) >= abs(y) else up * y)


def moved_aside(first, second, pointer, forward):
    """Both points of a dimension, moved sideways up to the pointer."""
    across = (second - first).cross(forward).normalized()
    shift = across * (pointer - first).dot(across)
    return first + shift, second + shift


def add(object_type, points):
    """Create the annotation on the open drawing. choose() selects it."""
    from bonsai.bim.module.drawing.annotation import Annotator
    import bonsai.core.drawing as core
    import bonsai.tool as tool

    drawing = tool.Drawing.get_document_props().get_active_drawing()
    first, last = points[0], points[-1]
    if object_type == "SECTION_LEVEL":            # a short line, towards the right of the drawing
        first, last = first + tool.Ifc.get_object(drawing).matrix_world.to_3x3().col[0].normalized(), first
    # Bonsai puts every new annotation in the middle of the drawing: it asks this function for the place
    original = Annotator.__dict__["get_placeholder_coords"]
    Annotator.get_placeholder_coords = staticmethod(lambda *_: (first, last, last, first))
    try:
        obj = core.add_annotation(tool.Ifc, tool.Collector, tool.Drawing, drawing=drawing, object_type=object_type, relating_type=None, enable_editing=False)
    finally:
        Annotator.get_placeholder_coords = original
    if obj.type == "EMPTY":
        obj.empty_display_size = CROSS
    return obj


def choose(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def smaller_crosses(tool, drawing):
    """Bonsai shows each text over a cross of two metres, to select it by."""
    for element in tool.Drawing.get_group_elements(tool.Drawing.get_drawing_group(drawing)):
        obj = tool.Ifc.get_object(element)
        if obj and obj.type == "EMPTY":
            obj.empty_display_size = CROSS


def match_paper(on_paper):
    """Bonsai writes in white, for its dark background. On the white of our tab the drawings are written in black.
    A colour that the user chose in the preferences of Bonsai is left alone."""
    preferences = next((a.preferences for a in bpy.context.preferences.addons if a.module.split(".")[-1] == "bonsai"), None)
    if not hasattr(preferences, "decorations_colour"):
        return
    present = tuple(round(c, 3) for c in preferences.decorations_colour)
    if present == (WHITE if on_paper else BLACK):
        preferences.decorations_colour = BLACK if on_paper else WHITE


previews = []                     # draw handler of the running annotation


def stop():
    """Take away the preview, also when the add-on is turned off in the middle of an annotation."""
    while previews:
        bpy.types.SpaceView3D.draw_handler_remove(previews.pop(), "WINDOW")


class ClickOperator:
    """Asks for the clicks of STEPS[self.object_type] on the open drawing."""

    bl_options = {"REGISTER", "UNDO", "INTERNAL"}

    def invoke(self, context, event):
        tool = views.bonsai_tool()
        drawing = tool and tool.Drawing.get_document_props().get_active_drawing()
        camera = tool.Ifc.get_object(drawing) if drawing else None
        if camera is None or self.object_type not in STEPS or context.region_data is None:
            return {"CANCELLED"}
        self.pointer, self.points, self.mouse, self.snapped = Pointer(context, camera), [], None, False
        stop()
        previews.append(bpy.types.SpaceView3D.draw_handler_add(self.draw_preview, (), "WINDOW", "POST_PIXEL"))
        self.ask(context)
        context.window.cursor_modal_set("CROSSHAIR")
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def ask(self, context):
        context.workspace.status_text_set(f"{tr(STEPS[self.object_type][len(self.points)])}.   {tr('Esc: cancel')}")

    def modal(self, context, event):
        if event.type in {"MIDDLEMOUSE", "WHEELUPMOUSE", "WHEELDOWNMOUSE"}:
            return {"PASS_THROUGH"}
        if event.type in {"ESC", "RIGHTMOUSE"}:
            return self.end(context, {"CANCELLED"})
        if event.type not in {"MOUSEMOVE", "LEFTMOUSE"}:
            return {"RUNNING_MODAL"}
        x, y = event.mouse_region_x, event.mouse_region_y
        if not (0 <= x < context.region.width and 0 <= y < context.region.height):
            return self.end(context, {"CANCELLED"}) if event.type == "LEFTMOUSE" else {"RUNNING_MODAL"}
        self.mouse, self.snapped = self.pointer.at(x, y)
        if self.mouse and event.shift and len(self.points) == 1:
            self.mouse = straight(self.points[0], self.mouse, self.pointer.camera)
        context.area.tag_redraw()
        if event.type != "LEFTMOUSE" or event.value != "PRESS" or self.mouse is None:
            return {"RUNNING_MODAL"}
        if self.points and (self.mouse - self.points[0]).length < 0.001 and len(self.points) == 1:
            return {"RUNNING_MODAL"}              # the same point twice
        self.points.append(self.mouse)
        if len(self.points) < len(STEPS[self.object_type]):
            self.ask(context)
            return {"RUNNING_MODAL"}
        return self.finish(context)

    def placed(self):
        """The points so far and the pointer, as they would be in the annotation."""
        points = list(self.points)
        if len(points) < len(STEPS[self.object_type]) and self.mouse:
            points.append(self.mouse)
        if len(points) == 3:
            points = list(moved_aside(*points, self.pointer.forward))
        return points

    def draw_preview(self):
        if bpy.context.region != self.pointer.region or self.mouse is None:
            return
        pixels = [p for p in map(self.pointer.pixel, self.placed()) if p]
        shader = gpu.shader.from_builtin("UNIFORM_COLOR")
        shader.uniform_float("color", COLOUR)
        if len(pixels) > 1:
            batch_for_shader(shader, "LINE_STRIP", {"pos": pixels}).draw(shader)
            if self.object_type == "DIMENSION":
                length = (self.placed()[1] - self.placed()[0]).length
                units = bpy.context.scene.unit_settings
                text = bpy.utils.units.to_string(units.system if units.system != "NONE" else "METRIC", "LENGTH", length, precision=3)
                middle = (pixels[0] + pixels[1]) / 2
                blf.size(0, 16)
                blf.color(0, *COLOUR)
                blf.position(0, middle.x + 8, middle.y + 8, 0)
                blf.draw(0, text)
        here = self.pointer.pixel(self.mouse)
        if self.snapped and here:
            x, y, s = here.x, here.y, 6
            batch_for_shader(shader, "LINE_LOOP", {"pos": [(x - s, y - s), (x + s, y - s), (x + s, y + s), (x - s, y + s)]}).draw(shader)

    def end(self, context, result):
        stop()
        context.workspace.status_text_set(None)
        context.window.cursor_modal_restore()
        context.area.tag_redraw()
        return result


class ARQREV_OT_annotate(ClickOperator, bpy.types.Operator):
    bl_idname = "arqrev.annotate"
    bl_label = "Annotate"

    object_type: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    def finish(self, context):
        from bonsai.bim.ifc import IfcStore

        self.points = self.placed()
        try:
            IfcStore.execute_ifc_operator(self, context)
        except Exception as error:                # Ctrl+Z takes back what was already written
            print("ArqBoom Rev Mode:", error)
            self.report({"WARNING"}, tr("Bonsai could not create the annotation"))
            return self.end(context, {"CANCELLED"})
        self.end(context, None)
        if self.object_type in {"TEXT", "TEXT_LEADER"}:
            bpy.ops.bim.edit_text_popup()
        return {"FINISHED"}

    def _execute(self, context):
        choose(add(self.object_type, self.points))


CLASSES = (ARQREV_OT_annotate,)
