# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tags: texts of a drawing that show what is kept in a piece, and the marks (P1, J2) of doors and windows.

A tag is a text of Bonsai assigned to a piece, with the names of properties between braces. Bonsai shows the present values,
so a tag never gets out of date.
"""
import bpy
import gpu
from bpy_extras.view3d_utils import location_3d_to_region_2d
from gpu_extras.batch import batch_for_shader
from mathutils import Vector
from mathutils.geometry import area_tri, intersect_point_tri_2d

from . import annotate, drawings, quantities, views
from .commands import ArqRevOperator, Refusal
from .i18n import language, tr

FIRST_LETTER = {"IfcDoor": {"PT": "P", "ES": "P"}, "IfcWindow": {"PT": "J", "ES": "V"}}      # P1 and J1; D1 and W1 in English
GAP = 0.001                       # m on the paper, between a wall and the tag of its door or window
SMALL, REGULAR = 1.8, 2.5         # mm, the letters of Bonsai
LETTER, LINE = 0.76, 2.16         # width of a letter and distance between lines, in heights of a letter
PAPER = (1, 1, 1, 0.7)
TOO_MANY = 400                    # tags in one go


# ------------------------------------------------------------------ marks


def write_mark(tool, element, mark):
    import ifcopenshell.util.element as util

    name = quantities.MARKS[element.is_a()]
    kept = util.get_pset(element, name, should_inherit=False)
    pset = tool.Ifc.get().by_id(kept["id"]) if kept else tool.Ifc.run("pset.add_pset", product=element, name=name)
    if kept and len(util.get_elements_by_pset(pset)) > 1:        # other programs give one property set to several pieces
        pset = tool.Ifc.run("pset.unshare_pset", products=[element], pset=pset)[0]
    tool.Ifc.run("pset.edit_pset", pset=pset, properties={"Reference": mark})


def number_openings(tool, wanted=None):
    """Give a mark to the doors and windows without one, or only to the wanted ones: the same mark for the same type and size.
    Returns how many got one."""
    ifc, count = tool.Ifc.get(), 0
    for ifc_class in quantities.MARKS:
        missing, marks = {}, {}
        for element in ifc.by_type(ifc_class):
            mark, key = quantities.mark_of(element), quantities.alike(element)
            if mark:
                marks.setdefault(key, mark)
            elif element in wanted if wanted else quantities.size_of(element):
                missing.setdefault(key, []).append(element)
        letter = FIRST_LETTER[ifc_class].get(language(), "D" if ifc_class == "IfcDoor" else "W")
        used, last = {quantities.mark_of(e) for e in ifc.by_type(ifc_class)}, 0
        for key in sorted(missing, key=lambda k: (-k[1] * k[2], k)):
            while key not in marks:
                last += 1
                if f"{letter}{last}" not in used:
                    marks[key] = f"{letter}{last}"
            for element in missing[key]:
                write_mark(tool, element, marks[key])
                count += 1
    return count


class ARQREV_OT_number_openings(ArqRevOperator, bpy.types.Operator):
    bl_idname = "arqrev.number_openings"
    bl_label = "Number Doors and Windows"

    @classmethod
    def description(cls, context, properties):
        return tr("Give a mark to the doors and windows that have none. The ones of the same type and size get the same mark")

    def run(self):
        from bonsai.bim.ifc import IfcStore

        IfcStore.execute_ifc_operator(self, bpy.context)
        self.report({"INFO"}, tr("Doors and windows numbered: {}").format(self.count))
        return True

    def _execute(self, context):
        self.count = number_openings(views.bonsai_tool())


class ARQREV_OT_set_mark(ArqRevOperator, bpy.types.Operator):
    bl_idname = "arqrev.set_mark"
    bl_label = "Mark"

    number: bpy.props.IntProperty(options={"HIDDEN", "SKIP_SAVE"})
    mark: bpy.props.StringProperty(options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        return tr("Change the mark of all the pieces of this type and size")

    def pieces(self):
        """The door or window, and the others like it."""
        ifc = views.bonsai_tool().Ifc.get()
        element = next((e for c in quantities.MARKS for e in ifc.by_type(c) if e.id() == self.number), None)
        if element is None:
            raise Refusal("This piece is no longer in the project")
        key = quantities.alike(element), quantities.mark_of(element)
        return [e for e in ifc.by_type(element.is_a()) if (quantities.alike(e), quantities.mark_of(e)) == key]

    def invoke(self, context, event):
        try:
            pieces = self.pieces()
        except Refusal as refusal:
            self.report({"WARNING"}, tr(str(refusal)))
            return {"CANCELLED"}
        self.mark, self.count = quantities.mark_of(pieces[0]), len(pieces)
        return context.window_manager.invoke_props_dialog(self, title=tr("Mark"), confirm_text=tr("OK"))

    def draw(self, context):
        row = self.layout.row()
        row.activate_init = True
        row.prop(self, "mark", text="")
        self.layout.label(text=tr("Pieces that will change: {}").format(self.count), icon="INFO", translate=False)

    def run(self):
        from bonsai.bim.ifc import IfcStore

        self.changed = self.pieces()
        IfcStore.execute_ifc_operator(self, bpy.context)
        views.refresh_bonsai()
        return True

    def _execute(self, context):
        for element in self.changed:
            write_mark(views.bonsai_tool(), element, self.mark.strip())


# ------------------------------------------------------------------ what a tag says, and where it goes


def calculated(expression):
    return "``" + expression + "``"               # how Bonsai knows that there is something to calculate


def content(element, sizes=True):
    """The text of the tag, with the names of the properties that it shows."""
    import ifcopenshell.util.element as util

    ifc = element.file
    if element.is_a() in quantities.MARKS:
        scale = quantities.length_scale(ifc) * 100
        text = "{{" + quantities.MARKS[element.is_a()] + ".Reference}}"
        if sizes and quantities.size_of(element):
            width, height = ("round({{" + side + "}} * " + f"{scale:g}" + ", 1)" for side in ("OverallWidth", "OverallHeight"))
            text += "\n" + calculated(f'concat({width}, " x ", {height})')
        return text
    if element.is_a("IfcSpace"):
        text = "{{LongName}}" if element.LongName else "{{Name}}" if element.Name else ""
        area = room_area(element) if sizes else None
        if area:
            rounded = "round({{" + area + "}} * " + f"{quantities.area_scale(ifc):g}" + ", 0.01)"
            text += "\n" * bool(text) + calculated(f'concat({rounded if language() == "EN" else f"""number({rounded}, ",")"""}, " m²")')
        return text
    kind = util.get_type(element)
    return "{{type.Name}}" if kind and kind.Name else "{{Name}}" if element.Name else ""


def room_area(room):
    """Where the area of the room is kept, such as Qto_SpaceBaseQuantities.NetFloorArea."""
    import ifcopenshell.util.element as util

    for name, values in util.get_psets(room, qtos_only=True, should_inherit=False).items():
        for quantity in quantities.SOURCES["Area"] + ("GrossFloorArea",):
            if values.get(quantity) and util.get_pset(room, name, quantity):
                return f"{name}.{quantity}"
    return None


def floor_of(room):
    """The triangles of the floor of a room, in Blender's coordinates."""
    obj = views.bonsai_tool().Ifc.get_object(room)
    if obj is None or obj.type != "MESH" or not obj.data.polygons:
        return []
    matrix, mesh = obj.matrix_world, obj.data
    mesh.calc_loop_triangles()
    corners = [matrix @ v.co for v in mesh.vertices]
    found = []
    for triangle in mesh.loop_triangles:
        points = [corners[i] for i in triangle.vertices]
        if (points[1] - points[0]).cross(points[2] - points[0]).normalized().z < -0.9:
            found.append(points)
    return found


