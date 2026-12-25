# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""Isometric view of a room in the Rev Mode tab, drawn by the ArqBoom Bonsai 3D Floor Viewer when it is installed.

The Floor Viewer reads what to show from properties of the tab. Ours gets them only while the view is built, so that the
Floor Viewer does not take it for one of its own floor tabs. The filled cuts belong to the tab itself and stay.
"""
import sys

import bpy

NEEDED = ("KEY", "ROOM", "CORNER", "Storeys", "storey_of", "find_room", "build_view", "cutaway")
LOOK = "arqboom_look"             # custom property where the Floor Viewer keeps the usual look of the tab
TURN = "arqboom_rev_corner"       # custom property of our workspace: corner the room is seen from


def viewer():
    """The Floor Viewer's module, or None when it is not installed, is turned off or has no isometric view."""
    name = next((n for n in bpy.context.preferences.addons.keys() if n.endswith(".arqboom_floor_viewer")), None)
    module = sys.modules.get(name) if name else None
    return module if module and all(hasattr(module, n) for n in NEEDED) else None


def build(window, tool, guid, corner=None):
    """Show the room in the current tab. The Floor Viewer chooses the corner when there is none. Returns False if it cannot."""
    floor_viewer = viewer()
    room = floor_viewer.find_room(tool, guid) if floor_viewer else None
    storey = floor_viewer.storey_of(room) if room else None
    if storey is None:
        return False
    workspace = window.workspace
    workspace[floor_viewer.KEY], workspace[floor_viewer.ROOM] = storey.GlobalId, guid
    workspace[floor_viewer.CORNER] = -1 if corner is None else corner
    try:
        if not floor_viewer.build_view(window, floor_viewer.Storeys(tool)):
            return False
        workspace[TURN] = workspace[floor_viewer.CORNER]
        return True
    except Exception as error:                    # another version of the Floor Viewer may work in another way
        print("ArqBoom Rev Mode:", error)
        return False
    finally:
        for name in (floor_viewer.KEY, floor_viewer.ROOM, floor_viewer.CORNER):
            if name in workspace:
                del workspace[name]


def close(workspace, space):
    """Give the viewport back the look that it had before the isometric view."""
    if TURN not in workspace:
        return
    del workspace[TURN]
    floor_viewer = viewer()
    if floor_viewer:
        floor_viewer.cutaway.close(workspace, space)
        return
    from .tab import style_viewport               # the Floor Viewer was turned off in the meantime

    if LOOK in workspace:
        del workspace[LOOK]
    space.region_3d.use_clip_planes = False
    style_viewport(space)
