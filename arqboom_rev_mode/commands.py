# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""The commands of the ribbon. Each one drives Bonsai's or Blender's own operators, pointed at the 3D viewport."""
from collections import namedtuple
from contextlib import contextmanager
from pathlib import Path

import bpy
from bpy_extras.view3d_utils import region_2d_to_origin_3d, region_2d_to_vector_3d
from mathutils import Matrix, Vector
from mathutils.geometry import intersect_line_plane

from . import icons, views
from .i18n import tr

# icon: "bonsai:folder/file" is a .dat icon of Bonsai and "own:name" one of icons.py; anything else is a Blender icon name.
# needs: "" nothing, "project" an open project, "selection" selected elements, "drawing" an open drawing
Command = namedtuple("Command", "label icon tip needs run", defaults=("", "project", None))
_icons = {}
DRAWING_MARGIN = 1.5              # m around the building in a new drawing


def icon_id(name):
    """Number of an icon to draw with template_icon."""
    source, _, path = name.partition(":")
    if not path:
        return icon_names()[name].value
    if name not in _icons:
        value = 0
        try:
            if source == "bonsai":
                import bonsai.bim

                folder, file = path.split("/")
                full = Path(bonsai.bim.__file__).parent / "module" / folder / f"ops.authoring.{file}.dat"
                value = bpy.app.icons.new_triangles_from_file(str(full))
            else:
                value = icons.load(path)
        except (ImportError, OSError, ValueError, RuntimeError) as error:
            print("ArqBoom Rev Mode: missing icon", name, error)
        _icons[name] = value
    return _icons[name] or icon_names()["QUESTION"].value


def icon_names():
    return bpy.types.UILayout.bl_rna.functions["prop"].parameters["icon"].enum_items


def free_icons():
    for value in _icons.values():
        if value:
            bpy.app.icons.release(value)
    _icons.clear()


class Refusal(Exception):
    """The command cannot run; the message, in English, says why."""


# Commands run inside temp_override(view_context()). They return True when they changed the project themselves,
# and None when they only started an interactive tool, which makes its own undo step.


@contextmanager
def no_previews(ifc):
    """Bonsai asks Blender for pictures of the types whenever the type changes. Blender makes them in the background and
    may crash when elements are created in the meantime, so they are put off here. The type manager still makes them."""
    from bonsai.bim.module.model.data import AuthoringData

    made = AuthoringData.type_thumbnails
    AuthoringData.type_thumbnails = {t.id(): 0 for t in ifc.by_type("IfcTypeObject")} | made
    try:
        yield
    finally:
        AuthoringData.type_thumbnails = made


# Bonsai has no way to create the first type of these in the old format
NOT_IN_IFC2X3 = {"IfcDoorStyle", "IfcWindowStyle", "IfcColumnType", "IfcBeamType", "IfcRoofType"}


def with_elevation_context(ifc):
    """Bonsai fails to make doors and windows in files without the context for their elevation, as files from other programs often are."""
    from ifcopenshell.util.representation import get_context

    model = get_context(ifc, "Model")
    if model and not get_context(ifc, "Model", "Profile", "ELEVATION_VIEW"):
        bpy.ops.bim.add_context(context_type="Model", context_identifier="Profile", target_view="ELEVATION_VIEW", parent=model.id())


