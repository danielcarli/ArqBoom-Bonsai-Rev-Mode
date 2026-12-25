# SPDX-License-Identifier: GPL-3.0-or-later
"""Damages an IFC file on purpose, to test the add-on. Usage: make_hostile.py IN.ifc OUT.ifc"""
import sys

import ifcopenshell
import ifcopenshell.api as api

source, out = sys.argv[-2:]
f = ifcopenshell.open(source)
new = lambda c, **k: f.create_entity(c, GlobalId=ifcopenshell.guid.new(), **k)
storeys, walls, rooms = f.by_type("IfcBuildingStorey"), f.by_type("IfcWall"), f.by_type("IfcSpace")
storeys[0].Name = '=HYPERLINK("http://example.invalid","x")'
storeys[1].Name = None
storeys[1].Elevation = None
walls[0].Name = "@SUM(1+1)*cmd|' /C calc'!A0\n\t\"; import os #"
walls[1].Name = "A" * 100_000
walls[2].Name = "\u202e\u0000\u0007{0.__class__} %s %n \\ ../../etc/passwd é 漢字 🙂"
rooms[0].LongName = "-1+1"
rooms[1].Name = rooms[1].LongName = None
# no container, no geometry, impossible sizes
api.run("spatial.unassign_container", f, products=[walls[4]])
new("IfcDoor", Name="No size")
new("IfcDoor", Name="Negative", OverallWidth=-900.0, OverallHeight=2100.0)
new("IfcDoor", Name="Endless", OverallWidth=1e300, OverallHeight=1e300)
new("IfcWindow", Name="Zero", OverallWidth=0.0, OverallHeight=0.0)
new("IfcStairFlight")
new("IfcFurnitureType", Name=None)
f.write(out)