def inside(floor, point):
    return any(intersect_point_tri_2d(point, *triangle) for triangle in floor)


def middle_of(floor):
    """The middle of the room or, in a room in L, the middle of its largest part."""
    points = [p for triangle in floor for p in triangle]
    centre = sum((Vector([pick(p[i] for p in points) for i in range(3)]) for pick in (min, max)), Vector()) / 2
    if inside(floor, centre):
        return centre
    return sum(max(floor, key=lambda t: area_tri(*t)), Vector()) / 3


def paper_size(text, small):
    """(width, height) in mm that Bonsai gives to a text."""
    lines = text.split("\n")
    letters = SMALL if small else REGULAR
    return max(map(len, lines)) * letters * LETTER, len(lines) * letters * LINE


def spot(tool, element, scale, floors, text):
    """Where the middle of the tag of the piece goes on a plan."""
    if element.is_a("IfcSpace"):
        floor = floor_of(element)
        return middle_of(floor) if floor else None
    obj = tool.Ifc.get_object(element)
    if obj is None or obj.type != "MESH":
        return None
    low, high = (Vector([pick(c[i] for c in obj.bound_box) for i in range(3)]) for pick in (min, max))
    centre = obj.matrix_world @ ((low + high) / 2)
    if element.is_a() not in quantities.MARKS:
        return centre
    across = obj.matrix_world.to_3x3().col[1].copy()
    across.z = 0
    if across.length < 0.01:
        return centre
    across.normalize()
    width, height = (side * scale / 1000 for side in paper_size(text, True))
    way = across * (max((high.y - low.y) / 2, 0.08) + GAP * scale + abs(across.x) * width / 2 + abs(across.y) * height / 2)
    indoors = [any(inside(floor, centre + side) for floor in floors) for side in (way, -way)]
    # outside the building there is nothing for the tag to cover
    return centre - way if indoors == [True, False] else centre + way


