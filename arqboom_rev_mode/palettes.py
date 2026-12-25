# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""The two palettes at the left: Properties, above, and Project Browser, below."""
import bpy

from . import drawings, families, isometric, quantities, views
from .commands import ArqRevOperator, Refusal, class_name
from .i18n import tr

TOLERANCE = 0.0005                # m; smaller changes in a field are not changes
FIELDS = {"length": "Length", "width": "Width", "height": "Height", "offset": "Base Offset"}


def role(context):
    """RIBBON, PROPERTIES or BROWSER for the areas of our tab, None anywhere else."""
    if not context.workspace.get(views.MARK) or context.area is None or context.area.type != "PROPERTIES":
        return None
    areas = [a for a in context.screen.areas if a.type == "PROPERTIES"]
    ribbon = max(areas, key=lambda a: a.width)
    if context.area == ribbon:
        return "RIBBON"
    left = sorted((a for a in areas if a != ribbon), key=lambda a: -a.y)
    return "PROPERTIES" if context.area == left[0] else "BROWSER"


def active_element(context):
    """(object, element) of the active selected element, or (None, None)."""
    tool, obj = views.bonsai_tool(), context.active_object
    if tool is None or obj is None or not obj.select_get():
        return None, None
    element = tool.Ifc.get_entity(obj)
    return (obj, element) if element else (None, None)


def measures(tool, obj, element):
    """{field: metres} of what can be edited, by the way Bonsai models the element."""
    import ifcopenshell.util.element as util
    import ifcopenshell.util.representation
    import ifcopenshell.util.unit

    if not element.is_a("IfcElement"):
        return {}
    values, scale = {}, ifcopenshell.util.unit.calculate_unit_scale(tool.Ifc.get())
    usage = tool.Model.get_usage_type(element)
    if usage in ("LAYER2", "PROFILE"):
        body = ifcopenshell.util.representation.get_representation(element, "Model", "Body", "MODEL_VIEW")
        extrusion = tool.Model.get_extrusion(body) if body else None
        if extrusion:
            depth = extrusion.Depth * scale
            if usage == "LAYER2":
                axis = tool.Model.get_wall_axis(obj)["reference"]
                x, y, z = extrusion.ExtrudedDirection.DirectionRatios
                values = {"length": (axis[1] - axis[0]).length, "height": depth * abs(z)}
            else:
                values = {"height" if element.is_a("IfcColumn") else "length": depth}
    elif parametric(element):
        values = {"width": (element.OverallWidth or 0) * scale, "height": (element.OverallHeight or 0) * scale}
    container = util.get_container(element)
    storey = tool.Ifc.get_object(container) if container else None
    if storey and not util.get_aggregate(element):
        values["offset"] = obj.matrix_world.translation.z - storey.matrix_world.translation.z
    return values


def parametric(element):
    """The door or window can be resized by Bonsai."""
    import ifcopenshell.util.element as util

    pset = {"IfcDoor": "BBIM_Door", "IfcWindow": "BBIM_Window"}.get(element.is_a())
    return bool(pset and util.get_pset(element, pset))


def signature(obj, element):
    """Changes whenever the fields must be read from the project again."""
    return repr((obj.session_uid, element.id(), element.Name, tuple(obj.dimensions), tuple(obj.matrix_world.translation)))


def read_fields(context, force=False):
    """Copy the measures of the active element to the fields. What the user is typing is kept until the element changes."""
    state = context.window_manager.arqrev
    obj, element = active_element(context)
    current = signature(obj, element) if element else ""
    if current == state.signature and not force:
        return False
    state.signature = current
    values = measures(views.bonsai_tool(), obj, element) if element else {}
    state.editable = ",".join(values)
    for name, value in values.items():
        state[name] = state["read_" + name] = value
    state.name = (element.Name or "") if element else ""
    return True


def changed_fields(state):
    return [n for n in state.editable.split(",") if n and abs(getattr(state, n) - getattr(state, "read_" + n)) > TOLERANCE]