def place(ifc_class, tool_name, type_id=0):
    """Start drawing elements of a type class; without a type of that class in the project, create a default one."""
    from bonsai.bim.module.model.data import AuthoringData

    tool = views.bonsai_tool()
    ifc = tool.Ifc.get()
    names = [ifc_class]
    if ifc.schema == "IFC2X3":                    # doors and windows had "styles" instead of types
        names = {"IfcDoorType": ["IfcDoorStyle"], "IfcWindowType": ["IfcWindowStyle"]}.get(ifc_class, names)
    try:
        types = ifc.by_type(names[0])
    except RuntimeError:
        raise Refusal("The format of this project does not have this kind of element") from None
    if bpy.context.mode != "OBJECT":
        raise Refusal("Finish the current edit first")
    if tool.Drawing.get_document_props().active_drawing_id:
        raise Refusal("Open a floor plan or a 3D view in the project browser first")
    if not types and ifc.schema == "IFC2X3" and names[0] in NOT_IN_IFC2X3:
        raise Refusal("Bonsai cannot create this kind of element in an IFC2X3 project. Use a project in IFC4")
    if ifc_class in ("IfcDoorType", "IfcWindowType"):
        with_elevation_context(ifc)
    if not types:
        bpy.ops.bim.add_default_type(ifc_element_type=ifc_class)
        types = ifc.by_type(names[0])
        if not types:
            raise Refusal("Bonsai could not create a type for this element")
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = None
    shown = None if tool_name == "bim.bim_tool" else ifc_class     # the tool for any class has no class of its own
    with no_previews(ifc):
        bpy.ops.wm.tool_set_by_id(name=tool_name)
        props = tool.Model.get_model_props()
        AuthoringData.load(shown)
        if props.ifc_class != names[0]:
            props.ifc_class = names[0]
            AuthoringData.load(shown)
        ids = [str(t.id()) for t in types]
        chosen = str(type_id) if str(type_id) in ids else props.relating_type_id
        if chosen not in ids:
            chosen = ids[0]
        if props.relating_type_id != chosen:
            props.relating_type_id = chosen
            AuthoringData.load(shown)
    bpy.ops.bim.hotkey("INVOKE_DEFAULT", hotkey="S_A")


# class of the types: tool of Bonsai that draws them
TOOLS = {
    "IfcWallType": "bim.wall_tool", "IfcDoorType": "bim.door_tool", "IfcDoorStyle": "bim.door_tool",
    "IfcWindowType": "bim.window_tool", "IfcWindowStyle": "bim.window_tool", "IfcSlabType": "bim.slab_tool",
    "IfcRoofType": "bim.roof_tool", "IfcColumnType": "bim.column_tool", "IfcBeamType": "bim.beam_tool",
    "IfcStairFlightType": "bim.stair_flight_tool", "IfcRailingType": "bim.railing_tool",
}


def placer(ifc_class):
    return lambda: place(ifc_class, TOOLS[ifc_class])