def tagged(tool, drawing):
    """The pieces that already have a tag in this drawing."""
    texts = [e for e in tool.Drawing.get_group_elements(tool.Drawing.get_drawing_group(drawing)) if e.is_a("IfcAnnotation") and e.ObjectType == "TEXT"]
    return {product for e in texts if (product := tool.Drawing.get_assigned_product(e))}


def says(tool, element, sizes=True):
    """What is read on the tag."""
    return tool.Drawing.replace_text_literal_variables(content(element, sizes), element)


def add(tool, element, point, scale, camera, sizes=True):
    """Create the tag in the open drawing, with its middle at the point."""
    import bonsai.core.drawing as core

    text = content(element, sizes)
    if not text:
        raise Refusal("This piece has no name and no type to show")
    small = element.is_a() in quantities.MARKS    # smaller letters than the names of the rooms
    _, height = paper_size(says(tool, element, sizes), small)
    first_line = (height - (SMALL if small else REGULAR) * LINE) / 2 * scale / 1000        # Bonsai centres the first line on the point
    obj = annotate.add("TEXT", [point + camera.matrix_world.to_3x3().col[1].normalized() * first_line])
    core.edit_assigned_product(tool.Ifc, tool.Drawing, obj=obj, product=element)
    if small:
        note = tool.Ifc.get_entity(obj)
        tool.Ifc.run("pset.edit_pset", pset=tool.Ifc.run("pset.add_pset", product=note, name="EPset_Annotation"), properties={"Classes": "small"})
    literal = tool.Drawing.get_text_literal(obj)
    literal.Literal, literal.BoxAlignment = text, "center"
    return obj


class ARQREV_OT_tag(annotate.ClickOperator, bpy.types.Operator):
    bl_idname = "arqrev.tag"
    bl_label = "Tag"

    object_type = "TAG"

    def finish(self, context):
        from bonsai.bim.ifc import IfcStore

        tool, point = views.bonsai_tool(), self.points[0]
        plan = drawings.setting(tool.Drawing.get_document_props().get_active_drawing(), "TargetView") in ("PLAN_VIEW", "REFLECTED_PLAN_VIEW")
        self.element = self.clicked(tool, point, plan)
        if self.element is None:
            self.report({"WARNING"}, tr("There is no piece and no room there"))
            return self.end(context, {"CANCELLED"})
        self.point = point
        self.beside = plan and self.element.is_a() in quantities.MARKS
        try:
            IfcStore.execute_ifc_operator(self, context)
        except Refusal as refusal:
            self.report({"WARNING"}, tr(str(refusal)))
            return self.end(context, {"CANCELLED"})
        except Exception as error:                # Ctrl+Z takes back what was already written
            print("ArqBoom Rev Mode:", error)
            self.report({"WARNING"}, tr("Bonsai could not create the annotation"))
            return self.end(context, {"CANCELLED"})
        views.refresh_bonsai()
        return self.end(context, {"FINISHED"})

    def clicked(self, tool, point, plan):
        """The door or window under the mouse, or the piece, or the room when the click is on its floor."""
        pixel = self.pointer.pixel(self.mouse)
        under = [e for o in self.pointer.piece(*pixel) if (e := tool.Ifc.get_entity(o)) and e.is_a("IfcElement") and not e.is_a("IfcFeatureElement")] if pixel else []
        first = next((e for e in under if e.is_a() in quantities.MARKS), under[0] if under else None)
        if first is not None and not (plan and (first.is_a("IfcSlab") or first.is_a("IfcCovering") or first.is_a("IfcGeographicElement"))):
            return first
        return next((room for room in rooms_here(tool) if inside(floor_of(room), point)), first) if plan else first

    def _execute(self, context):
        tool = views.bonsai_tool()
        if self.element.is_a() in quantities.MARKS:
            number_openings(tool, {self.element})
        scale, place = scale_of(tool), self.point
        if self.beside:
            place = spot(tool, self.element, scale, rooms_of(tool), says(tool, self.element)) or place
        annotate.choose(add(tool, self.element, self.pointer.on_plane(place), scale, self.pointer.camera))


