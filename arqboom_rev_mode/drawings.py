# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""Saved views: plans, sections and elevations with their own name, scale and hidden categories, to duplicate, rename and delete.

They are Bonsai's drawings, kept in the IFC file. The printable file of a drawing is only made when the user asks Bonsai for it.
"""
from pathlib import PurePosixPath, PureWindowsPath

import bpy

from . import views
from .commands import ArqRevOperator, Refusal, class_name, new_drawing, open_drawing
from .i18n import tr

SCALES = (5, 10, 20, 25, 50, 75, 100, 125, 200, 250, 500)
PLANS = {"PLAN_VIEW": "MESH_GRID", "REFLECTED_PLAN_VIEW": "LIGHT_AREA"}    # icon of each kind of plan in the browser
LONGEST_NAME = 100


def setting(drawing, name):
    import ifcopenshell.util.element as util

    return util.get_pset(drawing, "EPset_Drawing", name)


def change(tool, drawing, **values):
    import ifcopenshell.util.element as util

    pset = util.get_pset(drawing, "EPset_Drawing")
    if not pset:
        raise Refusal("Bonsai did not make this drawing, so it cannot be changed here")
    tool.Ifc.run("pset.edit_pset", pset=tool.Ifc.get().by_id(pset["id"]), properties=values)


def height(entity, parents):
    """Height of a drawing or storey in the file, in its own units. None when the file does not say.

    parents keeps what was calculated for the placements that many of them share."""
    import ifcopenshell.util.placement as placement

    try:
        own = entity.ObjectPlacement
        point, parent = own.RelativePlacement.Location.Coordinates, own.PlacementRelTo
        if parent is None:
            return float(point[2])
        if parent.id() not in parents:
            parents[parent.id()] = [float(v) for v in placement.get_local_placement(parent)[2]]
        x, y, z, base = parents[parent.id()]
        return x * point[0] + y * point[1] + z * point[2] + base
    except (AttributeError, IndexError, RecursionError, TypeError, ValueError):
        return None


def all_drawings(ifc):
    return sorted((a for a in ifc.by_type("IfcAnnotation") if a.ObjectType == "DRAWING"), key=lambda a: (a.Name or "").casefold())


def by_storey(ifc, storeys):
    """({storey GlobalId: [plans]}, [all the other drawings]). The plan of a storey looks down, or up, from inside it."""
    plans, others, parents = {}, [], {}
    found = all_drawings(ifc)
    levels = [(z, key) for key, storey in storeys.entities.items() if (z := height(storey, parents)) is not None] if found else []
    for drawing in found:
        at = height(drawing, parents) if setting(drawing, "TargetView") in PLANS else None
        below = [level for level in levels if at is not None and level[0] <= at]
        if below:
            plans.setdefault(max(below)[1], []).append(drawing)
        else:
            others.append(drawing)
    return plans, others


def storey_of(tool, drawing):
    """GlobalId of the storey that the plan belongs to, or None."""
    plans, _ = by_storey(tool.Ifc.get(), views.Storeys(tool))
    return next((key for key, found in plans.items() if drawing in found), None)


def is_class(text):
    return text.startswith("Ifc") and text.isalnum()


def hidden_categories(drawing):
    """The classes left out of a drawing, or None when it has another kind of filter, made in Bonsai."""
    text = (setting(drawing, "Exclude") or "").strip()
    if not text:
        return set()
    classes = text.split(" + ")
    return set(classes) if all(map(is_class, classes)) else None


def categories(ifc):
    """[(class, name)] of the elements in the project, by name."""
    classes = {e.is_a() for e in ifc.by_type("IfcElement") if not e.is_a("IfcFeatureElement")}
    return sorted(((c, tr(class_name(c))) for c in classes), key=lambda c: c[1].casefold())


def file_of(tool, name):
    return tool.Drawing.get_default_drawing_path(name).casefold()


def checked_name(tool, name, drawing=None):
    """The name without spaces around it. Two drawings may not have the same name, nor names that make the same file."""
    name = " ".join(name.split())[:LONGEST_NAME]
    if not tool.Drawing.sanitise_filename(name).strip(" .-_"):
        raise Refusal("Write a name with letters or numbers")
    if any(file_of(tool, d.Name or "") == file_of(tool, name) for d in all_drawings(tool.Ifc.get()) if d != drawing):
        raise Refusal("There is already a drawing with this name")
    return name


def free_name(tool, name):
    taken = {file_of(tool, d.Name or "") for d in all_drawings(tool.Ifc.get())}
    return next(n for i in range(1, len(taken) + 2) if file_of(tool, n := f"{name} - {tr('Copy {}').format(i)}") not in taken)


def check_file(tool, drawing):
    """Bonsai moves and deletes the file of a drawing with it. An IFC file from someone else could name any file here."""
    try:
        location = tool.Drawing.get_reference_location(tool.Drawing.get_drawing_document(drawing)) or ""
    except (AttributeError, IndexError, StopIteration):
        location = None
    if location is None:
        raise Refusal("Bonsai did not make this drawing, so it cannot be changed here")
    path = PureWindowsPath(location)              # understands both kinds of slash
    if path.drive or path.root or PurePosixPath(location).is_absolute() or ".." in path.parts or path.suffix.lower() != ".svg":
        raise Refusal("The file of this drawing is outside the folder of the project, so it is left alone")


class DrawingOperator(ArqRevOperator):
    """Changes a drawing in one undo step, and then opens the drawing with the id in self.after, if any."""

    drawing_id: bpy.props.IntProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and views.bonsai_tool() is not None

    def drawing(self):
        try:
            entity = views.bonsai_tool().Ifc.get().by_id(self.drawing_id)
        except RuntimeError:
            entity = None
        if entity is None or not entity.is_a("IfcAnnotation") or entity.ObjectType != "DRAWING":
            raise Refusal("This drawing is no longer in the project")
        return entity

    def run(self):
        from bonsai.bim.ifc import IfcStore

        self.after = None
        self.prepare()
        IfcStore.execute_ifc_operator(self, bpy.context)
        if self.after:
            open_drawing(self.after)
        return True

    def prepare(self):
        """Checks, and what has to happen outside of the change of the project."""
        self.drawing()


class NamedOperator(DrawingOperator):
    name: bpy.props.StringProperty(name="Name", options={"SKIP_SAVE"})

    def invoke(self, context, event):
        try:
            self.name = self.first_name()
        except Refusal as refusal:
            self.report({"WARNING"}, tr(str(refusal)))
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(self, title=self.description(context, self), confirm_text=tr("OK"))

    def draw(self, context):
        row = self.layout.split(factor=0.2)
        row.label(text=tr("Name"), translate=False)
        row.activate_init = True                  # the name is ready to be typed over
        row.prop(self, "name", text="")


class ARQREV_OT_duplicate_drawing(NamedOperator, bpy.types.Operator):
    bl_idname = "arqrev.duplicate_drawing"
    bl_label = "Duplicate"

    annotations: bpy.props.BoolProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        return tr("Duplicate with the dimensions and texts" if properties.annotations else "Duplicate without the dimensions and texts")

    def first_name(self):
        return free_name(views.bonsai_tool(), self.drawing().Name or "-")

    def prepare(self):
        self.drawing()
        self.name = checked_name(views.bonsai_tool(), self.name or self.first_name())

    def _execute(self, context):
        import bonsai.core.drawing as core

        tool, original = views.bonsai_tool(), self.drawing()
        # Bonsai's own way to duplicate the annotations leaves a project that cannot be undone, so they are copied here
        copy = core.duplicate_drawing(tool.Ifc, tool.Blender, tool.Drawing, tool.Geometry, drawing=original, should_duplicate_annotations=False)
        if self.annotations:
            copy_annotations(tool, original, copy)
        core.update_drawing_name(tool.Ifc, tool.Drawing, drawing=copy, name=self.name)
        self.after = copy.id()


def copy_annotations(tool, original, copy):
    """Only in the IFC file: Bonsai brings them to the screen when the drawing opens."""
    old, new = tool.Drawing.get_drawing_group(original), tool.Drawing.get_drawing_group(copy)
    copies = []
    for annotation in tool.Drawing.get_group_elements(old):
        if annotation.is_a("IfcAnnotation") and annotation.ObjectType != "DRAWING":
            copies.append(tool.Ifc.run("root.copy_class", product=annotation))
            tool.Drawing.copy_representation(annotation, copies[-1])
    if copies:
        tool.Ifc.run("group.unassign_group", group=old, products=copies)
        tool.Ifc.run("group.assign_group", group=new, products=copies)


class ARQREV_OT_rename_drawing(NamedOperator, bpy.types.Operator):
    bl_idname = "arqrev.rename_drawing"
    bl_label = "Rename"

    @classmethod
    def description(cls, context, properties):
        return tr("Change the name of this drawing")

    def first_name(self):
        return self.drawing().Name or ""

    def prepare(self):
        tool = views.bonsai_tool()
        self.name = checked_name(tool, self.name, self.drawing())
        check_file(tool, self.drawing())

    def _execute(self, context):
        import bonsai.core.drawing as core

        tool = views.bonsai_tool()
        core.update_drawing_name(tool.Ifc, tool.Drawing, drawing=self.drawing(), name=self.name)


class ARQREV_OT_delete_drawing(DrawingOperator, bpy.types.Operator):
    bl_idname = "arqrev.delete_drawing"
    bl_label = "Delete"

    @classmethod
    def description(cls, context, properties):
        return tr("Delete this drawing, with its dimensions and texts, from the project and from the sheets")

    def invoke(self, context, event):
        try:
            name = self.drawing().Name or "-"
        except Refusal as refusal:
            self.report({"WARNING"}, tr(str(refusal)))
            return {"CANCELLED"}
        return context.window_manager.invoke_confirm(
            self, event, title=tr("Delete this drawing?"), message=name, confirm_text=tr("Delete"), icon="WARNING", translate=False)

    def prepare(self):
        tool, drawing = views.bonsai_tool(), self.drawing()
        check_file(tool, drawing)
        window = bpy.context.window
        if views.current(window.workspace) == ("DRAWING", drawing.GlobalId) or tool.Drawing.is_active_drawing(drawing):
            plans, _ = by_storey(tool.Ifc.get(), views.Storeys(tool))
            storey = next((key for key, found in plans.items() if drawing in found), None)
            views.show(window, "PLAN" if storey else "PROJECT", storey or "", bpy.context.window_manager.arqrev.cut_height)

    def _execute(self, context):
        import bonsai.core.drawing as core

        tool, drawing = views.bonsai_tool(), self.drawing()
        for reference in tool.Drawing.get_sheet_references(drawing):
            tool.Drawing.remove_drawing_from_sheet(reference)
        core.remove_drawing(tool.Ifc, tool.Drawing, drawing=drawing)


class ARQREV_OT_drawing_scale(DrawingOperator, bpy.types.Operator):
    bl_idname = "arqrev.drawing_scale"
    bl_label = "Scale"

    scale: bpy.props.IntProperty(default=100, min=1, options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        return tr("Scale of this drawing when it is printed. It also sets the size of the texts and dimensions")

    def _execute(self, context):
        tool, drawing = views.bonsai_tool(), self.drawing()
        change(tool, drawing, Scale=f"1/{self.scale}", HumanScale=f"1:{self.scale}")
        camera = tool.Ifc.get_object(drawing)
        if camera is not None:
            tool.Drawing.import_camera_props(drawing, camera.data)


class ARQREV_OT_drawing_category(DrawingOperator, bpy.types.Operator):
    bl_idname = "arqrev.drawing_category"
    bl_label = "Show or Hide Category"

    category: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        return tr("Show or hide this category in this drawing only")

    def _execute(self, context):
        tool, drawing = views.bonsai_tool(), self.drawing()
        hidden = hidden_categories(drawing)
        if hidden is None or not is_class(self.category):
            raise Refusal("This drawing has a filter made in Bonsai. Change it there")
        change(tool, drawing, Exclude=" + ".join(sorted(hidden ^ {self.category})) or None)
        self.after = self.drawing_id


class ARQREV_OT_save_plan(ArqRevOperator, bpy.types.Operator):
    """The floor plans of the browser are only ways to look at the model; this makes a plan of its own from one of them."""

    bl_idname = "arqrev.save_plan"
    bl_label = "Duplicate Plan"

    storey: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    ceiling: bpy.props.BoolProperty(options={"HIDDEN", "SKIP_SAVE"})
    name: bpy.props.StringProperty(name="Name", options={"SKIP_SAVE"})

    draw = NamedOperator.draw
    poll = DrawingOperator.poll

    @classmethod
    def description(cls, context, properties):
        return tr("New ceiling plan of this floor, with its own scale and categories" if properties.ceiling
                  else "New plan of this floor, with its own scale, categories, dimensions and texts")

    def first_name(self):
        tool = views.bonsai_tool()
        storey = views.find(tool, self.storey)
        if storey is None or not storey.is_a("IfcBuildingStorey"):
            raise Refusal("This view cannot be opened")
        name = views.label(storey)
        return free_name(tool, f"{name} - {tr('Ceiling')}" if self.ceiling else name)

    invoke = NamedOperator.invoke

    def run(self):
        tool = views.bonsai_tool()
        name = checked_name(tool, self.name or self.first_name())
        views.show(bpy.context.window, "PLAN", self.storey, bpy.context.window_manager.arqrev.cut_height)
        return new_drawing("REFLECTED_PLAN_VIEW" if self.ceiling else "PLAN_VIEW", name=name)


class ARQREV_MT_drawing_scale(bpy.types.Menu):
    bl_label = "Scale"

    def draw(self, context):
        drawing = open_one(context)
        for scale in SCALES if drawing else ():
            here = setting(drawing, "Scale") == f"1/{scale}"
            button = self.layout.operator("arqrev.drawing_scale", text=f"1:{scale}", icon="CHECKMARK" if here else "BLANK1", translate=False)
            button.drawing_id, button.scale = drawing.id(), scale


def open_one(context):
    """The drawing open in the tab, or None."""
    tool, (kind, guid) = views.bonsai_tool(), views.current(context.workspace)
    drawing = views.find(tool, guid) if tool and kind == "DRAWING" else None
    return drawing if drawing is not None and drawing.is_a("IfcAnnotation") else None


def draw_actions(layout, number):
    """Buttons for a drawing, in the menu of the right mouse button and in the properties."""
    layout.operator("arqrev.duplicate_drawing", text=tr("Duplicate"), icon="DUPLICATE", translate=False).drawing_id = number
    button = layout.operator("arqrev.duplicate_drawing", text=tr("Duplicate with Detailing"), icon="COPYDOWN", translate=False)
    button.drawing_id, button.annotations = number, True
    layout.operator("arqrev.rename_drawing", text=tr("Rename"), icon="GREASEPENCIL", translate=False).drawing_id = number
    layout.operator("arqrev.delete_drawing", text=tr("Delete"), icon="TRASH", translate=False).drawing_id = number


def draw_plan_actions(layout, storey):
    layout.operator("arqrev.save_plan", text=tr("Duplicate Plan"), icon="DUPLICATE", translate=False).storey = storey
    button = layout.operator("arqrev.save_plan", text=tr("New Ceiling Plan"), icon="LIGHT_AREA", translate=False)
    button.storey, button.ceiling = storey, True


def draw_context_menu(self, context):
    """What Blender shows on a right click in the project browser, above its own items."""
    button = getattr(context, "button_operator", None)
    name = button.bl_rna.identifier if button else ""
    if name not in ("ARQREV_OT_open_drawing", "ARQREV_OT_show_view") or not context.workspace.get(views.MARK):
        return
    self.layout.operator_context = "INVOKE_DEFAULT"
    if name == "ARQREV_OT_open_drawing":
        draw_actions(self.layout, button.drawing_id)
    elif button.view.startswith("PLAN:"):
        draw_plan_actions(self.layout, button.view.partition(":")[2])
    else:
        return
    self.layout.separator()


CLASSES = (
    ARQREV_OT_duplicate_drawing,
    ARQREV_OT_rename_drawing,
    ARQREV_OT_delete_drawing,
    ARQREV_OT_drawing_scale,
    ARQREV_OT_drawing_category,
    ARQREV_OT_save_plan,
    ARQREV_MT_drawing_scale,
)
