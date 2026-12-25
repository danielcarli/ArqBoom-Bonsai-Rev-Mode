# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""Families: the branch of the project browser that finds types and their pieces, and the window that edits a type."""

import bpy

from . import quantities, views
from .commands import ArqRevOperator, Refusal, class_name
from .i18n import tr

FIRST = ("Wall", "Door", "Window", "Slab", "Roof", "Covering", "Stair", "Railing", "Column", "Beam", "Furniture", "Sanitary Terminal", "Light Fixture")
MOST = 60                         # rows drawn in the browser; the search finds the rest
OWN_SETS = ("BBIM_", "EPset_", "Qto_", "ArqBoom_")
cache = {"state": None, "groups": []}
materials = []                    # items of the material menus; Blender needs them kept alive


def shorter(text, most):
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def without_number(name):
    """"Chair" from "Chair 12", but "Door 0.80 x 2.10" and "Pipe DN 50" keep their measure."""
    rest = name.rstrip("0123456789")
    base = rest.rstrip(" :#-")
    last = base.split()[-1] if base else ""
    measure = last in ("x", "X", "Ø") or (last.isupper() and len(last) < 4)
    return name if rest == name or rest == base or measure else base


def with_count(text, count):
    return tr(text) + " (" + (tr("1 piece") if count == 1 else tr("{} pieces").format(count)) + ")"


def groups(tool):
    """[(kind in words, [(type or None, name, [pieces])])] of the open project, in alphabetical order."""
    import ifcopenshell.util.element as util

    state = quantities.Watch.state(tool)
    if cache["state"] == state:
        return cache["groups"]
    ifc, found = tool.Ifc.get(), {}
    for t in ifc.by_type("IfcElementType"):
        found.setdefault(class_name(t.is_a()), {})[t.id()] = (t.id(), t.Name or "-", [])
    for element in ifc.by_type("IfcElement"):
        if element.is_a("IfcFeatureElement") or element.is_a("IfcGeographicElement"):
            continue
        t = util.get_type(element)
        rows = found.setdefault(class_name((t if t and t.is_a("IfcElementType") else element).is_a()), {})
        if t:                                     # the door and window types of IFC2X3 are not an IfcElementType
            rows.setdefault(t.id(), (t.id(), t.Name or "-", []))[2].append(element.id())
        else:                                     # pieces without a type are put together by name: "Chair 1", "Chair 2"
            name = without_number((element.Name or "").strip()) or "-"
            rows.setdefault(name, (0, name, []))[2].append(element.id())
    cache["state"] = state
    cache["groups"] = sorted(((tr(kind), kind, sorted(rows.values(), key=lambda r: (not r[0], r[1].lower()))) for kind, rows in found.items()),
                             key=lambda g: (FIRST.index(g[1]) if g[1] in FIRST else len(FIRST), g[0]))
    return cache["groups"]


class ARQREV_OT_toggle_kind(bpy.types.Operator):
    bl_idname = "arqrev.toggle_kind"
    bl_label = "Open or Close"
    bl_options = {"INTERNAL"}

    kind: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    def execute(self, context):
        state = context.window_manager.arqrev
        opened = set(filter(None, state.kinds.split("|")))
        state.kinds = "|".join(opened ^ {self.kind})
        return {"FINISHED"}


class ARQREV_OT_select_family(ArqRevOperator, bpy.types.Operator):
    bl_idname = "arqrev.select_family"
    bl_label = "Select Pieces"

    kind: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    row: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        return tr("Select all the pieces like this one in the open view")

    def run(self):
        tool, context = views.bonsai_tool(), bpy.context
        pieces = next((r[2] for _, kind, rows in groups(tool) if kind == self.kind for r in rows if str(r[0] or r[1]) == self.row), [])
        objects = [o for o in (tool.Ifc.get_object(tool.Ifc.get().by_id(i)) for i in pieces) if o]
        seen = [o for o in objects if o.visible_get(viewport=context.space_data)]
        if objects and not seen:                  # they are on another floor
            views.show(context.window, "PROJECT", "", context.window_manager.arqrev.cut_height)
            seen = [o for o in objects if o.visible_get(viewport=context.space_data)]
        bpy.ops.object.select_all(action="DESELECT")
        for o in seen:
            o.select_set(True)
        context.view_layer.objects.active = seen[0] if seen else None
        context.window_manager.arqrev.family = self.row
        self.report({"INFO"}, tr("Selected: {}").format(len(seen)))
        return True


