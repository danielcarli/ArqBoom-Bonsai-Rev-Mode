# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""The circles with the name of each grid line, on floor plans. Bonsai draws the lines, but its names are white like the plan."""
from math import cos, pi, sin

import blf
import bpy
import gpu
from bpy_extras.view3d_utils import location_3d_to_region_2d
from gpu_extras.batch import batch_for_shader

from . import views

COLOUR, PAPER = (0.22, 0.22, 0.22, 1.0), (1.0, 1.0, 1.0, 1.0)
RADIUS = 13                       # pixels at Blender's normal interface size
ROUND = [(cos(pi * i / 16), sin(pi * i / 16)) for i in range(33)]
handles = []


def paint():
    context = bpy.context
    if not context.workspace or not context.workspace.get(views.MARK) or views.current(context.workspace)[0] != "PLAN":
        return
    tool = views.bonsai_tool()
    if tool is None or context.area != views.view_area(context.screen) or not context.space_data.overlay.show_overlays:
        return
    scale = context.preferences.system.ui_scale
    for axis in tool.Ifc.get().by_type("IfcGridAxis"):
        obj = tool.Ifc.get_object(axis)
        if obj is None or obj.type != "MESH" or len(obj.data.vertices) < 2 or not obj.visible_get(viewport=context.space_data):
            continue
        ends = [location_3d_to_region_2d(context.region, context.region_data, obj.matrix_world @ v.co) for v in obj.data.vertices[:2]]
        if None in ends or (ends[1] - ends[0]).length < 1:
            continue
        outwards = (ends[1] - ends[0]).normalized() * RADIUS * scale
        bubble(ends[0] - outwards, (axis.AxisTag or "")[:4], scale)
        bubble(ends[1] + outwards, (axis.AxisTag or "")[:4], scale)


def bubble(centre, name, scale):
    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    circle = [(centre.x + x * RADIUS * scale, centre.y + y * RADIUS * scale) for x, y in ROUND]
    inside = [p for a, b in zip(circle, circle[1:]) for p in (tuple(centre), a, b)]
    shader.uniform_float("color", PAPER)
    batch_for_shader(shader, "TRIS", {"pos": inside}).draw(shader)
    shader.uniform_float("color", COLOUR)
    batch_for_shader(shader, "LINE_STRIP", {"pos": circle}).draw(shader)
    blf.size(0, 13 * scale)
    width, height = blf.dimensions(0, name)
    blf.position(0, centre.x - width / 2, centre.y - height / 2, 0)
    blf.color(0, *COLOUR)
    blf.draw(0, name)


def register():
    if not bpy.app.background:
        handles.append(bpy.types.SpaceView3D.draw_handler_add(paint, (), "WINDOW", "POST_PIXEL"))


def unregister():
    while handles:
        bpy.types.SpaceView3D.draw_handler_remove(handles.pop(), "WINDOW")
