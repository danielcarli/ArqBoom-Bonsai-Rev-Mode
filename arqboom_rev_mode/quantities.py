# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""Quantities: calculate them, tell when they no longer match the model, and list them.

The numbers are kept in the IFC file, in the standard quantity sets (Qto_...). A fingerprint of the geometry they were
calculated from is kept in the project, in the property set ArqBoom_Quantities; when the geometry of the model has another
fingerprint, the quantities are out of date.
"""
import csv
import hashlib
from datetime import datetime
from math import isfinite

import bpy
from bpy_extras.io_utils import ExportHelper

from . import views
from .commands import ArqRevOperator, Refusal, class_name
from .i18n import language, tr

PSET = "ArqBoom_Quantities"
LARGEST = 1000                    # m; a larger door or window is a mistake in the file
WAIT = 0.8                        # s without changes before the fingerprint is checked again
# meshes are told apart by their number in the file: Bonsai writes a new one when a mesh is edited
BY_NUMBER = {"IfcPolygonalFaceSet", "IfcTriangulatedFaceSet", "IfcFacetedBrep", "IfcFaceBasedSurfaceModel", "IfcShellBasedSurfaceModel"}
IGNORED = {"IfcOwnerHistory", "IfcGeometricRepresentationContext", "IfcGeometricRepresentationSubContext"}
OPENINGS = {"IfcDoor": "Qto_DoorBaseQuantities", "IfcWindow": "Qto_WindowBaseQuantities"}
COLUMNS = ("Width", "Height", "Length", "Perimeter", "Area", "Volume")
# columns of the spreadsheet, by the names of the standard quantities; the first one present is used
SOURCES = {
    "Width": ("Width",), "Height": ("Height",), "Length": ("Length",), "Perimeter": ("Perimeter", "GrossPerimeter"),
    "Area": ("Area", "NetSideArea", "NetFloorArea", "NetArea", "NetSurfaceArea", "OuterSurfaceArea"), "Volume": ("NetVolume", "GrossVolume"),
}


def text_of(value, done):
    """The value with everything that it refers to, as text."""
    if isinstance(value, float):
        return format(value, ".9g")
    if isinstance(value, tuple):
        return "(" + ",".join(text_of(v, done) for v in value) + ")"
    if not hasattr(value, "is_a"):
        return repr(value)
    name, number = value.is_a(), value.id()
    if name in IGNORED:
        return name
    if name in BY_NUMBER:
        return f"{name}{number}"
    if number and number in done:
        return done[number]
    if number:
        done[number] = name                       # in case it refers to itself
    text = hashlib.sha1(f"{name}{[text_of(v, done) for v in value]}".encode()).hexdigest()
    if number:
        done[number] = text
    return text


def body(product, done):
    shape = product.Representation
    if not shape:
        return []
    try:
        return [text_of(r.Items, done) for r in shape.Representations if r.RepresentationIdentifier == "Body"]
    except RecursionError:                        # hundreds of cuts inside each other: tell it apart by its number
        return [str(shape.id())]


def fingerprint(ifc):
    done, parts = {}, []
    for element in ifc.by_type("IfcElement") + ifc.by_type("IfcSpace"):
        if element.is_a("IfcFeatureElement"):
            continue
        part = [element.is_a(), element.GlobalId, *body(element, done)]
        if element.is_a() in OPENINGS:
            part += [text_of(element.OverallWidth, done), text_of(element.OverallHeight, done)]
        part += sorted(str(body(rel.RelatedOpeningElement, done)) for rel in getattr(element, "HasOpenings", None) or ())
        parts.append("|".join(part))
    return hashlib.sha1("\n".join(sorted(parts)).encode()).hexdigest()


def saved(ifc):
    """What was kept in the project by the last calculation."""
    import ifcopenshell.util.element as util

    projects = ifc.by_type("IfcProject")
    return util.get_pset(projects[0], PSET) or {} if projects else {}


class Watch:
    """Follows the project and keeps WindowManager.arqrev.quantities: "" no project, NONE never calculated, CURRENT or STALE."""

    seen, since, checked = None, 0.0, None

    @classmethod
    def state(cls, tool):
        """Something that changes with every change of the project, undo and redo included."""
        from bonsai.bim.ifc import IfcStore

        return id(tool.Ifc.get()), IfcStore.last_transaction, len(IfcStore.history), len(IfcStore.future)

    @classmethod
    def look(cls, context, now):
        """Returns True when the answer changed. Called a few times per second; the fingerprint waits for a pause in the work."""
        props, tool = context.window_manager.arqrev, views.bonsai_tool()
        state = cls.state(tool) if tool else None
        if state != cls.seen:
            cls.seen, cls.since = state, now
        if state == cls.checked or (state and (now - cls.since < WAIT or context.window.modal_operators)):
            return False
        cls.checked = state
        answer = ""
        if tool:
            kept = saved(tool.Ifc.get()).get("Fingerprint")
            answer = "NONE" if not kept else "CURRENT" if kept == fingerprint(tool.Ifc.get()) else "STALE"
        changed = answer != props.quantities
        props.quantities = answer
        return changed


def calculate(ifc):
    import ifc5d.qto
    import ifcopenshell.api.pset
    import ifcopenshell.util.element as util

    rules = ifc5d.qto.rules["IFC4X3QtoBaseQuantities" if ifc.schema.startswith("IFC4X3") else "IFC4QtoBaseQuantities"]
    elements = {e for e in ifc.by_type("IfcElement") + ifc.by_type("IfcSpace") if not e.is_a("IfcFeatureElement") and e.is_a() not in OPENINGS}
    results = ifc5d.qto.quantify(ifc, elements, rules)
    # Bonsai measures a window with its shutters and does not measure doors: the nominal size is what counts here
    square = area_scale(ifc)
    for name, qto in OPENINGS.items():
        for element in ifc.by_type(name):
            if size_of(element):
                width, height = size_of(element)
                results[element] = {qto: {"Width": width, "Height": height, "Perimeter": 2 * (width + height),
                                          "Area": width * height * length_scale(ifc) ** 2 / square}}
    for element, sets in results.items():
        for name, values in sets.items():
            write_set(ifc, element, name, {k: v for k, v in values.items() if v is not None and isfinite(v)})
    project = ifc.by_type("IfcProject")[0]
    kept = util.get_pset(project, PSET)
    pset = ifc.by_id(kept["id"]) if kept else ifcopenshell.api.pset.add_pset(ifc, product=project, name=PSET)
    ifcopenshell.api.pset.edit_pset(ifc, pset=pset, properties={"Fingerprint": fingerprint(ifc), "CalculatedOn": datetime.now().isoformat(" ", "minutes")})
    return len(results)


def size_of(element):
    """(width, height) of a door or window, in the units of the project, or None when it has no size that makes sense."""
    width, height = element.OverallWidth, element.OverallHeight
    scale = length_scale(element.file)
    return (width, height) if width and height and min(width, height) > 0 and max(width, height) * scale < LARGEST else None


def write_set(ifc, element, name, values):
    """Like ifc5d.qto.edit_qtos, which stops when the element has a common property set with the name of a quantity set."""
    import ifcopenshell.api.pset
    import ifcopenshell.util.element as util

    kept = util.get_pset(element, name, qtos_only=True, should_inherit=False)
    if kept:
        qto = ifc.by_id(kept["id"])
    else:                                         # made with another name, because add_qto returns the common property set
        qto = ifcopenshell.api.pset.add_qto(ifc, product=element, name="ArqBoom_New")
        qto.Name = name
    in_other_units = {q.Name: None for q in qto.Quantities or () if getattr(q, "Unit", None)}
    if in_other_units:                            # None removes them; they come back below in the units of the project
        ifcopenshell.api.pset.edit_qto(ifc, qto=qto, properties=in_other_units)
    ifcopenshell.api.pset.edit_qto(ifc, qto=qto, properties=values)


def length_scale(ifc):
    import ifcopenshell.util.unit as unit

    return unit.calculate_unit_scale(ifc)


def area_scale(ifc, kind="AREAUNIT"):
    import ifcopenshell.util.unit as unit

    return unit.calculate_unit_scale(ifc, kind) if unit.get_project_unit(ifc, kind) else length_scale(ifc) ** (2 if kind == "AREAUNIT" else 3)


def quantities_of(element):
    """{column: value in metres, m2 or m3} of an element, from its quantity sets."""
    import ifcopenshell.util.element as util

    ifc, found = element.file, {}
    for qto in util.get_psets(element, qtos_only=True, should_inherit=False).values():
        found = {**{k: v for k, v in qto.items() if isinstance(v, (int, float)) and k != "id"}, **found}
    scales = {"Area": area_scale(ifc), "Volume": area_scale(ifc, "VOLUMEUNIT")}
    values = {}
    for column, names in SOURCES.items():
        name = next((n for n in names if found.get(n)), None)
        if name:
            values[column] = found[name] * scales.get(column, length_scale(ifc))
    return values


def in_words(column, value):
    """12.34 m2, in the way of the chosen language."""
    unit = {"Area": " m²", "Volume": " m³"}.get(column, " m")
    return number(value) + unit


def number(value, places=2):
    text = f"{value:.{places}f}"
    return text if language() == "EN" else text.replace(".", ",")


def openings(ifc, ifc_class):
    """([(name, width, height, count)], number of elements without a size), the widest first."""
    import ifcopenshell.util.element as util

    rows, unsized, scale = {}, 0, length_scale(ifc)
    for element in ifc.by_type(ifc_class):
        size = size_of(element)
        if size is None:
            unsized += 1
            continue
        kind = util.get_type(element)
        key = (kind.Name if kind and kind.Name else element.Name) or "-", *(round(side * scale, 3) for side in size)
        rows[key] = rows.get(key, 0) + 1
    return [(*key, count) for key, count in sorted(rows.items(), key=lambda r: (-r[0][1] * r[0][2], r[0][0]))], unsized


class ARQREV_OT_quantities(ArqRevOperator, bpy.types.Operator):
    bl_idname = "arqrev.quantities"
    bl_label = "Recalculate Quantities"

    @classmethod
    def description(cls, context, properties):
        return tr("Calculate the areas, volumes and measures of the whole project again and keep them in the IFC file")

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and views.bonsai_tool() is not None

    def run(self):
        from bonsai.bim.ifc import IfcStore

        window = bpy.context.window
        window.cursor_set("WAIT")
        try:
            IfcStore.execute_ifc_operator(self, bpy.context)
        except Exception as error:                # a project can be wrong in many ways. Ctrl+Z takes back what was already written
            print("ArqBoom Rev Mode:", error)
            raise Refusal("Bonsai could not calculate the quantities of this project") from None
        finally:
            window.cursor_set("DEFAULT")
        bpy.context.window_manager.arqrev.quantities = "CURRENT"
        Watch.seen = Watch.checked = Watch.state(views.bonsai_tool())
        for area in window.screen.areas:
            area.tag_redraw()
        self.report({"INFO"}, tr("Quantities calculated for {} elements").format(self.count))
        return True

    def _execute(self, context):
        self.count = calculate(views.bonsai_tool().Ifc.get())


class ARQREV_OT_schedule(bpy.types.Operator):
    bl_idname = "arqrev.schedule"
    bl_label = "Schedule"
    bl_options = {"INTERNAL"}

    kind: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        return tr("List the rooms, with their areas" if properties.kind == "ROOMS" else "List the doors and windows, with sizes and areas")

    def execute(self, context):
        return context.window_manager.invoke_popup(self, width=620)

    def draw(self, context):
        tool = views.bonsai_tool()
        if tool is None:
            return
        (self.rooms if self.kind == "ROOMS" else self.openings)(tool)
        if self.kind == "ROOMS":
            draw_state(self.layout.row(), context)

    def row(self, column, cells, widths, active=True):
        line = column.row()
        line.active = active
        for cell, width in zip(cells, widths):
            part = line.row()
            part.ui_units_x = width
            part.alignment = "LEFT" if width > 6 else "RIGHT"
            part.label(text=cell, translate=False)

    def openings(self, tool):
        widths = 13, 5, 4, 4, 4, 5
        for ifc_class, name in (("IfcDoor", "Doors"), ("IfcWindow", "Windows")):
            rows, unsized = openings(tool.Ifc.get(), ifc_class)
            box = self.layout.box().column()
            box.label(text=tr(name), icon="MESH_PLANE", translate=False)
            self.row(box, [tr(t) for t in ("Type", "Quantity", "Width", "Height", "Area", "Total Area")], widths, active=False)
            for name, width, height, count in rows[:40]:
                area = width * height
                self.row(box, (name, str(count), number(width), number(height), number(area), number(area * count) + " m²"), widths)
            self.row(box, (tr("Total"), str(sum(r[3] for r in rows)), "", "", "", number(sum(r[1] * r[2] * r[3] for r in rows)) + " m²"), widths)
            if unsized:
                box.label(text=tr("Not counted, because they have no width and height: {}").format(unsized), icon="INFO", translate=False)

    def rooms(self, tool):
        widths = 11, 7, 5, 5, 5
        box, total = self.layout.box().column(), 0
        self.row(box, [tr(t) for t in ("Room", "Level", "Area", "Perimeter", "Volume")], widths, active=False)
        storeys = views.Storeys(tool)
        for key, rooms in views.rooms_by_storey(tool).items():
            for room in rooms:
                values = quantities_of(room)
                total += values.get("Area", 0)
                self.row(box, (views.label(room), views.label(storeys.entities[key]) if key in storeys.entities else "-",
                               *(in_words(c, values[c]) if c in values else "-" for c in ("Area", "Perimeter", "Volume"))), widths)
        self.row(box, (tr("Total"), "", in_words("Area", total), "", ""), widths)


def harmless(text):
    """A spreadsheet program would run a cell that starts with one of these as a formula."""
    text = " ".join(str(text).split())
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def write_spreadsheet(ifc, path):
    import ifcopenshell.util.element as util

    # what Excel expects in each language
    comma = language() != "EN"
    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        table = csv.writer(file, delimiter=";" if comma else ",")
        table.writerow([tr(t) for t in ("Category", "Type", "Name", "Level")] + [f"{tr(c)} ({'m²' if c == 'Area' else 'm³' if c == 'Volume' else 'm'})" for c in COLUMNS])
        rows = []
        for element in ifc.by_type("IfcElement") + ifc.by_type("IfcSpace"):
            values = quantities_of(element) if not element.is_a("IfcFeatureElement") else None
            if not values:
                continue
            place = util.get_aggregate(element) if element.is_a("IfcSpace") else util.get_container(element)
            kind = util.get_type(element)
            words = tr(class_name(element.is_a())), (kind.Name if kind else "") or "", element.LongName if element.is_a("IfcSpace") and element.LongName else element.Name or "", views.label(place) if place else ""
            rows.append([harmless(w) for w in words] + [number(values[c], 3) if c in values else "" for c in COLUMNS])
        table.writerows(sorted(rows))
    return len(rows)


class ARQREV_OT_spreadsheet(bpy.types.Operator, ExportHelper):
    bl_idname = "arqrev.spreadsheet"
    bl_label = "Save"
    bl_options = {"INTERNAL"}

    filename_ext = ".csv"
    filter_glob: bpy.props.StringProperty(default="*.csv", options={"HIDDEN"})

    @classmethod
    def description(cls, context, properties):
        return tr("Save the quantities as a spreadsheet, to open in Excel")

    def invoke(self, context, event):
        self.filepath = tr("Quantities") + ".csv"
        return super().invoke(context, event)

    def execute(self, context):
        tool = views.bonsai_tool()
        if tool is None:
            return {"CANCELLED"}
        try:
            count = write_spreadsheet(tool.Ifc.get(), self.filepath)
        except OSError as error:                  # no permission, or the file is open in Excel
            self.report({"ERROR"}, f"{tr('The file could not be saved')}: {error.strerror}")
            return {"CANCELLED"}
        self.report({"INFO"}, tr("Spreadsheet saved with {} elements").format(count))
        return {"FINISHED"}


STATES = {"NONE": ("Calculate Quantities", "PLAY"), "CURRENT": ("Quantities Up to Date", "CHECKMARK"), "STALE": ("Out of Date: Recalculate Quantities", "ERROR")}


def draw_state(row, context):
    """The button that calculates, red when the quantities no longer match the model."""
    state = context.window_manager.arqrev.quantities
    if state:
        text, icon = STATES[state]
        row.alert = state == "STALE"
        row.ui_units_x = 6 + 0.36 * len(tr(text))
        row.operator("arqrev.quantities", text=tr(text), icon=icon, translate=False)


CLASSES = (ARQREV_OT_quantities, ARQREV_OT_schedule, ARQREV_OT_spreadsheet)