def from_pointer(start):
    """Bring the mouse pointer to the selection and start the interactive command there."""
    window, override = bpy.context.window, views.view_context(bpy.context.window)
    area, region = override["area"], override["region"]
    window.cursor_warp(region.x + region.width // 2, region.y + region.height // 2)

    def later():                                  # the pointer only moves after this command ends
        try:
            if views.view_area(window.screen) == area:
                with bpy.context.temp_override(**override):
                    start()
        except (RuntimeError, ReferenceError) as error:
            print("ArqBoom Rev Mode:", error)

    bpy.app.timers.register(later, first_interval=0.05)


def on_the_floor():
    """Movements stay on the horizontal plane, except in elevations."""
    kind, _ = views.current(bpy.context.workspace)
    return {} if kind in ("ELEVATION", "DRAWING") else {"constraint_axis": (True, True, False), "orient_type": "GLOBAL"}


def move():
    options = on_the_floor()
    from_pointer(lambda: bpy.ops.bim.override_move_macro("INVOKE_DEFAULT", TRANSFORM_OT_translate=options))


def copy():
    options = on_the_floor()
    from_pointer(lambda: bpy.ops.bim.override_object_duplicate_move_macro("INVOKE_DEFAULT", TRANSFORM_OT_translate=options))


def rotate():
    from_pointer(lambda: bpy.ops.transform.rotate("INVOKE_DEFAULT", orient_axis="Z", orient_type="GLOBAL", constraint_axis=(False, False, True)))


def two_walls(action):
    def run():
        tool = views.bonsai_tool()
        walls = [o for o in bpy.context.selected_objects if (e := tool.Ifc.get_entity(o)) and e.is_a("IfcWall")]
        if len(walls) != 2 or len(bpy.context.selected_objects) != 2:
            raise Refusal("Select two walls first: click one, then Shift + click the other")
        if bpy.context.active_object not in walls:
            bpy.context.view_layer.objects.active = walls[1]
        action()
        return True

    return run


def align(face):
    def run():
        if len(bpy.context.selected_objects) < 2:
            raise Refusal("Select the walls to align and, last, the wall that stays in place")
        bpy.ops.bim.align_wall(align_type=face)
        return True

    return run


def attach():
    tool = views.bonsai_tool()
    elements = [e for o in bpy.context.selected_objects if (e := tool.Ifc.get_entity(o))]
    if not any(e.is_a("IfcWall") for e in elements) or not any(e.is_a("IfcSlab") or e.is_a("IfcRoof") for e in elements):
        raise Refusal("Select the walls and the roof or slab above them")
    bpy.ops.bim.extend_walls_to_underside()
    return True


def flip():
    if bpy.context.active_object is None:
        raise Refusal("Select an element first")
    bpy.ops.bim.hotkey(hotkey="S_F")
    return True


def delete():
    bpy.ops.bim.override_object_delete("INVOKE_DEFAULT", confirm=False)
    return True


def measure():
    bpy.ops.bim.measure_tool("INVOKE_DEFAULT", measure_type="SINGLE")


def annotate(object_type):
    return lambda: bpy.ops.arqrev.annotate("INVOKE_DEFAULT", object_type=object_type)


class NewDrawingStep:
    """What changes in the project with a new drawing, as one step that Bonsai can undo."""

    bl_idname = "arqrev.new_drawing"
    transaction_key = ""

    def __init__(self, known, name):
        self.known, self.name, self.created = known, name, None

    def _execute(self, context):
        import bonsai.core.drawing as core

        tool = views.bonsai_tool()
        bpy.ops.bim.add_drawing()
        annotations = tool.Ifc.get().by_type("IfcAnnotation")
        created = self.created = next((a for a in annotations if a.id() not in self.known and a.ObjectType == "DRAWING"), None)
        if created is None:
            raise Refusal("Bonsai could not create the drawing")
        fit_drawing(tool, created)
        if self.name:
            core.update_drawing_name(tool.Ifc, tool.Drawing, drawing=created, name=self.name)
        hide_terrain(tool, created)


def new_drawing(target_view, hint=None, name=None):
    """Add a drawing to the project, and open it."""
    from bonsai.bim.ifc import IfcStore

    tool = views.bonsai_tool()
    ifc = tool.Ifc.get()
    known = {a.id() for a in ifc.by_type("IfcAnnotation")}
    props = tool.Drawing.get_document_props()
    if not props.is_editing_drawings:
        bpy.ops.bim.load_drawings()
    if target_view in ("PLAN_VIEW", "REFLECTED_PLAN_VIEW"):
        key = views.storey_of_view(tool, *views.current(bpy.context.workspace))
        storey = views.find(tool, key) if key else None
        if storey is None:
            raise Refusal("Open a floor plan in the project browser first")
        hint = str(storey.id())
    else:                                         # the camera goes to the 3D cursor
        points = building_points(tool)
        if not points:
            raise Refusal("The project has no elements yet")
        low, high = (Vector([pick(p[i] for p in points) for i in range(3)]) for pick in (min, max))
        centre = (low + high) / 2
        if target_view == "ELEVATION_VIEW":
            outside = {"NORTH": (1, high.y + 1), "SOUTH": (1, low.y - 1), "EAST": (0, high.x + 1), "WEST": (0, low.x - 1)}
            axis, value = outside[hint]
            centre[axis] = value
        bpy.context.scene.cursor.location = centre
    props.target_view = target_view
    props.location_hint = hint
    step = NewDrawingStep(known, name)
    IfcStore.execute_ifc_operator(step, bpy.context)
    open_drawing(step.created.id())
    return True


def fit_drawing(tool, drawing):
    """Make the drawing just larger than the building; Bonsai starts with 50 x 50 m."""
    camera = tool.Ifc.get_object(drawing)
    local = [camera.matrix_world.inverted() @ p for p in building_points(tool)]
    if not local:
        return
    (left, bottom), (right, top) = ([pick(p[i] for p in local) for i in (0, 1)] for pick in (min, max))
    camera.matrix_world = camera.matrix_world @ Matrix.Translation(((left + right) / 2, (bottom + top) / 2, 0))
    props = tool.Drawing.get_camera_props(camera.data)
    props.width, props.height = right - left + 2 * DRAWING_MARGIN, top - bottom + 2 * DRAWING_MARGIN
    bpy.context.view_layer.update()
    bpy.ops.bim.edit_object_placement(obj=camera.name)
    bpy.ops.bim.update_representation(obj=camera.name)


def hide_terrain(tool, drawing):
    """Seen from above, the terrain is a dark sheet behind the plan. The user can show it again in the properties."""
    import ifcopenshell.util.element as util

    pset = util.get_pset(drawing, "EPset_Drawing")
    if pset and "IfcGeographicElement" in tool.Ifc.get().types():     # IFC2X3 does not have this class
        tool.Ifc.run("pset.edit_pset", pset=tool.Ifc.get().by_id(pset["id"]), properties={"Exclude": "IfcGeographicElement"})


def building_points(tool):
    """Corners of all the elements, without the terrain."""
    return [p for o in bpy.context.view_layer.objects if o.type == "MESH" and (e := tool.Ifc.get_entity(o))
            and e.is_a("IfcElement") and not e.is_a("IfcGeographicElement") for p in views.corners(o)]


def clean_overlay(space):
    for name in ("show_floor", "show_ortho_grid", "show_axis_x", "show_axis_y", "show_axis_z", "show_cursor", "show_text",
                 "show_object_origins", "show_relationship_lines"):
        setattr(space.overlay, name, False)


def open_drawing(drawing_id):
    space = bpy.context.space_data
    space.region_3d.lock_rotation = False
    space.region_3d.use_clip_planes = False
    if space.local_view:
        bpy.ops.view3d.localview(frame_selected=False)
    bpy.ops.bim.activate_drawing(drawing=drawing_id)
    from . import annotate as annotations

    annotations.smaller_crosses(views.bonsai_tool(), views.bonsai_tool().Ifc.get().by_id(drawing_id))
    clean_overlay(space)                          # the style of the drawing turns these on again
    if space.region_3d.view_perspective == "CAMERA":
        bpy.ops.view3d.view_center_camera()
    bpy.context.workspace[views.VIEW] = f"DRAWING:{views.bonsai_tool().Ifc.get().by_id(drawing_id).GlobalId}"


COMMANDS = {
    "open": Command("Open", "FILE_FOLDER", "Open an IFC project", "", lambda: bpy.ops.bim.load_project("INVOKE_DEFAULT")),
    "save": Command("Save", "FILE_TICK", "Save the IFC project", "project", lambda: bpy.ops.bim.save_project("INVOKE_DEFAULT")),
    "undo": Command("Undo", "LOOP_BACK", "Undo the last change", "", lambda: bpy.ops.ed.undo()),
    "redo": Command("Redo", "LOOP_FORWARDS", "Redo the change that was undone", "", lambda: bpy.ops.ed.redo()),
    "wall": Command("Wall", "bonsai:model/wall", "Draw walls: click each corner and press Enter to finish", run=placer("IfcWallType")),
    "door": Command("Door", "bonsai:model/door", "Place doors: click a wall. Press Esc to finish", run=placer("IfcDoorType")),
    "window": Command("Window", "bonsai:model/window", "Place windows: click a wall. Press Esc to finish", run=placer("IfcWindowType")),
    "column": Command("Column", "bonsai:model/column", "Place columns: click each position. Press Esc to finish", run=placer("IfcColumnType")),
    "beam": Command("Beam", "bonsai:model/beam", "Draw beams: click both ends and press Enter to finish", run=placer("IfcBeamType")),
    "floor": Command("Floor", "bonsai:model/slab", "Draw a floor slab: click each corner and press Enter to finish", run=placer("IfcSlabType")),
    "roof": Command("Roof", "bonsai:model/roof", "Place a roof with the size set in its type", run=placer("IfcRoofType")),
    "stair": Command("Stair", "bonsai:model/stairflight", "Place a stair flight with the size set in its type", run=placer("IfcStairFlightType")),
    "railing": Command("Railing", "bonsai:model/railing", "Place a railing with the size set in its type", run=placer("IfcRailingType")),
    "component": Command("Component", "bonsai:model/furniture", "Choose a type of furniture, equipment or any other element to place",
                         run=lambda: bpy.ops.wm.call_menu(name="ARQREV_MT_component")),
    "room": Command("Room", "bonsai:spatial/spatial", "Create a room: click inside an area closed by walls", run=lambda: bpy.ops.arqrev.add_room("INVOKE_DEFAULT")),
    "types": Command("Edit Types", "bonsai:model/bim", "Create, edit and duplicate the types of the project", run=lambda: bpy.ops.bim.launch_type_manager("INVOKE_DEFAULT")),
    "select": Command("Select", "own:select", "Go back to selecting elements", "", lambda: bpy.ops.wm.tool_set_by_id(name="builtin.select_box")),
    "move": Command("Move", "own:move", "Move the selection: move the mouse, or type the distance, and click", "selection", move),
    "copy": Command("Copy", "own:copy", "Copy the selection: move the mouse, or type the distance, and click", "selection", copy),
    "rotate": Command("Rotate", "own:rotate", "Rotate the selection: move the mouse, or type the angle, and click", "selection", rotate),
    "trim": Command("Trim to Corner", "own:trim", "Join two selected walls at the corner", "selection",
                    two_walls(lambda: bpy.ops.bim.hotkey(hotkey="S_T"))),
    "extend": Command("Extend", "own:extend", "Extend the first selected wall to the last one", "selection", two_walls(lambda: bpy.ops.bim.extend_walls_to_wall())),
    "flip": Command("Flip", "own:flip", "Flip the sides of a wall or the opening of a door", "selection", flip),
    "align": Command("Align", "own:align", "Align the outer faces of the selected walls with the last selected wall", "selection", align("EXTERIOR")),
    "array": Command("Array", "own:array", "Copy the selection several times, at equal distances", "selection", lambda: bpy.ops.arqrev.array("INVOKE_DEFAULT")),
    "mirror": Command("Mirror", "own:mirror", "Copy the selection to the other side of a line", "selection", lambda: bpy.ops.arqrev.mirror("INVOKE_DEFAULT")),
    "offset": Command("Offset", "own:offset", "Copy the selected walls in parallel, at a distance", "selection", lambda: bpy.ops.arqrev.offset("INVOKE_DEFAULT")),
    "split": Command("Split Wall", "own:split", "Split the selected wall in two, with a click", "selection", lambda: bpy.ops.arqrev.split("INVOKE_DEFAULT")),
    "merge": Command("Merge Walls", "own:merge", "Make one wall of two selected walls in line", "selection", two_walls(lambda: bpy.ops.bim.merge_wall())),
    "attach": Command("Attach to Roof", "own:attach", "Extend the selected walls up to the selected roof or slab", "selection", attach),
    "new_level": Command("New Level", "own:new_level", "Add a floor to the project, at the height you type", run=lambda: bpy.ops.arqrev.add_level("INVOKE_DEFAULT")),
    "new_grid": Command("New Grid", "own:new_grid", "Add grid lines, with letters and numbers", run=lambda: bpy.ops.arqrev.add_grid("INVOKE_DEFAULT")),
    "delete": Command("Delete", "own:delete", "Delete the selection from the project", "selection", delete),
    "measure": Command("Measure", "own:measure", "Measure a distance: click two points. Nothing is added to the project", run=measure),
    "dimension": Command("Dimension", "own:dimension", "Add a dimension to the open drawing", "drawing", annotate("DIMENSION")),
    "text": Command("Text", "own:text", "Add a text to the open drawing", "drawing", annotate("TEXT")),
    "leader": Command("Leader", "own:leader", "Add a text with a leader to the open drawing", "drawing", annotate("TEXT_LEADER")),
    "tag": Command("Tag", "own:tag", "Tag a piece or a room of the open drawing: click it", "drawing", lambda: bpy.ops.arqrev.tag("INVOKE_DEFAULT")),
    "tag_all": Command("Tag All", "own:tag_all", "Put a tag on every room, door and window of the open plan that has none", "drawing",
                       lambda: bpy.ops.arqrev.tag_all("INVOKE_DEFAULT")),
    "level": Command("Level", "own:level", "Add a level mark to the open section or elevation", "drawing", annotate("SECTION_LEVEL")),
    "line": Command("Line", "own:line", "Add a line to the open drawing", "drawing", annotate("LINEWORK")),
    "plan_drawing": Command("Plan Drawing", "own:plan_drawing", "Create a printable drawing of the open floor plan", run=lambda: new_drawing("PLAN_VIEW")),
    "section_drawing": Command("Section", "own:section_drawing", "Create a printable section through the middle of the building", run=lambda: bpy.ops.wm.call_menu(name="ARQREV_MT_section")),
    "elevation_drawing": Command("Elevation", "own:elevation_drawing", "Create a printable elevation", run=lambda: bpy.ops.wm.call_menu(name="ARQREV_MT_elevation")),
    "quantities": Command("Recalculate Quantities", "own:quantities", "Calculate the areas, volumes and measures of the whole project again and keep them in the IFC file",
                          run=lambda: bpy.ops.arqrev.quantities("INVOKE_DEFAULT") == {"FINISHED"}),
    "openings_schedule": Command("Doors and Windows", "own:schedule", "List the doors and windows, with sizes and areas", run=lambda: bpy.ops.arqrev.schedule("INVOKE_DEFAULT", kind="OPENINGS")),
    "rooms_schedule": Command("Rooms", "own:schedule", "List the rooms, with their areas", run=lambda: bpy.ops.arqrev.schedule("INVOKE_DEFAULT", kind="ROOMS")),
    "pieces_schedule": Command("All Pieces", "own:schedule", "List all the pieces of the project, by category and type", run=lambda: bpy.ops.arqrev.schedule("INVOKE_DEFAULT", kind="PIECES")),
    "spreadsheet": Command("Save Spreadsheet", "own:spreadsheet", "Save the quantities as a spreadsheet, to open in Excel", run=lambda: bpy.ops.arqrev.spreadsheet("INVOKE_DEFAULT")),
}


def allowed(command, context):
    needs = COMMANDS[command].needs
    if not needs:
        return True
    tool = views.bonsai_tool()
    if tool is None:
        return False
    if needs == "selection":
        return bool(context.selected_objects) and context.mode == "OBJECT"
    if needs == "drawing":
        return bool(tool.Drawing.get_document_props().active_drawing_id) and context.mode == "OBJECT"
    return True


class ArqRevOperator:
    """Runs run() with the 3D viewport as context and shows a Refusal as a message."""

    bl_options = {"REGISTER", "UNDO", "INTERNAL"}

    def invoke(self, context, event):
        return self.execute(context)

    def execute(self, context):
        override = views.view_context(context.window)
        if override is None:
            self.report({"ERROR"}, tr("This tab has no 3D viewport"))
            return {"CANCELLED"}
        try:
            with context.temp_override(**override):
                changed = self.run()
        except Refusal as refusal:
            self.report({"WARNING"}, tr(str(refusal)))
            return {"CANCELLED"}
        except RuntimeError as error:             # an operator of Bonsai or Blender that refused to run
            message = str(error).strip().removeprefix("Error: ")
            if "Traceback" in message:            # not a message for the user, but an error in Bonsai
                print("ArqBoom Rev Mode:", message)
                message = tr("Bonsai could not do this in this project. Press Ctrl+Z before going on")
            self.report({"WARNING"}, message)
            return {"CANCELLED"}
        return {"FINISHED"} if changed is True else {"CANCELLED"}


class ARQREV_OT_command(ArqRevOperator, bpy.types.Operator):
    bl_idname = "arqrev.command"
    bl_label = "Rev Mode Command"

    command: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        command = COMMANDS.get(properties.command)
        from .shortcuts import of

        keys = of(properties.command)
        return "" if command is None else f"{tr(command.tip)} ({keys})" if keys else tr(command.tip)

    def run(self):
        return COMMANDS[self.command].run()


class ARQREV_OT_place_type(ArqRevOperator, bpy.types.Operator):
    bl_idname = "arqrev.place_type"
    bl_label = "Place Type"

    type_id: bpy.props.IntProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        return tr("Place elements of this type in the project")

    def run(self):
        ifc_class = views.bonsai_tool().Ifc.get().by_id(self.type_id).is_a()
        place(ifc_class, TOOLS.get(ifc_class, "bim.bim_tool"), self.type_id)


class ARQREV_OT_new_drawing(ArqRevOperator, bpy.types.Operator):
    bl_idname = "arqrev.new_drawing"
    bl_label = "New Drawing"

    target_view: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    side: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        return tr("Create the drawing and open it")

    def run(self):
        return new_drawing(self.target_view, self.side)


class PointOperator:
    """Waits for a click on the plane at the height self.level, and gives the point to picked()."""

    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        try:
            self.start(context)
        except Refusal as refusal:
            self.report({"WARNING"}, tr(str(refusal)))
            return {"CANCELLED"}
        context.workspace.status_text_set(tr(self.message))
        context.window.cursor_modal_set("CROSSHAIR")
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type in {"MIDDLEMOUSE", "WHEELUPMOUSE", "WHEELDOWNMOUSE", "MOUSEMOVE"}:
            return {"PASS_THROUGH"}
        if event.type in {"ESC", "RIGHTMOUSE"}:
            return self.end(context, {"CANCELLED"})
        if event.type != "LEFTMOUSE" or event.value != "PRESS":
            return {"RUNNING_MODAL"}
        region, view = context.region, context.region_data
        pointer = event.mouse_region_x, event.mouse_region_y
        if not (0 <= pointer[0] < region.width and 0 <= pointer[1] < region.height):
            return self.end(context, {"CANCELLED"})
        origin, direction = region_2d_to_origin_3d(region, view, pointer), region_2d_to_vector_3d(region, view, pointer)
        point = intersect_line_plane(origin, origin + direction, Vector((0, 0, self.level)), Vector((0, 0, 1)))
        if point is None:
            return {"RUNNING_MODAL"}
        self.picked(context, point)
        return self.end(context, {"FINISHED"})

    def end(self, context, result):
        context.workspace.status_text_set(None)
        context.window.cursor_modal_restore()
        return result


class ARQREV_OT_add_room(PointOperator, bpy.types.Operator):
    bl_idname = "arqrev.add_room"
    bl_label = "Room"

    message = "Click inside an area closed by walls. Esc: cancel"

    def start(self, context):
        tool = views.bonsai_tool()
        storey = views.storey_of_view(tool, *views.current(context.workspace))
        if storey is None:
            raise Refusal("Open a floor plan in the project browser first")
        self.level = views.Storeys(tool).heights[storey]

    def picked(self, context, point):
        ifc = views.bonsai_tool().Ifc.get()
        before = len(ifc.by_type("IfcSpace"))
        bpy.ops.object.select_all(action="DESELECT")
        context.view_layer.objects.active = None
        context.scene.cursor.location = point
        try:
            bpy.ops.bim.generate_space("EXEC_DEFAULT", True)
        except RuntimeError as error:
            print("ArqBoom Rev Mode:", error)
        if len(ifc.by_type("IfcSpace")) == before:
            self.report({"WARNING"}, tr("No closed area was found there"))
        else:
            self.report({"INFO"}, tr("Room created"))


class ARQREV_MT_component(bpy.types.Menu):
    bl_label = "Component"

    def draw(self, context):
        import ifcopenshell.util.element as util

        layout, shown = self.layout, 0
        groups = {}
        for t in views.bonsai_tool().Ifc.get().by_type("IfcElementType"):
            if t.is_a() not in TOOLS:
                groups.setdefault(t.is_a(), []).append(t)
        for ifc_class, types in sorted(groups.items()):
            layout.label(text=tr(class_name(ifc_class)), translate=False)
            for t in sorted(types, key=lambda t: t.Name or "")[: 40 - shown]:
                layout.operator("arqrev.place_type", text=t.Name or "-", translate=False).type_id = t.id()
                shown += 1
            if shown >= 40:
                break
        if not groups:
            layout.label(text=tr("The project has no types of furniture or equipment yet"), icon="INFO", translate=False)
            layout.label(text=tr("Create them with Edit Types, in the ribbon"), translate=False)


SIDES = (("NORTH", "North"), ("SOUTH", "South"), ("EAST", "East"), ("WEST", "West"))


def draw_sides(layout, target_view):
    layout.operator_context = "INVOKE_DEFAULT"
    for side, name in SIDES:
        operator = layout.operator("arqrev.new_drawing", text=tr(name), translate=False)
        operator.target_view, operator.side = target_view, side


class ARQREV_MT_section(bpy.types.Menu):
    bl_label = "Section"

    def draw(self, context):
        self.layout.label(text=tr("Section looking to the"), translate=False)
        draw_sides(self.layout, "SECTION_VIEW")


class ARQREV_MT_elevation(bpy.types.Menu):
    bl_label = "Elevation"

    def draw(self, context):
        self.layout.label(text=tr("Elevation of the side"), translate=False)
        draw_sides(self.layout, "ELEVATION_VIEW")


def class_name(ifc_class):
    """"Flow Terminal" from "IfcFlowTerminalType"."""
    name = ifc_class.removeprefix("Ifc").removesuffix("Type").removesuffix("Style")
    return "".join(f" {c}" if c.isupper() and i else c for i, c in enumerate(name))


CLASSES = (
    ARQREV_OT_command,
    ARQREV_OT_place_type,
    ARQREV_OT_new_drawing,
    ARQREV_OT_add_room,
    ARQREV_MT_component,
    ARQREV_MT_section,
    ARQREV_MT_elevation,
)