class ARQREV_OT_apply(ArqRevOperator, bpy.types.Operator):
    bl_idname = "arqrev.apply"
    bl_label = "Apply"

    @classmethod
    def description(cls, context, properties):
        return tr("Write the new values to the selected element")

    def run(self):
        from bonsai.bim.ifc import IfcStore

        context = bpy.context
        obj, element = active_element(context)
        if element is None or context.mode != "OBJECT":
            raise Refusal("Select an element first")
        IfcStore.execute_ifc_operator(self, context)   # one undo step for everything below
        read_fields(context, force=True)
        return True

    def _execute(self, context):
        tool, state = views.bonsai_tool(), context.window_manager.arqrev
        obj, element = active_element(context)
        changed = changed_fields(state)
        new = {name: getattr(state, name) for name in changed}
        if any(new.get(name, 1) < 0.01 for name in ("length", "width", "height")):
            raise Refusal("The measures must be greater than zero")
        others = [o for o in context.selected_objects if o != obj]
        for o in others:                          # only the element shown in the palette changes
            o.select_set(False)
        try:
            if state.name != (element.Name or ""):
                tool.Ifc.run("attribute.edit_attributes", product=element, attributes={"Name": state.name or None})
                tool.Root.set_object_name(obj, element)
            usage = tool.Model.get_usage_type(element)
            if usage == "LAYER2":
                if "height" in new:
                    bpy.ops.bim.change_extrusion_depth(depth=new["height"])
                if "length" in new:
                    bpy.ops.bim.change_layer_length(length=new["length"])
            elif usage == "PROFILE" and new.keys() & {"height", "length"}:
                bpy.ops.bim.change_profile_depth(depth=new.get("height", new.get("length")))
            elif parametric(element) and new.keys() & {"width", "height"}:
                kind = "door" if element.is_a("IfcDoor") else "window"
                getattr(bpy.ops.bim, f"enable_editing_{kind}")()
                props = getattr(tool.Model, f"get_{kind}_props")(obj)
                for name, attribute in (("width", "overall_width"), ("height", "overall_height")):
                    if name in new:
                        setattr(props, attribute, new[name])
                getattr(bpy.ops.bim, f"finish_editing_{kind}")()
            if "offset" in new:
                obj.location.z += new["offset"] - state.read_offset
                context.view_layer.update()
                bpy.ops.bim.edit_object_placement(obj=obj.name)
                if element.is_a("IfcWall"):
                    bpy.ops.bim.recalculate_wall()
                elif getattr(element, "FillsVoids", None):
                    bpy.ops.bim.recalculate_fill()
        finally:
            for o in others:
                o.select_set(True)


class ARQREV_OT_change_type(ArqRevOperator, bpy.types.Operator):
    bl_idname = "arqrev.change_type"
    bl_label = "Change Type"

    type_id: bpy.props.IntProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        return tr("Change the selected elements of the same kind to this type")

    def run(self):
        bpy.ops.bim.assign_type(relating_type=self.type_id)
        read_fields(bpy.context, force=True)
        return True


class ARQREV_MT_types(bpy.types.Menu):
    bl_label = "Type"

    def draw(self, context):
        import ifcopenshell.util.element as util

        obj, element = active_element(context)
        if element is None:
            return
        present = util.get_type(element)
        ifc = views.bonsai_tool().Ifc.get()
        types = ifc.by_type(present.is_a()) if present else []
        for t in sorted(types, key=lambda t: t.Name or ""):
            icon = "CHECKMARK" if t == present else "BLANK1"
            self.layout.operator("arqrev.change_type", text=t.Name or "-", icon=icon, translate=False).type_id = t.id()


class ARQREV_OT_show_view(bpy.types.Operator):
    bl_idname = "arqrev.show_view"
    bl_label = "Show View"
    bl_options = {"INTERNAL"}

    view: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    turn: bpy.props.BoolProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        if properties.turn:
            return tr("See the room from the next corner")
        if properties.view.startswith("ISOMETRIC"):
            return tr("Isometric view of this room, without the ceiling and the two walls in front")
        return tr("Open this view")

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and views.bonsai_tool() is not None

    def execute(self, context):
        kind, _, argument = self.view.partition(":")
        corner = context.workspace.get(isometric.TURN) if self.turn else None
        corner = None if corner is None else (corner + 1) % 4
        if not views.show(context.window, kind, argument, context.window_manager.arqrev.cut_height, corner):
            self.report({"WARNING"}, tr("This room has no isometric view: check its volume in the project" if kind == "ISOMETRIC" else "This view cannot be opened"))
            return {"CANCELLED"}
        return {"FINISHED"}


class ARQREV_OT_open_drawing(ArqRevOperator, bpy.types.Operator):
    bl_idname = "arqrev.open_drawing"
    bl_label = "Open Drawing"

    drawing_id: bpy.props.IntProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        return tr("Open this drawing, to add dimensions and texts")

    def run(self):
        from .commands import open_drawing

        open_drawing(self.drawing_id)
        return True


def heading(layout, text, icon):
    row = layout.row()
    row.label(text=tr(text), icon=icon, translate=False)
    return row


