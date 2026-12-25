# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""Commands that Bonsai has no button for: array, mirror and offset copies, splitting a wall with a click, levels and grids."""
import bpy
from mathutils import Matrix, Vector

from . import views
from .commands import ArqRevOperator, PointOperator, Refusal, building_points
from .i18n import tr

MOST_COPIES = 500                 # of all the pieces together: each one takes Bonsai a moment
MOST_AXES = 26                    # one letter each
BEYOND = 1.5                      # m that a grid line goes past the last crossing


def pieces(tool, objects):
    """The objects that are elements of the project and can be copied on their own."""
    found = []
    for obj in objects:
        element = tool.Ifc.get_entity(obj)
        if element is not None and element.is_a("IfcElement") and not element.is_a("IfcFeatureElement"):
            found.append(obj)
    return found


def copy_to(tool, objects, place):
    """Copy the elements once and give each copy the matrix place(original). Doors and windows open the wall where they land."""
    from bonsai.core.geometry import edit_object_placement

    entities = [(tool.Ifc.get_entity(o), o.matrix_world.copy(), o) for o in objects]
    where = {e.id(): place(o) for e, _, o in entities}
    chosen = set(where)
    pairs, _ = tool.Geometry.duplicate_ifc_objects(objects)
    made = []
    # the hosts go first, because what is in them goes with them
    for old, new in sorted(((old, n) for old, new in pairs.items() for n in new), key=lambda p: bool(getattr(p[0], "FillsVoids", None))):
        obj = tool.Ifc.get_object(new)
        if obj is None or old.id() not in where:
            continue
        obj.matrix_world = where[old.id()]
        bpy.context.view_layer.update()
        edit_object_placement(tool.Ifc, tool.Geometry, tool.Surveyor, obj=obj)
        made.append((old, new))
        if new.is_a("IfcWall"):                   # without the holes of the doors that stay behind
            tool.Model.reload_body_representation(obj)
    for old, new in made:
        host = tool.Spatial.get_host_element(old) if getattr(old, "FillsVoids", None) else None
        if host is not None and host.id() not in chosen:
            tool.Model.mirror_parent_void_fillings_to_children(old, [new])
    return [tool.Ifc.get_object(new) for _, new in made]


class CopyOperator(ArqRevOperator):
    """Copies the selection in one undo step. The copies are elements like any other, not tied to the first one."""

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and views.bonsai_tool() is not None

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=420, title=tr(self.bl_label), confirm_text=tr("OK"))

    def field(self, name, text):
        row = self.layout.split(factor=0.5)
        row.label(text=tr(text), translate=False)
        row.prop(self, name, text="")

    def run(self):
        from bonsai.bim.ifc import IfcStore

        tool = views.bonsai_tool()
        self.active = bpy.context.active_object
        self.objects = pieces(tool, bpy.context.selected_objects)
        self.prepare(tool)
        if not self.objects:
            raise Refusal("Select an element first")
        self.made = []
        IfcStore.execute_ifc_operator(self, bpy.context)
        for obj in bpy.context.selected_objects:
            obj.select_set(False)
        for obj in self.made:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = self.made[0] if self.made else None
        return True

    def prepare(self, tool):
        """Checks that need the selection as it was."""


class ARQREV_OT_array(CopyOperator, bpy.types.Operator):
    bl_idname = "arqrev.array"
    bl_label = "Array"

    count: bpy.props.IntProperty(default=3, min=2, max=200)
    x: bpy.props.FloatProperty(subtype="DISTANCE", unit="LENGTH", default=1, precision=3)
    y: bpy.props.FloatProperty(subtype="DISTANCE", unit="LENGTH", precision=3)
    z: bpy.props.FloatProperty(subtype="DISTANCE", unit="LENGTH", precision=3)

    def draw(self, context):
        self.field("count", "Total, with the original")
        self.field("x", "To the right, between pieces")
        self.field("y", "Upwards in the plan, between pieces")
        self.field("z", "In height, between pieces")

    def prepare(self, tool):
        if Vector((self.x, self.y, self.z)).length < 0.001:
            raise Refusal("The measures must be greater than zero")
        if len(self.objects) * (self.count - 1) > MOST_COPIES:
            raise Refusal("Too many copies at once. Select fewer elements or ask for fewer copies")

    def _execute(self, context):
        tool, step = views.bonsai_tool(), Vector((self.x, self.y, self.z))
        for i in range(1, self.count):
            self.made += copy_to(tool, self.objects, lambda o, i=i: Matrix.Translation(step * i) @ o.matrix_world)


