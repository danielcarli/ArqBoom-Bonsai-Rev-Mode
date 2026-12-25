# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""What the 3D viewport of the Rev Mode tab shows: the whole project, a floor plan, a floor in 3D, a room or an elevation.

The current view is kept in the workspace, as "KIND" or "KIND:argument" (see KINDS). Nothing is written to the IFC file.
"""
from math import radians

import bpy
from mathutils import Euler, Vector

from . import isometric

MARK = "arqboom_rev_mode"         # custom property of our workspace
VIEW = "arqboom_rev_view"         # custom property of our workspace: the current view
KINDS = ("PROJECT", "PLAN", "FLOOR", "ROOM", "ISOMETRIC", "ELEVATION", "DRAWING")
MIN_STOREY_HEIGHT = 1.5           # m; closer levels (split level, slab level) are not "the storey above"
CROSSING = 0.5                    # m a piece may rise past the storey above and still be shown with its storey
CROSSING_TOP = 1.2                # m, same, when the storey above is the last one (usually the roof)
BELOW_FLOOR = 1.0                 # m shown below the level of a floor plan
ROOM_MARGIN = 0.3                 # m around a room, enough for its walls and floor
FAR = 1.0e4                       # m, a clip plane that cuts nothing
PAPER = (0.97, 0.97, 0.97)
ANGLES = {"PROJECT": (62, 0, -28), "FLOOR": (38, 0, 0), "ROOM": (32, 0, 0), "PLAN": (0, 0, 0)}
ELEVATIONS = {"NORTH": (90, 0, 180), "SOUTH": (90, 0, 0), "EAST": (90, 0, 90), "WEST": (90, 0, -90)}


def bonsai_tool():
    """Bonsai's tool module, or None when Bonsai is missing or no project is open."""
    try:
        import bonsai.tool as tool
    except ImportError:
        return None
    return tool if tool.Ifc.get() else None


def label(entity):
    """Name and long name, as in "101 Kitchen", without repeating them."""
    names = [n for n in (entity.Name, getattr(entity, "LongName", None)) if n]
    return " ".join(dict.fromkeys(names)) or "-"


def storey_above(place):
    """The storey that the place is, or is part of, or None. A wrong file may have places that are part of each other."""
    import ifcopenshell.util.element as util

    seen = set()
    while place is not None and not place.is_a("IfcBuildingStorey"):
        if place.id() in seen:
            return None
        seen.add(place.id())
        place = util.get_aggregate(place)
    return place


class Storeys:
    """Storeys of the open project, from the lowest to the highest, and which of them each object belongs to."""

    def __init__(self, tool):
        import ifcopenshell.util.unit

        self.tool = tool
        ifc = tool.Ifc.get()
        scale = ifcopenshell.util.unit.calculate_unit_scale(ifc)
        levels = []
        for storey in ifc.by_type("IfcBuildingStorey"):
            obj = tool.Ifc.get_object(storey)
            # the object already is in metres and in Blender's coordinates, even in a georeferenced project
            levels.append((obj.matrix_world.translation.z if obj else (storey.Elevation or 0) * scale, storey))
        levels.sort(key=lambda level: level[0])
        self.heights = {storey.GlobalId: z for z, storey in levels}
        self.entities = {storey.GlobalId: storey for _, storey in levels}

    def of(self, obj):
        """GlobalId of the storey whose views show the object, or None when none of them should."""
        import ifcopenshell.util.element as util

        if obj.type != "MESH":
            return None
        element = self.tool.Ifc.get_entity(obj)
        if element is None or not element.is_a("IfcElement"):
            return None
        if any(element.is_a(c) for c in ("IfcFeatureElement", "IfcRoof", "IfcGeographicElement")):
            return None
        predefined = util.get_predefined_type(element)
        if (element.is_a("IfcCovering") and predefined == "CEILING") or (element.is_a("IfcSlab") and predefined == "ROOF"):
            return None
        whole = util.get_aggregate(element)
        if whole is not None and whole.is_a("IfcRoof"):
            return None
        container = storey_above(util.get_container(element))
        if container is None or container.GlobalId not in self.heights:
            return None
        # a piece that goes on to the storey above (chimney, riser, tall column) would cover the view
        base = self.heights[container.GlobalId]
        above = [z for z in self.heights.values() if z >= base + MIN_STOREY_HEIGHT]
        if above and not element.is_a("IfcWall"):
            top = max((obj.matrix_world @ Vector(corner)).z for corner in obj.bound_box)
            if top > above[0] + (CROSSING_TOP if len(above) == 1 else CROSSING):
                return None
        return container.GlobalId


def rooms_by_storey(tool):
    """{storey GlobalId: [rooms]}, with the rooms in alphabetical order."""
    import ifcopenshell.util.element as util

    found = {}
    for space in tool.Ifc.get().by_type("IfcSpace"):
        parent = storey_above(util.get_aggregate(space) or util.get_container(space))
        if parent is not None:
            found.setdefault(parent.GlobalId, []).append(space)
    return {key: sorted(rooms, key=label) for key, rooms in found.items()}