def scale_of(tool):
    """50 in a drawing at 1:50."""
    text = drawings.setting(tool.Drawing.get_document_props().get_active_drawing(), "HumanScale") or ""
    try:
        return float(text.split(":")[1])
    except (IndexError, ValueError):
        return 50.0


def rooms_here(tool):
    """The rooms of the floor of the open plan."""
    storey = drawings.storey_of(tool, tool.Drawing.get_document_props().get_active_drawing())
    return views.rooms_by_storey(tool).get(storey, [])


def rooms_of(tool):
    return [floor_of(room) for room in rooms_here(tool)]


class ARQREV_OT_tag_all(ArqRevOperator, bpy.types.Operator):
    bl_idname = "arqrev.tag_all"
    bl_label = "Tag All"

    rooms: bpy.props.BoolProperty(default=True)
    doors: bpy.props.BoolProperty(default=True)
    windows: bpy.props.BoolProperty(default=True)
    furniture: bpy.props.BoolProperty(default=False)
    sizes: bpy.props.BoolProperty(default=True)

    @classmethod
    def description(cls, context, properties):
        return tr("Put a tag on every room, door and window of the open plan that has none")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=420, title=tr("Tag All"), confirm_text=tr("OK"))

    def draw(self, context):
        column = self.layout.column()
        for name, text in (("rooms", "Rooms"), ("doors", "Doors"), ("windows", "Windows"), ("furniture", "Furnishings")):
            column.prop(self, name, text=tr(text), translate=False)
        self.layout.prop(self, "sizes", text=tr("With the sizes of doors and windows and the areas of rooms"), translate=False)
        self.layout.label(text=tr("The pieces that already have a tag are left alone"), icon="INFO", translate=False)

    def run(self):
        from bonsai.bim.ifc import IfcStore

        tool, space = views.bonsai_tool(), bpy.context.space_data
        self.drawing = tool.Drawing.get_document_props().get_active_drawing()
        if self.drawing is None or drawings.setting(self.drawing, "TargetView") not in ("PLAN_VIEW", "REFLECTED_PLAN_VIEW"):
            raise Refusal("Open one of your plans first")
        classes = [c for c, wanted in (("IfcDoor", self.doors), ("IfcWindow", self.windows), ("IfcFurnishingElement", self.furniture)) if wanted]
        found = rooms_here(tool) if self.rooms else []
        key, storeys = drawings.storey_of(tool, self.drawing), views.Storeys(tool)
        for ifc_class in classes:
            for element in tool.Ifc.get().by_type(ifc_class):
                if ifc_class in quantities.MARKS and quantities.size_of(element) is None:
                    continue                      # frames and hardware that came as doors from other programs
                obj = tool.Ifc.get_object(element)
                if obj and obj.visible_get(viewport=space) and storeys.of(obj) == key:
                    found.append(element)
        old = tagged(tool, self.drawing)
        self.found = [e for e in found if e not in old]
        if not self.found:
            raise Refusal("There is nothing without a tag on this plan")
        if len(self.found) > TOO_MANY:
            raise Refusal("There are too many pieces on this plan. Choose fewer categories")
        IfcStore.execute_ifc_operator(self, bpy.context)
        views.refresh_bonsai()
        without = self.sizes and any(e.is_a("IfcSpace") and not room_area(e) for e in self.found)
        self.report({"INFO"}, tr("Tags created: {}").format(self.count) + (". " + tr("Calculate the quantities to have the areas of the rooms") if without else ""))
        return True

    def _execute(self, context):
        tool = views.bonsai_tool()
        openings = {e for e in self.found if e.is_a() in quantities.MARKS}
        if openings:
            number_openings(tool, openings)
        camera = tool.Ifc.get_object(self.drawing)
        pointer = annotate.Pointer(context, camera)
        scale, floors, self.count = scale_of(tool), rooms_of(tool), 0
        for element in self.found:
            point = spot(tool, element, scale, floors, says(tool, element, self.sizes))
            if point is not None and content(element, self.sizes):
                add(tool, element, pointer.on_plane(point), scale, camera, self.sizes)
                self.count += 1
        bpy.ops.object.select_all(action="DESELECT")