class ARQREV_OT_mirror(CopyOperator, bpy.types.Operator):
    bl_idname = "arqrev.mirror"
    bl_label = "Mirror"

    axis: bpy.props.EnumProperty(items=[
        ("LAST", "Last selected element", ""), ("VERTICAL", "Vertical line", ""), ("HORIZONTAL", "Horizontal line", "")])
    distance: bpy.props.FloatProperty(subtype="DISTANCE", unit="LENGTH", precision=3, min=0)

    def draw(self, context):
        column = self.layout.column(align=True)
        for key, text in (("LAST", "Across the last selected wall or element"), ("VERTICAL", "To the right"), ("HORIZONTAL", "Upwards in the plan")):
            column.prop_enum(self, "axis", key, text=tr(text), translate=False)
        if self.axis != "LAST":
            self.field("distance", "Distance to the mirror line")
        note = self.layout.column()
        note.active = False
        note.label(text=tr("The copy is turned, not reversed: check which side doors open to"), icon="INFO", translate=False)

    def prepare(self, tool):
        if self.axis == "LAST":
            if self.active not in self.objects or len(self.objects) < 2:
                raise Refusal("Select the elements and, last, the wall to mirror them across")
            self.objects.remove(self.active)
            size = [c[1] for c in self.active.bound_box]
            middle = Vector([sum(c[i] for c in self.active.bound_box) / 8 for i in range(3)])
            if not tool.Ifc.get_entity(self.active).is_a("IfcWall") and max(c[0] for c in self.active.bound_box) - min(c[0] for c in self.active.bound_box) < max(size) - min(size):
                normal = self.active.matrix_world.to_3x3().col[0]      # the line follows the longer side
            else:
                normal = self.active.matrix_world.to_3x3().col[1]
            self.point, self.normal = self.active.matrix_world @ middle, normal
        elif self.objects:
            points = [p for o in self.objects for p in views.corners(o)]
            i = 0 if self.axis == "VERTICAL" else 1
            self.normal = Vector([float(j == i) for j in range(3)])
            self.point = self.normal * (max(p[i] for p in points) + self.distance)
        if self.objects and Vector((self.normal.x, self.normal.y, 0)).length < 0.001:
            raise Refusal("Select the elements and, last, the wall to mirror them across")
        if len(self.objects) > MOST_COPIES:
            raise Refusal("Too many copies at once. Select fewer elements or ask for fewer copies")

    def _execute(self, context):
        self.made = copy_to(views.bonsai_tool(), self.objects, lambda o: mirrored(o, self.point, self.normal))


def mirrored(obj, point, normal):
    """Where the copy of an object goes. A true reflection would need another type for each piece, so it is turned instead:
    its centre, front and top are the ones of the reflection."""
    normal = Vector((normal.x, normal.y, 0)).normalized()
    across = Matrix.Identity(3)
    for i in range(3):
        for j in range(3):
            across[i][j] -= 2 * normal[i] * normal[j]
    centre = sum((Vector(c) for c in obj.bound_box), Vector()) / 8
    _, y, z = (across @ column for column in obj.matrix_world.to_3x3().col)
    turned = Matrix((y.cross(z), y, z)).transposed().to_4x4()
    turned.translation = point + across @ (obj.matrix_world @ centre - point) - turned.to_3x3() @ centre
    return turned


class ARQREV_OT_offset(CopyOperator, bpy.types.Operator):
    bl_idname = "arqrev.offset"
    bl_label = "Offset"

    distance: bpy.props.FloatProperty(subtype="DISTANCE", unit="LENGTH", default=1, min=0.001, precision=3)
    other_side: bpy.props.BoolProperty()

    def draw(self, context):
        self.field("distance", "Distance")
        self.layout.prop(self, "other_side", text=tr("To the other side"), translate=False)

    def prepare(self, tool):
        self.objects = [o for o in self.objects if tool.Ifc.get_entity(o).is_a("IfcWall")]
        if not self.objects:
            raise Refusal("Select a wall first")
        if len(self.objects) > MOST_COPIES:
            raise Refusal("Too many copies at once. Select fewer elements or ask for fewer copies")

    def _execute(self, context):
        step = -self.distance if self.other_side else self.distance
        self.made = copy_to(views.bonsai_tool(), self.objects,
                            lambda o: Matrix.Translation(o.matrix_world.to_3x3().col[1].normalized() * step) @ o.matrix_world)