def find(tool, guid):
    try:
        return tool.Ifc.get().by_guid(guid)
    except RuntimeError:
        return None


def rev_workspace():
    return next((w for w in bpy.data.workspaces if w.get(MARK)), None)


def view_area(screen):
    """The largest 3D viewport of the screen."""
    return max((a for a in screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height, default=None)


def view_context(window):
    """Arguments for temp_override that point operators at the 3D viewport, or None."""
    area = view_area(window.screen)
    if area is None:
        return None
    region = next(r for r in area.regions if r.type == "WINDOW")
    return {"window": window, "screen": window.screen, "area": area, "region": region, "space_data": area.spaces.active}


def current(workspace):
    kind, _, argument = (workspace.get(VIEW) or "PROJECT").partition(":")
    return kind, argument


def corners(obj):
    return [obj.matrix_world @ Vector(c) for c in obj.bound_box]


def frame(area, region, points):
    """Point the 3D viewport at the points, just far enough to fit them all."""
    space = area.spaces.active
    view = space.region_3d
    turn = view.view_rotation.to_matrix()
    low, high = (Vector([pick(p[i] for p in points) for i in range(3)]) for pick in (min, max))
    centre = (low + high) / 2
    slope = 36 / space.lens                       # Blender's viewport sensor is 72 mm wide on the longer side
    longer = max(region.width, region.height)
    limits = slope * region.width / longer, slope * region.height / longer
    local = [turn.transposed() @ (p - centre) for p in points]
    depth = 0 if view.view_perspective == "ORTHO" else 1
    view.view_location = centre
    view.view_distance = max(0.5, max(depth * p.z + abs(p[i]) / limits[i] for p in local for i in (0, 1)) * 1.1)


def set_clip(view, low, high):
    """Show only what is between the two corners. Call it inside view_context()."""
    region, place = bpy.context.region, view.view_location.copy()
    # The operator prepares the viewport and its planes are replaced below. Blender also paints the box that it clips in
    # dark grey, over the white background, so the box is made far away from the project.
    view.view_location = (FAR * 10, FAR * 10, 0)
    view.update()
    bpy.ops.view3d.clip_border(xmin=0, ymin=0, xmax=region.width, ymax=region.height)
    view.view_location = place
    view.update()
    planes = []
    for i in range(3):
        for sign, limit in ((1, low[i]), (-1, high[i])):
            plane = [0.0, 0.0, 0.0, -sign * limit]
            plane[i] = float(sign)
            planes.append(plane)
    view.clip_planes = planes
    view.use_clip_planes = True


def clip_box(tool, kind, argument, cut_height):
    """Corners of what the view shows, or None when it is not cut."""
    if kind == "PLAN":
        base = Storeys(tool).heights.get(argument)
        if base is not None:
            return (-FAR, -FAR, base - BELOW_FLOOR), (FAR, FAR, base + cut_height)
    if kind == "ROOM":
        room = find(tool, argument)
        obj = tool.Ifc.get_object(room) if room else None
        if obj is not None and obj.type == "MESH" and obj.data.vertices:
            points = corners(obj)
            low, high = ([pick(p[i] for p in points) for i in range(3)] for pick in (min, max))
            # up to the ceiling, not above it
            return [v - ROOM_MARGIN for v in low], [high[0] + ROOM_MARGIN, high[1] + ROOM_MARGIN, high[2] - 0.01]
    return None


def update_clip(window, cut_height):
    """Cut the current view again, for example after a change of the cut height."""
    tool, override = bonsai_tool(), view_context(window)
    if tool is None or override is None or not window.workspace.get(MARK) or current(window.workspace)[0] == "ISOMETRIC":
        return
    box = clip_box(tool, *current(window.workspace), cut_height)
    view = override["space_data"].region_3d
    with bpy.context.temp_override(**override):
        if box:
            set_clip(view, *box)
        elif view.use_clip_planes:
            view.use_clip_planes = False
    override["area"].tag_redraw()


def storey_of_view(tool, kind, argument):
    """GlobalId of the storey that the view belongs to, or None."""
    if kind in ("PLAN", "FLOOR"):
        return argument
    if kind in ("ROOM", "ISOMETRIC"):
        return next((key for key, rooms in rooms_by_storey(tool).items() if any(r.GlobalId == argument for r in rooms)), None)
    return None


def show(window, kind, argument, cut_height, corner=None):
    """Build a view in the window's current tab. Returns False when there is no such view, or it is not possible right now."""
    tool, override = bonsai_tool(), view_context(window)
    if tool is None or override is None or kind not in ANGLES.keys() | {"ELEVATION", "ISOMETRIC"} or (kind == "ELEVATION" and argument not in ELEVATIONS):
        return False
    area, region, space, layer = override["area"], override["region"], override["space_data"], window.view_layer
    storeys = Storeys(tool)
    storey = storey_of_view(tool, kind, argument)
    if kind in ("PLAN", "FLOOR", "ROOM", "ISOMETRIC") and storey not in storeys.heights:
        return False
    with bpy.context.temp_override(**override):
        if bpy.context.mode != "OBJECT":
            return False
        if tool.Drawing.get_document_props().active_drawing_id:
            bpy.ops.bim.activate_model()
        isometric.close(window.workspace, space)
        view = space.region_3d
        view.lock_rotation = False
        view.use_clip_planes = False
        if space.local_view:
            bpy.ops.view3d.localview(frame_selected=False)
        if kind == "ISOMETRIC":
            built = isometric.build(window, tool, argument, corner)
    if kind == "ISOMETRIC":
        if not built:                             # never leave the tab half way: show the room as usual
            show(window, "ROOM", argument, cut_height)
            return False
        open_storey(window, tool, storeys, kind, argument, storey)
        area.tag_redraw()
        return True
    with bpy.context.temp_override(**override):
        visible = [o for o in layer.objects if o.type == "MESH" and o.visible_get()]
        targets, grid = [o for o in visible if storeys.of(o) == storey] if storey else visible, []
        if storey and targets:
            grid = [o for o in visible if kind == "PLAN" and is_grid(tool, o)]
            isolate(targets + grid, layer)
        view.view_perspective = "PERSP" if kind not in ("PLAN", "ELEVATION") and bpy.context.window_manager.arqrev.perspective else "ORTHO"
        angles = ELEVATIONS[argument] if kind == "ELEVATION" else ANGLES[kind]
        view.view_rotation = Euler([radians(a) for a in angles]).to_quaternion()
        view.lock_rotation = kind == "PLAN"
        box = clip_box(tool, kind, argument, cut_height)
        if kind == "ROOM" and box:
            points = [Vector((box[i][0], box[j][1], box[k][2])) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
        else:                                     # the terrain would make the building look small
            building = [o for o in targets if (e := tool.Ifc.get_entity(o)) and e.is_a("IfcElement") and not e.is_a("IfcGeographicElement")]
            points = [p for o in (building or targets) + grid for p in corners(o)]
        if points:
            frame(area, region, points)
        if box:
            set_clip(view, *box)
    open_storey(window, tool, storeys, kind, argument, storey)
    area.tag_redraw()
    return True


def is_grid(tool, obj):
    """Grid lines show in all the plans; Bonsai draws them over the elements."""
    element = tool.Ifc.get_entity(obj)
    return element is not None and element.is_a("IfcGridAxis")


def open_storey(window, tool, storeys, kind, argument, storey):
    """Keep the name of the view, and send new elements to the floor on the screen."""
    window.workspace[VIEW] = f"{kind}:{argument}" if argument else kind
    if storey:
        tool.Spatial.set_default_container(storeys.entities[storey])
        refresh_bonsai()


def isolate(targets, layer):
    """Open Blender's local view with the objects, keeping the selection."""
    selected, active = [o for o in layer.objects if o.select_get()], layer.objects.active
    for o in selected:
        o.select_set(False)
    for o in targets:
        o.select_set(True)
    try:
        bpy.ops.view3d.localview(frame_selected=False)
    except RuntimeError as error:                 # Blender allows 16 local views at a time
        print("ArqBoom Rev Mode:", error)
    finally:
        for o in targets:
            o.select_set(False)
        for o in selected:
            o.select_set(True)
        layer.objects.active = active


def refresh_bonsai():
    """Make Bonsai's panels read the project again."""
    try:
        import bonsai.bim.handler

        bonsai.bim.handler.refresh_ui_data()
    except (ImportError, AttributeError) as error:
        print("ArqBoom Rev Mode:", error)


def restore(window):
    """Undo and redo bring back an older list of what the isolated view shows, often with all the floors: put it right."""
    tool, area = bonsai_tool(), view_area(window.screen)
    kind, argument = current(window.workspace)
    if tool is None or area is None or kind not in ("PLAN", "FLOOR", "ROOM", "ISOMETRIC"):
        return
    if kind == "ISOMETRIC" or not area.spaces.active.local_view:
        show(window, kind, argument, bpy.context.window_manager.arqrev.cut_height, window.workspace.get(isometric.TURN))
    else:
        include_new(window, window.view_layer.objects)


def include_new(window, objects):
    """Bring objects created since the last call into the isolated view of the open tab.

    Only call it for the tab on screen: Object.local_view_set crashes Blender when the viewport is not open.
    """
    tool, area = bonsai_tool(), view_area(window.screen)
    if tool is None or area is None or not area.spaces.active.local_view:
        return
    storey = storey_of_view(tool, *current(window.workspace))
    storeys = Storeys(tool)
    for obj in objects:
        key = storey if current(window.workspace)[0] == "PLAN" and is_grid(tool, obj) else storeys.of(obj)
        if key is not None and obj.name in window.view_layer.objects:
            obj.local_view_set(area.spaces.active, key == storey)