def draw_browser(panel, tree, tool):
    state = panel.state
    row = tree.row(align=True)
    row.prop(state, "search", text="", icon="VIEWZOOM", placeholder=tr("Search families"))
    tree.separator()
    words, opened, left = state.search.lower().split(), state.kinds.split("|"), MOST
    for text, kind, rows in groups(tool):
        if words:
            rows = [r for r in rows if all(w in f"{text} {r[1]}".lower() for w in words)]
        if not rows:
            continue
        is_open = bool(words) or kind in opened
        line = panel.indent(tree, 1)
        line.operator("arqrev.toggle_kind", text=f"{text} ({sum(len(r[2]) for r in rows)})", icon="DOWNARROW_HLT" if is_open else "RIGHTARROW",
                      emboss=False, translate=False).kind = kind
        if not is_open:
            continue
        loose = False
        for number, name, pieces in rows:
            if left <= 0:
                break
            left -= 1
            if not number and not loose:
                loose = True
                note = panel.indent(tree, 3)
                note.active = False
                note.label(text=tr("Without a type"), translate=False)
            line = tree.split(factor=0.84, align=True) if number else tree.row(align=True)
            name_side = line.row(align=True)
            name_side.alignment = "LEFT"
            for _ in range(3):
                name_side.separator(factor=1.5)
            key = str(number or name)
            here = state.family == key
            button = name_side.operator("arqrev.select_family", text=f"{shorter(name, 25 if number else 32)} ({len(pieces)})", emboss=here, depress=here, translate=False)
            button.kind, button.row = kind, key
            if number:
                actions = line.row(align=True)
                actions.alignment = "RIGHT"
                actions.operator("arqrev.edit_type", text="", icon="GREASEPENCIL", emboss=False).type_id = number
                actions.operator("arqrev.place_type", text="", icon="ADD", emboss=False).type_id = number
    if left <= 0:
        panel.note(tree, "There are more: use the search")


# ------------------------------------------------------------------ the window that edits a type


def material_items(self, context):
    return materials


class ARQREV_PG_layer(bpy.types.PropertyGroup):
    layer: bpy.props.IntProperty()
    material: bpy.props.EnumProperty(items=material_items)
    thickness: bpy.props.FloatProperty(subtype="DISTANCE", unit="LENGTH", min=0, precision=3, step=0.1)


def nominal(tool, t, pieces):
    """(width, height) in metres of the pieces of a door or window type."""
    for i in pieces:
        element = tool.Ifc.get().by_id(i)
        size = quantities.size_of(element) if element.is_a() in quantities.OPENINGS else None
        if size:
            scale = quantities.length_scale(tool.Ifc.get())
            return size[0] * scale, size[1] * scale
    return None


def opening_of(tool, t):
    """(width, height) in metres of the hole that the type makes in a wall, from its profile, or None."""
    found = []

    def points(entity):
        if entity.is_a("IfcCartesianPoint"):
            found.append(entity.Coordinates)
        elif entity.is_a("IfcCartesianPointList"):
            found.extend(entity.CoordList)
        else:
            for value in entity:
                for v in value if isinstance(value, tuple) else (value,):
                    if hasattr(v, "is_a") and not v.is_a("IfcRepresentationContext"):
                        points(v)

    for m in t.RepresentationMaps or ():
        if m.MappedRepresentation.RepresentationIdentifier == "Profile":
            for item in m.MappedRepresentation.Items:
                points(item)
    found = [p for p in found if len(p) == 3]
    if len(found) < 3:
        return None
    scale = quantities.length_scale(tool.Ifc.get())
    return tuple((max(p[i] for p in found) - min(p[i] for p in found)) * scale for i in (0, 2))