class ARQREV_OT_split(PointOperator, bpy.types.Operator):
    bl_idname = "arqrev.split"
    bl_label = "Split Wall"

    message = "Click the selected wall where it is to be split. Esc: cancel"

    def start(self, context):
        tool = views.bonsai_tool()
        walls = [o for o in context.selected_objects if (e := tool.Ifc.get_entity(o)) and e.is_a("IfcWall")]
        if len(walls) != 1 or len(context.selected_objects) != 1:
            raise Refusal("Select one wall first")
        self.level = walls[0].matrix_world.translation.z

    def picked(self, context, point):
        ifc = views.bonsai_tool().Ifc.get()
        before = len(ifc.by_type("IfcWall"))
        context.scene.cursor.location = point
        try:
            bpy.ops.bim.split_wall("EXEC_DEFAULT", True)
        except RuntimeError as error:
            print("ArqBoom Rev Mode:", error)
        if len(ifc.by_type("IfcWall")) == before:
            self.report({"WARNING"}, tr("The wall was not split: click between its two ends"))


class ARQREV_OT_add_level(ArqRevOperator, bpy.types.Operator):
    bl_idname = "arqrev.add_level"
    bl_label = "New Level"

    name: bpy.props.StringProperty(options={"SKIP_SAVE"})
    height: bpy.props.FloatProperty(subtype="DISTANCE", unit="LENGTH", precision=3, options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and views.bonsai_tool() is not None

    def invoke(self, context, event):
        heights = sorted(views.Storeys(views.bonsai_tool()).heights.values())
        step = heights[-1] - heights[-2] if len(heights) > 1 and heights[-1] - heights[-2] > 2 else 3
        self.name, self.height = f"{tr('Level')} {len(heights) + 1}", round(heights[-1] + step, 3) if heights else 0
        return context.window_manager.invoke_props_dialog(self, title=tr("New Level"), confirm_text=tr("OK"))

    def draw(self, context):
        for name, text in (("name", "Name"), ("height", "Height")):
            row = self.layout.split(factor=0.4)
            row.label(text=tr(text), translate=False)
            row.prop(self, name, text="")
        column = self.layout.column(align=True)
        column.active = False
        column.label(text=tr("Levels of the project"), translate=False)
        storeys = views.Storeys(views.bonsai_tool())
        for key, height in reversed(storeys.heights.items()):
            row = column.split(factor=0.6)
            row.label(text=views.label(storeys.entities[key]), translate=False)
            row.label(text=bpy.utils.units.to_string("METRIC", "LENGTH", height, precision=3), translate=False)

    def run(self):
        from bonsai.bim.ifc import IfcStore

        tool = views.bonsai_tool()
        self.name = " ".join(self.name.split())[:100]
        if not self.name:
            raise Refusal("Write a name for the level")
        if any(abs(h - self.height) < 0.01 for h in views.Storeys(tool).heights.values()):
            raise Refusal("There is already a level at this height")
        self.building = next((o for b in tool.Ifc.get().by_type("IfcBuilding") if (o := tool.Ifc.get_object(b))), None)
        if self.building is None:
            raise Refusal("The project has no building to put the level in")
        IfcStore.execute_ifc_operator(self, bpy.context)
        return True

    def _execute(self, context):
        import ifcopenshell.util.unit
        from bonsai.core.aggregate import assign_object
        from bonsai.core.geometry import edit_object_placement

        tool = views.bonsai_tool()
        obj = tool.Blender.create_ifc_object(ifc_class="IfcBuildingStorey", name=self.name)
        assign_object(tool.Ifc, tool.Aggregate, tool.Collector, relating_obj=self.building, related_obj=obj)
        obj.matrix_world = Matrix.Translation((*self.building.matrix_world.translation.xy, self.height))
        context.view_layer.update()
        edit_object_placement(tool.Ifc, tool.Geometry, tool.Surveyor, obj=obj)
        scale = ifcopenshell.util.unit.calculate_unit_scale(tool.Ifc.get())
        tool.Ifc.run("attribute.edit_attributes", product=tool.Ifc.get_entity(obj), attributes={"Name": self.name, "Elevation": self.height / scale})
        tool.Spatial.import_spatial_decomposition()


class ARQREV_OT_add_grid(ArqRevOperator, bpy.types.Operator):
    bl_idname = "arqrev.add_grid"
    bl_label = "New Grid"

    numbers: bpy.props.IntProperty(default=3, min=1, max=99)
    number_step: bpy.props.FloatProperty(subtype="DISTANCE", unit="LENGTH", default=4, min=0.1, precision=3)
    letters: bpy.props.IntProperty(default=3, min=1, max=MOST_AXES)
    letter_step: bpy.props.FloatProperty(subtype="DISTANCE", unit="LENGTH", default=4, min=0.1, precision=3)

    poll = ARQREV_OT_add_level.poll

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=420, title=tr("New Grid"), confirm_text=tr("OK"))

    def draw(self, context):
        for name, text in (("numbers", "Vertical lines: 1, 2, 3"), ("number_step", "Distance between them"),
                           ("letters", "Horizontal lines: A, B, C"), ("letter_step", "Distance between them")):
            row = self.layout.split(factor=0.55)
            row.label(text=tr(text), translate=False)
            row.prop(self, name, text="")
        note = self.layout.column()
        note.active = False
        note.label(text=tr("It starts at the lower left corner of the building"), icon="INFO", translate=False)

    def run(self):
        from bonsai.bim.ifc import IfcStore

        tool = views.bonsai_tool()
        walls = [o for w in tool.Ifc.get().by_type("IfcWall") if (o := tool.Ifc.get_object(w)) and o.type == "MESH"]
        points = [p for o in walls for p in views.corners(o)] or building_points(tool)
        self.corner = Vector([min(p[i] for p in points) for i in range(2)] + [0]) if points else Vector()
        self.size = [max(p[i] for p in points) - self.corner[i] if points else 0 for i in range(2)]
        IfcStore.execute_ifc_operator(self, bpy.context)
        tool.Root.reload_grid_decorator()
        window = bpy.context.window
        kind, argument = views.current(window.workspace)
        if kind == "PLAN":                        # far enough to see the names
            views.show(window, kind, argument, bpy.context.window_manager.arqrev.cut_height)
        return True

    def _execute(self, context):
        import bonsai.core.root
        from bonsai.core.geometry import edit_object_placement

        tool = views.bonsai_tool()
        grid = bpy.data.objects.new("Grid", None)
        bonsai.core.root.assign_class(tool.Ifc, tool.Collector, tool.Root, obj=grid, ifc_class="IfcGrid", should_add_representation=False)
        if tool.Ifc.get().schema != "IFC2X3":
            edit_object_placement(tool.Ifc, tool.Geometry, tool.Surveyor, obj=grid)
        width = max(self.size[0], (self.numbers - 1) * self.number_step)      # the lines go past the building
        depth = max(self.size[1], (self.letters - 1) * self.letter_step)
        for i in range(self.letters):
            y = i * self.letter_step
            self.line(tool, grid, chr(ord("A") + i), "UAxes", (-BEYOND, y, 0), (width + BEYOND, y, 0))
        for i in range(self.numbers):
            x = i * self.number_step
            self.line(tool, grid, str(i + 1), "VAxes", (x, -BEYOND, 0), (x, depth + BEYOND, 0))

    def line(self, tool, grid, name, group, start, end):
        mesh = bpy.data.meshes.new("Grid Axis")
        mesh.from_pydata([self.corner + Vector(start), self.corner + Vector(end)], [(0, 1)], [])
        obj = bpy.data.objects.new(f"IfcGridAxis/{name}", mesh)
        axis = tool.Ifc.run("grid.create_grid_axis", axis_tag=name, uvw_axes=group, grid=tool.Ifc.get_entity(grid))
        tool.Ifc.link(axis, obj)
        tool.Model.create_axis_curve(obj, axis)
        tool.Collector.assign(obj)


CLASSES = (ARQREV_OT_array, ARQREV_OT_mirror, ARQREV_OT_offset, ARQREV_OT_split, ARQREV_OT_add_level, ARQREV_OT_add_grid)