# ------------------------------------------------------------------ the light background behind the tags


def paint():
    """Paper behind the words, or a tag on dark furniture cannot be read. Bonsai writes over it."""
    context = bpy.context
    if not context.workspace or not context.workspace.get(views.MARK) or views.current(context.workspace)[0] != "DRAWING":
        return
    tool = views.bonsai_tool()
    if tool is None or context.area != views.view_area(context.screen) or not context.space_data.overlay.show_overlays:
        return
    drawing = tool.Drawing.get_document_props().get_active_drawing()
    camera = tool.Ifc.get_object(drawing) if drawing else None
    if camera is None:
        return
    from bonsai.bim.module.drawing.data import DecoratorData

    painted["data"] = id(DecoratorData.data)
    letters = tool.Blender.get_addon_preferences().doc.magic_font_scale
    zoom = ((context.region_data.view_camera_zoom / 50 + 2 ** 0.5) / 2) ** 2
    # on the screen the letters of Bonsai follow the width of the window, and are not exactly to scale
    line_height = int(letters * zoom * context.region.width * scale_of(tool) / camera.data.ortho_scale) / REGULAR
    corners = []
    for name, data in DecoratorData.data.get("text", {}).items():
        obj = bpy.data.objects.get(name)
        if obj is None or not any("{{" in literal["Literal"] for literal in data["Literals"]) or not obj.visible_get(viewport=context.space_data):
            continue
        middle = location_3d_to_region_2d(context.region, context.region_data, obj.matrix_world.translation)
        if middle is None:
            continue
        lines = [line for literal in data["Literals"] for line in str(literal["CurrentValue"]).split("\n")]
        line = line_height * data["FontSize"]
        side, top = (max(map(len, lines)) * LETTER / LINE + 0.5) * line / 2, middle.y + line / 2
        bottom = top - len(lines) * line
        box = [(middle.x - side, bottom), (middle.x + side, bottom), (middle.x + side, top), (middle.x - side, top)]
        corners += [box[i] for i in (0, 1, 2, 0, 2, 3)]
    if corners:
        shader = gpu.shader.from_builtin("UNIFORM_COLOR")
        shader.uniform_float("color", PAPER)
        gpu.state.blend_set("ALPHA")
        gpu.state.depth_test_set("NONE")        # Bonsai leaves it on after drawing the cut walls
        batch_for_shader(shader, "TRIS", {"pos": corners}).draw(shader)
        gpu.state.blend_set("NONE")


handlers = []
painted = {"data": 0}             # the texts of Bonsai that the last redraw knew


def late():
    """Bonsai read the texts again after paint() ran: the window must be drawn once more."""
    if views.bonsai_tool() is None:
        return False
    from bonsai.bim.module.drawing.data import DecoratorData

    present = id(DecoratorData.data)
    changed, painted["data"] = present != painted["data"], present
    return changed


def register():
    handlers.append(bpy.types.SpaceView3D.draw_handler_add(paint, (), "WINDOW", "POST_PIXEL"))


def unregister():
    while handlers:
        bpy.types.SpaceView3D.draw_handler_remove(handlers.pop(), "WINDOW")


CLASSES = (ARQREV_OT_number_openings, ARQREV_OT_set_mark, ARQREV_OT_tag, ARQREV_OT_tag_all)
