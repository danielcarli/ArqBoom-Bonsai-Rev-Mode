# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fills the walls and columns that a floor plan cuts with dark grey. It is only painted on the screen: nothing is added to the project."""
import bpy
import gpu
import numpy as np
from gpu_extras.batch import batch_for_shader

from . import views

COLOUR = (0.22, 0.22, 0.22, 1.0)
MOST_LINES = 3000                 # a cut with more lines than this is not a wall, and would take too long
known = {}                        # {object: (what the section depends on, triangles)}
shown = {"batch": None, "key": None}
handles = []


def section(obj, height):
    """Triangles of the cut through the object, at the height.

    Meshes from IFC files often have gaps between faces that touch, so the outline is not followed: the plane is swept in
    bands, and what lies between the 1st and 2nd lines crossed, the 3rd and 4th, and so on, is inside the object.
    """
    mesh, matrix = obj.data, np.array(obj.matrix_world)
    mesh.calc_loop_triangles()
    points = np.empty(len(mesh.vertices) * 3)
    corners = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int32)
    mesh.vertices.foreach_get("co", points)
    mesh.loop_triangles.foreach_get("vertices", corners)
    points = points.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
    faces = points[corners.reshape(-1, 3)]
    above = faces[:, :, 2] >= height
    faces = faces[above.any(axis=1) & ~above.all(axis=1)]
    lines = []
    for face in faces:
        ends = []
        for p, q in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
            if (p[2] >= height) != (q[2] >= height):
                ends.append((p + (q - p) * (height - p[2]) / (q[2] - p[2]))[:2])
        lines.append(sorted(ends, key=lambda end: end[1]))
    if not lines or len(lines) > MOST_LINES:
        return []
    lines = np.array(lines)                       # [line][lower or upper end][x or y]
    levels = np.unique(lines[:, :, 1].round(5))
    triangles = []
    for low, high in zip(levels, levels[1:]):
        middle = (low + high) / 2
        crossed = lines[(lines[:, 0, 1] < middle) & (lines[:, 1, 1] > middle)]
        slope = (crossed[:, 1, 0] - crossed[:, 0, 0]) / (crossed[:, 1, 1] - crossed[:, 0, 1])
        at = lambda y: crossed[:, 0, 0] + slope * (y - crossed[:, 0, 1])
        order = np.argsort(at(middle), kind="stable")
        bottom, top = at(low)[order], at(high)[order]
        for i in range(0, len(order) - 1, 2):
            a, b, c, d = (bottom[i], low, height), (bottom[i + 1], low, height), (top[i + 1], high, height), (top[i], high, height)
            triangles += [a, b, c, a, c, d]
    return triangles


def update(window, cut_height):
    """Cut again what changed. Returns True when there is something new to paint."""
    kind, storey = views.current(window.workspace)
    tool, area = views.bonsai_tool(), views.view_area(window.screen)
    base = views.Storeys(tool).heights.get(storey) if tool and area and kind == "PLAN" else None
    if base is None:
        known.clear()
        changed, shown["batch"], shown["key"] = shown["key"] is not None, None, None
        return changed
    height, space, used = base + cut_height, area.spaces.active, set()
    for element in tool.Ifc.get().by_type("IfcWall") + tool.Ifc.get().by_type("IfcColumn"):
        obj = tool.Ifc.get_object(element)
        if obj is None or obj.type != "MESH" or not obj.data.polygons or not obj.visible_get(viewport=space):
            continue
        name, box = obj.session_uid, views.corners(obj)
        if not min(p.z for p in box) < height < max(p.z for p in box):
            continue
        used.add(name)
        key = (height, obj.data.session_uid, len(obj.data.vertices), tuple(round(v, 5) for p in box for v in p))
        if name not in known or known[name][0] != key:
            known[name] = key, section(obj, height)
    for name in known.keys() - used:
        del known[name]
    key = hash(tuple(sorted((name, k) for name, (k, _) in known.items())))
    if key == shown["key"]:
        return False
    points = [p for _, triangles in known.values() for p in triangles]
    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    shown["key"], shown["batch"] = key, batch_for_shader(shader, "TRIS", {"pos": points}) if points else None
    return True


def paint():
    context = bpy.context
    if shown["batch"] is None or not context.workspace or not context.workspace.get(views.MARK) or views.current(context.workspace)[0] != "PLAN":
        return
    if context.area != views.view_area(context.screen):
        return
    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    shader.uniform_float("color", COLOUR)
    gpu.state.depth_test_set("NONE")
    shown["batch"].draw(shader)


def register():
    if not bpy.app.background:
        handles.append(bpy.types.SpaceView3D.draw_handler_add(paint, (), "WINDOW", "POST_VIEW"))


def unregister():
    while handles:
        bpy.types.SpaceView3D.draw_handler_remove(handles.pop(), "WINDOW")
    known.clear()
    shown.update(batch=None, key=None)