class Palette:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Tool"
    bl_options = {"HIDE_HEADER"}
    bl_order = 0

    @classmethod
    def poll(cls, context):
        return role(context) == cls.role


class ARQREV_PT_properties(Palette, bpy.types.Panel):
    bl_label = "Properties"
    role = "PROPERTIES"

    def draw(self, context):
        layout = self.layout
        heading(layout, "Properties", "PROPERTIES")
        if views.bonsai_tool() is None:
            layout.label(text=tr("Open a project first"), icon="INFO", translate=False)
            return
        obj, element = active_element(context)
        if element is None:
            self.draw_view(context)
        else:
            self.draw_element(context, obj, element)

    def section(self, text):
        box = self.layout.box()
        row = box.row()
        row.active = False
        row.label(text=tr(text), translate=False)
        return box.column(align=True)

    def line(self, column, text, value):
        row = column.split(factor=0.42)
        row.label(text=tr(text), translate=False)
        row.label(text=value, translate=False)

    def field(self, column, state, name, text):
        row = column.split(factor=0.42)
        row.label(text=tr(text), translate=False)
        row.prop(state, name, text="")

    def draw_view(self, context):
        tool, state = views.bonsai_tool(), context.window_manager.arqrev
        kind, argument = views.current(context.workspace)
        column = self.section("Open View")
        name = views.find(tool, argument) if argument and kind != "ELEVATION" else None
        drawing = drawings.open_one(context)
        target = drawings.setting(drawing, "TargetView") if drawing else None
        self.line(column, "View", tr(TARGET_NAMES.get(target, KIND_NAMES[kind])))
        if name is not None:
            self.line(column, "Name", views.label(name))
        elif kind == "ELEVATION":
            self.line(column, "Name", tr(argument.capitalize()))
        storey = views.storey_of_view(tool, kind, argument)
        if storey:
            heights = views.Storeys(tool).heights
            if storey in heights:
                self.line(column, "Level", length_text(context, heights[storey]))
        if kind == "PLAN":
            self.field(column, state, "cut_height", "Cut Height")
            drawings.draw_plan_actions(self.layout.column(align=True), argument)
        elif kind in ("PROJECT", "FLOOR", "ROOM"):
            self.field(column, state, "perspective", "Perspective")
        if drawing is not None:
            self.draw_drawing(context, column, drawing)
        if kind in ("ROOM", "ISOMETRIC") and isometric.viewer():
            row = self.layout.row(align=True)
            row.scale_y = 1.2
            if kind == "ROOM":
                row.operator("arqrev.show_view", text=tr("Isometric View"), icon="CUBE", translate=False).view = f"ISOMETRIC:{argument}"
            else:
                button = row.operator("arqrev.show_view", text=tr("Turn"), icon="FILE_REFRESH", translate=False)
                button.view, button.turn = f"ISOMETRIC:{argument}", True
                row.operator("arqrev.show_view", text=tr("Back to Room"), icon="LOOP_BACK", translate=False).view = f"ROOM:{argument}"
        self.layout.label(text=tr("Click an element to see its properties"), icon="INFO", translate=False)

    def draw_drawing(self, context, column, drawing):
        """Scale, commands and categories of the open drawing."""
        row = column.split(factor=0.42)
        row.label(text=tr("Scale"), translate=False)
        row.menu("ARQREV_MT_drawing_scale", text=drawings.setting(drawing, "HumanScale") or "-", translate=False)
        drawings.draw_actions(self.layout.column(align=True), drawing.id())
        box, state = self.layout.box(), context.window_manager.arqrev
        row = box.row()
        row.alignment = "LEFT"
        opened = state.show_categories
        row.prop(state, "show_categories", text=tr("Visible Categories"), icon="DOWNARROW_HLT" if opened else "RIGHTARROW", emboss=False, translate=False)
        if not opened:
            return
        column, hidden = box.column(align=True), drawings.hidden_categories(drawing)
        if hidden is None:
            column.label(text=tr("This drawing has a filter made in Bonsai. Change it there"), icon="INFO", translate=False)
            return
        for category, name in drawings.categories(views.bonsai_tool().Ifc.get()):
            row = column.row(align=True)
            row.alignment = "LEFT"
            shown = "CHECKBOX_DEHLT" if category in hidden else "CHECKBOX_HLT"
            button = row.operator("arqrev.drawing_category", text=name, icon=shown, emboss=False, translate=False)
            button.drawing_id, button.category = drawing.id(), category

    def draw_element(self, context, obj, element):
        import ifcopenshell.util.element as util

        tool, state, layout = views.bonsai_tool(), context.window_manager.arqrev, self.layout
        row = layout.row()
        row.label(text=tr(class_name(element.is_a())), icon="OBJECT_DATA", translate=False)
        count = len(context.selected_objects)
        if count > 1:
            row.label(text=tr("Selected: {}").format(count), translate=False)
        present = util.get_type(element)
        if present:
            layout.menu("ARQREV_MT_types", text=present.Name or "-", translate=False)
            row = layout.row()
            row.scale_y = 1.1
            row.operator("arqrev.edit_type", text=families.with_count("Edit Type", len(util.get_types(present))), icon="GREASEPENCIL",
                         translate=False).type_id = present.id()
            note = layout.row()
            note.active = False
            note.label(text=tr("Below: only this piece"), translate=False)
        else:
            note = layout.row()
            note.active = False
            note.label(text=tr("Without a type: it stands alone"), icon="INFO", translate=False)
        editable = [n for n in state.editable.split(",") if n]

        column = self.section("Constraints")
        container = util.get_container(element)
        self.line(column, "Level", views.label(container) if container else "-")
        if "offset" in editable:
            self.field(column, state, "offset", "Sill Height" if element.is_a("IfcWindow") else FIELDS["offset"])

        column = self.section("Dimensions")
        for name in ("length", "width", "height"):
            if name in editable:
                self.field(column, state, name, FIELDS[name])
        if not {"length", "width", "height"} & set(editable):
            for name, value in zip(("Width", "Depth", "Height"), obj.dimensions):
                self.line(column, name, length_text(context, value))
        elif tool.Model.get_usage_type(element) == "LAYER2":
            self.line(column, "Thickness", length_text(context, thickness(tool, element)))

        column = self.section("Identity Data")
        self.field(column, state, "name", "Name")
        if element.is_a() in quantities.MARKS:
            row = column.split(factor=0.42)
            row.label(text=tr("Mark"), translate=False)
            row.operator("arqrev.set_mark", text=quantities.mark_of(element) or "...", translate=False).number = element.id()
        row = layout.row()
        row.enabled = bool(changed_fields(state)) or state.name != (element.Name or "")
        row.scale_y = 1.2
        row.operator("arqrev.apply", text=tr("Apply"), icon="CHECKMARK", translate=False)

        values = quantities.quantities_of(element)
        if values:
            column = self.section("Quantities")
            column.active = state.quantities != "STALE"
            for name, value in values.items():
                self.line(column, name, quantities.in_words(name, value))
            if state.quantities == "STALE":
                column.label(text=tr("Out of date"), icon="ERROR", translate=False)

        materials = [m.Name for m in util.get_materials(element) if m.is_a("IfcMaterial") and m.Name]
        if materials:
            column = self.section("Materials")
            for name in list(dict.fromkeys(materials))[:6]:
                column.label(text=name, icon="MATERIAL", translate=False)


