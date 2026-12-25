# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""Schedules: doors and windows, rooms, and every kind of piece, in a window."""
import bpy

from . import families, quantities, tags, views
from .commands import ArqRevOperator
from .i18n import tr
from .quantities import in_words, number

MOST = 25                         # rows of the list of all the pieces; the search finds the rest


class ARQREV_OT_select_pieces(ArqRevOperator, bpy.types.Operator):
    bl_idname = "arqrev.select_pieces"
    bl_label = "Select Pieces"

    numbers: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        return tr("Select these pieces in the open view")

    def run(self):
        ifc = views.bonsai_tool().Ifc.get()
        known = [int(n) for n in self.numbers.split(",") if n.isdigit() and exists(ifc, int(n))]
        self.report({"INFO"}, tr("Selected: {}").format(families.select(known)))
        return True


def exists(ifc, number):
    try:
        return bool(ifc.by_id(number))
    except RuntimeError:
        return False


class ARQREV_OT_schedule(bpy.types.Operator):
    bl_idname = "arqrev.schedule"
    bl_label = "Schedule"
    bl_options = {"INTERNAL"}

    kind: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    search: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE", "TEXTEDIT_UPDATE"})

    @classmethod
    def description(cls, context, properties):
        return tr({"ROOMS": "List the rooms, with their areas", "PIECES": "List all the pieces of the project, by category and type"}.get(
            properties.kind, "List the doors and windows, with sizes and areas"))

    def execute(self, context):
        return context.window_manager.invoke_popup(self, width=640)

    def draw(self, context):
        tool = views.bonsai_tool()
        if tool is None:
            return
        {"ROOMS": self.rooms, "PIECES": self.pieces}.get(self.kind, self.openings)(tool)
        if self.kind == "ROOMS":
            quantities.draw_state(self.layout.row(), context)

    def row(self, column, cells, widths, active=True):
        """A cell is a text, or (text, operator, {values})."""
        line = column.row()
        line.active = active
        for cell, width in zip(cells, widths):
            part = line.row()
            part.ui_units_x = width
            part.alignment = "LEFT" if width > 6 else "RIGHT"
            if isinstance(cell, str):
                part.label(text=cell, translate=False)
            else:
                button = part.operator(cell[1], text=cell[0], translate=False, emboss=cell[1] == "arqrev.set_mark")
                for name, value in cell[2].items():
                    setattr(button, name, value)

    def openings(self, tool):
        widths = 4, 12, 4.5, 4, 4, 4, 5
        if any(tool.Ifc.get().by_type(c) for c in quantities.MARKS):
            self.layout.operator("arqrev.number_openings", text=tr("Number the Ones without a Mark"), icon="SORTALPHA", translate=False)
        for ifc_class, title in (("IfcDoor", "Doors"), ("IfcWindow", "Windows")):
            rows, unsized = quantities.openings(tool.Ifc.get(), ifc_class)
            box = self.layout.box().column()
            box.label(text=tr(title), translate=False)
            self.row(box, [tr(t) for t in ("Mark", "Type", "Qty.", "Width", "Height", "Area", "Total Area")], widths, active=False)
            for name, width, height, mark, pieces in rows[:40]:
                area = width * height
                self.row(box, ((mark or "...", "arqrev.set_mark", {"number": pieces[0]}),
                               (families.shorter(name, 32), "arqrev.select_pieces", {"numbers": ",".join(map(str, pieces))}), str(len(pieces)),
                               number(width), number(height), number(area), number(area * len(pieces)) + " m²"), widths)
            self.row(box, ("", tr("Total"), str(sum(len(r[4]) for r in rows)), "", "", "", number(sum(r[1] * r[2] * len(r[4]) for r in rows)) + " m²"), widths)
            if unsized:
                box.label(text=tr("Not counted, because they have no width and height: {}").format(unsized), icon="INFO", translate=False)

    def rooms(self, tool):
        widths = 11, 7, 5, 5, 5
        box, total = self.layout.box().column(), 0
        self.row(box, [tr(t) for t in ("Room", "Level", "Area", "Perimeter", "Volume")], widths, active=False)
        storeys = views.Storeys(tool)
        for key, rooms in views.rooms_by_storey(tool).items():
            for room in rooms:
                values = quantities.quantities_of(room)
                total += values.get("Area", 0)
                self.row(box, (views.label(room), views.label(storeys.entities[key]) if key in storeys.entities else "-",
                               *(in_words(c, values[c]) if c in values else "-" for c in ("Area", "Perimeter", "Volume"))), widths)
        self.row(box, (tr("Total"), "", in_words("Area", total), "", ""), widths)

    def pieces(self, tool):
        widths, words = (10, 17, 5), self.search.lower().split()
        self.layout.prop(self, "search", text="", icon="VIEWZOOM", placeholder=tr("Search families"))
        rows = [(text, name, pieces) for text, _, kind in families.groups(tool) for _, name, pieces in kind
                if pieces and all(w in f"{text} {name}".lower() for w in words)]
        box = self.layout.box().column()
        self.row(box, [tr(t) for t in ("Category", "Type", "Qty.")], widths, active=False)
        for text, name, pieces in rows[:MOST]:
            self.row(box, (text, (families.shorter(name, 46), "arqrev.select_pieces", {"numbers": ",".join(map(str, pieces))}), str(len(pieces))), widths)
        self.row(box, (tr("Total"), "", str(sum(len(r[2]) for r in rows))), widths)
        if len(rows) > MOST:
            box.label(text=tr("There are more: use the search"), icon="INFO", translate=False)


CLASSES = (ARQREV_OT_select_pieces, ARQREV_OT_schedule)