def own_properties(t):
    import ifcopenshell.util.element as util

    return [(name, value) for pset, values in util.get_psets(t).items() if not pset.startswith(OWN_SETS)
            for name, value in values.items() if name != "id" and value not in (None, "")]


class ARQREV_OT_edit_type(ArqRevOperator, bpy.types.Operator):
    bl_idname = "arqrev.edit_type"
    bl_label = "Edit Type"

    type_id: bpy.props.IntProperty(options={"HIDDEN", "SKIP_SAVE"})
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})
    copy: bpy.props.BoolProperty(options={"SKIP_SAVE"})
    width: bpy.props.FloatProperty(subtype="DISTANCE", unit="LENGTH", min=0.1, precision=3, step=1, options={"SKIP_SAVE"})
    height: bpy.props.FloatProperty(subtype="DISTANCE", unit="LENGTH", min=0.1, precision=3, step=1, options={"SKIP_SAVE"})
    layers: bpy.props.CollectionProperty(type=ARQREV_PG_layer, options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        return tr("See and change what all the pieces of this type have in common")

    def invoke(self, context, event):
        import ifcopenshell.util.element as util

        tool, t = views.bonsai_tool(), self.type()
        ifc = tool.Ifc.get()
        self.name = t.Name or ""
        self.pieces = [e.id() for e in util.get_types(t)]
        materials[:] = [(str(m.id()), m.Name or "-", "") for m in sorted(ifc.by_type("IfcMaterial"), key=lambda m: m.Name or "")]
        scale = quantities.length_scale(ifc)
        made = util.get_material(t)
        self.layers.clear()
        if made and made.is_a("IfcMaterialLayerSet"):
            for layer in made.MaterialLayers:
                item = self.layers.add()
                item.layer, item.thickness = layer.id(), layer.LayerThickness * scale
                if layer.Material:
                    item.material = str(layer.Material.id())
        self.size, self.opening = nominal(tool, t, self.pieces), opening_of(tool, t)
        self.properties_ = own_properties(t)
        self.kind = tr(class_name(t.is_a()))
        self.resizable = any(util.get_pset(t, n) for n in ("BBIM_Door", "BBIM_Window"))
        if self.resizable:
            props = self.parametric(tool, t)
            self.width, self.height, self.opening = props.overall_width, props.overall_height, None
        return context.window_manager.invoke_props_dialog(self, width=560, title=tr("Edit Type"), confirm_text=with_count("Apply", len(self.pieces)))

    def type(self):
        """The type to edit. Raises RuntimeError when it is gone."""
        t = views.bonsai_tool().Ifc.get().by_id(self.type_id)
        if not t.is_a("IfcTypeProduct"):
            raise RuntimeError("not a type")
        return t

    def parametric(self, tool, t):
        return getattr(tool.Model, "get_door_props" if t.is_a() in ("IfcDoorType", "IfcDoorStyle") else "get_window_props")(tool.Ifc.get_object(t))

    def draw(self, context):
        from .palettes import length_text

        layout, count = self.layout, len(self.pieces)

        def row(column, text):
            split = column.split(factor=0.3)
            split.label(text=tr(text), translate=False)
            return split

        def section(text, icon):
            box = layout.box()
            title = box.row()
            title.active = False
            title.label(text=tr(text), icon=icon, translate=False)
            return box.column(align=True)

        column = layout.column(align=True)
        row(column, "Family").label(text=self.kind, translate=False)
        row(column, "Type").prop(self, "name", text="")

        warning = layout.box().column(align=True)
        warning.alert = not self.copy and count > 1
        text = tr("Nothing else changes: the new type starts without pieces") if self.copy else (
            tr("What you change here changes all {} pieces of this type").format(count) if count > 1 else tr("Only one piece has this type") if count else tr("No piece has this type yet"))
        warning.label(text=text, icon="INFO" if self.copy or count < 2 else "ERROR", translate=False)
        layout.prop(self, "copy", text=tr("Create a new type, and leave this one as it is"), translate=False)

        if self.layers:
            column = section("Layers, from the outside to the inside", "MOD_SOLIDIFY")
            for item in self.layers:
                split = column.split(factor=0.75, align=True)
                split.prop(item, "material", text="", translate=False)
                split.prop(item, "thickness", text="")
            split = column.split(factor=0.75)
            split.label(text=tr("Total thickness"), translate=False)
            split.label(text=length_text(context, sum(i.thickness for i in self.layers)), translate=False)
        if self.resizable:
            column = section("Dimensions", "DRIVER_DISTANCE")
            row(column, "Width").prop(self, "width", text="")
            row(column, "Height").prop(self, "height", text="")
        elif self.size or self.opening:
            column = section("Dimensions", "DRIVER_DISTANCE")
            for text, values in (("Door or window", self.size), ("Hole in the wall", self.opening)):
                if values:
                    row(column, text).label(text=" x ".join(f"{v * 100:.1f}".rstrip("0").rstrip(".").replace(".", ",") for v in values) + " cm", translate=False)
            if self.size and self.opening and max(o - s for o, s in zip(self.opening, self.size)) > 0.1:
                note = column.column()
                note.alert = True
                note.label(text=tr("The hole is larger than the piece: a gap is left around it"), icon="ERROR", translate=False)
            note = column.column()
            note.active = False
            note.label(text=tr("Fixed shape: Bonsai cannot change these measures"), icon="LOCKED", translate=False)
        if self.properties_:
            column = section("Information", "TEXT")
            for name, value in self.properties_[:8]:
                row(column, name).label(text=str(value), translate=False)

    def run(self):
        from bonsai.bim.ifc import IfcStore

        if not self.name.strip():
            raise Refusal("Write a name for the type")
        if self.layers and sum(i.thickness for i in self.layers) < 0.001:
            raise Refusal("The measures must be greater than zero")
        IfcStore.execute_ifc_operator(self, bpy.context)
        return True

    def _execute(self, context):
        import ifcopenshell.util.element as util
        from bonsai.bim.module.model import slab, wall

        tool = views.bonsai_tool()
        ifc, t = tool.Ifc.get(), self.type()
        if self.copy:
            before = {e.id() for e in ifc.by_type("IfcElementType")}
            name = self.name if self.name != t.Name else f"{self.name} 2"
            bpy.ops.bim.duplicate_type(element=self.type_id, name=name)
            t = next(e for e in ifc.by_type("IfcElementType") if e.id() not in before)
        elif self.name != t.Name:
            tool.Ifc.run("attribute.edit_attributes", product=t, attributes={"Name": self.name})
            obj = tool.Ifc.get_object(t)
            if obj:
                tool.Root.set_object_name(obj, t)
        if self.width and any(util.get_pset(t, n) for n in ("BBIM_Door", "BBIM_Window")):
            obj, kind = tool.Ifc.get_object(t), "door" if util.get_pset(t, "BBIM_Door") else "window"
            with bpy.context.temp_override(active_object=obj, object=obj, selected_objects=[obj]):
                getattr(bpy.ops.bim, f"enable_editing_{kind}")()
                props = self.parametric(tool, t)
                props.overall_width, props.overall_height = self.width, self.height
                getattr(bpy.ops.bim, f"finish_editing_{kind}")()
        made, scale = util.get_material(t), quantities.length_scale(ifc)
        changed = None
        for item, layer in zip(self.layers, made.MaterialLayers if self.layers else ()):
            if abs(layer.LayerThickness * scale - item.thickness) > 1e-5 or (layer.Material and str(layer.Material.id()) != item.material):
                tool.Ifc.run("material.edit_layer", layer=layer, attributes={"LayerThickness": item.thickness / scale},
                             material=ifc.by_id(int(item.material)) if layer.Material and item.material else layer.Material)
                changed = layer
        if changed:
            slab.DumbSlabPlaner().regenerate_from_layer(changed)
            wall.DumbWallPlaner().regenerate_from_layer(changed)


CLASSES = (ARQREV_PG_layer, ARQREV_OT_toggle_kind, ARQREV_OT_select_family, ARQREV_OT_edit_type)