KIND_NAMES = {"PROJECT": "Whole Project", "PLAN": "Floor Plan", "FLOOR": "3D View", "ROOM": "Room", "ISOMETRIC": "Isometric View", "ELEVATION": "Elevation", "DRAWING": "Drawing"}
TARGET_NAMES = {"PLAN_VIEW": "Floor Plan", "REFLECTED_PLAN_VIEW": "Ceiling Plan", "SECTION_VIEW": "Section", "ELEVATION_VIEW": "Elevation"}


def length_text(context, value):
    units = context.scene.unit_settings
    return bpy.utils.units.to_string(units.system if units.system != "NONE" else "METRIC", "LENGTH", value, precision=3)


def thickness(tool, element):
    import ifcopenshell.util.element as util
    import ifcopenshell.util.unit

    layers = util.get_material(element, should_skip_usage=True)
    scale = ifcopenshell.util.unit.calculate_unit_scale(tool.Ifc.get())
    return sum(layer.LayerThickness for layer in getattr(layers, "MaterialLayers", None) or ()) * scale


class ARQREV_PT_browser(Palette, bpy.types.Panel):
    bl_label = "Project Browser"
    role = "BROWSER"

    def draw(self, context):
        layout, tool = self.layout, views.bonsai_tool()
        heading(layout, "Project Browser", "OUTLINER")
        if tool is None:
            layout.label(text=tr("Open a project first"), icon="INFO", translate=False)
            row = layout.row()
            row.scale_y = 1.4
            row.operator("arqrev.command", text=tr("Open Project"), icon="FILE_FOLDER", translate=False).command = "open"
            return
        self.present = context.workspace.get(views.VIEW) or "PROJECT"
        self.rooms = None                         # read once for both lists of rooms, and only if one of them is open
        self.state = context.window_manager.arqrev
        tabs = layout.row(align=True)
        tabs.scale_y = 1.1
        for name, text in (("VIEWS", "Views"), ("FAMILIES", "Families")):
            tabs.prop_enum(self.state, "browser", name, text=tr(text), translate=False)
        if self.state.browser == "FAMILIES":
            families.draw_browser(self, layout.column(align=True), tool)
            return
        ifc = tool.Ifc.get()
        storeys = views.Storeys(tool)
        tree = layout.column(align=True)
        levels = [(key, views.label(storey)) for key, storey in reversed(storeys.entities.items())]

        plans, others = drawings.by_storey(ifc, storeys)
        if self.branch(tree, "show_plans", "Floor Plans"):
            for key, name in levels:
                self.leaf(tree, name, f"PLAN:{key}", "MESH_GRID")
                for drawing in plans.get(key, ()):
                    self.drawing_leaf(tree, drawing, drawings.PLANS[drawings.setting(drawing, "TargetView")], 4)
        if self.branch(tree, "show_3d", "3D Views"):
            self.leaf(tree, tr("Whole Project"), "PROJECT", "HOME")
            for key, name in levels:
                self.leaf(tree, name, f"FLOOR:{key}", "VIEW3D")
            if self.branch(tree, "show_isometrics", "Room Isometrics", 1):
                if isometric.viewer():
                    self.room_leaves(tree, tool, levels, "ISOMETRIC", "CUBE", 3)
                else:
                    self.note(tree, "Install the ArqBoom 3D Floor Viewer to see them")
        if self.branch(tree, "show_elevations", "Elevations"):
            for side, name in (("NORTH", "North"), ("SOUTH", "South"), ("EAST", "East"), ("WEST", "West")):
                self.leaf(tree, tr(name), f"ELEVATION:{side}", "TRIA_UP")
        if self.branch(tree, "show_rooms", "Rooms"):
            self.room_leaves(tree, tool, levels, "ROOM", "MOD_WIREFRAME")
        if self.branch(tree, "show_drawings", "Drawings"):
            for drawing in others:
                self.drawing_leaf(tree, drawing, "GREASEPENCIL", 2)
            if not others:
                self.note(tree, "None yet: use the Annotate tab")
    def room_leaves(self, tree, tool, levels, kind, icon, steps=2):
        """The rooms of each storey, each one opening its view of this kind."""
        if self.rooms is None:
            self.rooms = views.rooms_by_storey(tool)
        rooms = self.rooms
        for key, name in levels:
            if key in rooms:
                row = self.indent(tree, steps)
                row.active = False
                row.label(text=name, translate=False)
                for room in rooms[key]:
                    self.leaf(tree, views.label(room), f"{kind}:{room.GlobalId}", icon, steps + 1)
        if not rooms:
            self.note(tree, "None yet: use Room, in the ribbon")

    def branch(self, tree, name, text, steps=0):
        opened = getattr(self.state, name)
        row = self.indent(tree, steps)
        row.prop(self.state, name, text=tr(text), icon="DOWNARROW_HLT" if opened else "RIGHTARROW", emboss=False, translate=False)
        return opened

    def indent(self, tree, steps):
        row = tree.row(align=True)
        row.alignment = "LEFT"
        for _ in range(steps):                    # a single wide separator would also be tall
            row.separator(factor=1.5)
        return row

    def leaf(self, tree, text, view, icon, steps=2):
        here = view == self.present
        self.indent(tree, steps).operator("arqrev.show_view", text=text, icon=icon, emboss=here, depress=here, translate=False).view = view

    def drawing_leaf(self, tree, drawing, icon, steps):
        here = self.present == f"DRAWING:{drawing.GlobalId}"
        row = self.indent(tree, steps)
        row.operator("arqrev.open_drawing", text=drawing.Name or "-", icon=icon, emboss=here, depress=here, translate=False).drawing_id = drawing.id()

    def note(self, tree, text):
        row = self.indent(tree, 2)
        row.active = False
        row.label(text=tr(text), translate=False)


CLASSES = (
    ARQREV_OT_apply,
    ARQREV_OT_change_type,
    ARQREV_OT_show_view,
    ARQREV_OT_open_drawing,
    ARQREV_MT_types,
    ARQREV_PT_properties,
    ARQREV_PT_browser,
)
