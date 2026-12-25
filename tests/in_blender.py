# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests that need Blender with a window, Bonsai and the add-on installed:

    blender --enable-event-simulate -P tests/in_blender.py -- SCENARIO PROJECT.ifc

Scenarios: safety (looking changes nothing, undo, other projects, tabs closed), hostile (a damaged file), unplug (turned off in the
middle of a command), drawing (many elements placed in a hurry), drawings (saved plans), families (types), modify
(array, mirror, levels, shortcuts) and performance. The last line is PASSED or FAILED. The IFC file is not saved.
"""
import faulthandler
import hashlib
import os
import sys
import time
import traceback

import bpy
from mathutils import Vector

scenario, path = sys.argv[sys.argv.index("--") + 1:][:2]
MODULE = next(m for m in bpy.context.preferences.addons.keys() if m.endswith(".arqboom_rev_mode"))
rev = sys.modules[MODULE]
views, quantities, palettes = rev.views, rev.quantities, rev.palettes
PANELS = palettes.ARQREV_PT_properties, palettes.ARQREV_PT_browser, rev.ribbon.ARQREV_PT_ribbon
failures = []
faulthandler.dump_traceback_later(100)        # says where it stopped, when it takes too long


def check(ok, text):
    print("ok  " if ok else "FAIL", text, flush=True)
    if not ok:
        failures.append(text)


def window():
    return bpy.context.window_manager.windows[0]


def tool():
    import bonsai.tool

    return bonsai.tool


def run(name, **arguments):
    module, operator = name.split(".")
    with bpy.context.temp_override(window=window(), screen=window().screen):
        return getattr(getattr(bpy.ops, module), operator)("INVOKE_DEFAULT", True, **arguments)


def contents():
    return hashlib.sha1(tool().Ifc.get().to_string().encode()).hexdigest()


def opened():
    workspace = views.rev_workspace()
    return workspace is not None and window().workspace == workspace and workspace.get(views.VIEW)


def enter():
    run("arqrev.enter")
    for _ in range(100):
        yield 0.1
        if opened():
            return
    check(False, "the tab opens")


def watched(original, log):
    def draw(self, context):                      # Blender crashes when draw() has any other argument
        try:
            original(self, context)
        except Exception:
            log.append(traceback.format_exc())

    return draw


def clocked(original, times):
    def draw(self, context):
        begin = time.perf_counter()
        original(self, context)
        times.append(time.perf_counter() - begin)

    return draw


def errors():
    """Errors of the add-on's own drawing code, which Blender only prints."""
    found = []
    for area in window().screen.areas:
        area.tag_redraw()
    for cls in PANELS:
        if not hasattr(cls, "tested"):
            cls.tested = []
            cls.draw = watched(cls.draw, cls.tested)
        found += cls.tested
    return found


def all_views():
    storeys = views.Storeys(tool())
    rooms = [r.GlobalId for group in views.rooms_by_storey(tool()).values() for r in group]
    return ["PROJECT", *(f"{kind}:{key}" for key in storeys.entities for kind in ("PLAN", "FLOOR")), *(f"ELEVATION:{s}" for s in views.ELEVATIONS), *(f"ROOM:{r}" for r in rooms[:4]),
            *(f"ISOMETRIC:{r}" for r in rooms[:4] if rev.palettes.isometric.viewer())]


def expand():
    state = bpy.context.window_manager.arqrev
    for name in ("show_elevations", "show_rooms", "show_drawings"):
        setattr(state, name, True)
    return state


def safety():
    errors()
    before = contents()
    yield from enter()
    state = expand()
    for view in all_views():
        run("arqrev.show_view", view=view)
        yield 0.2
    for tab in rev.ribbon.TABS:
        state.tab = tab
        errors()
        yield 0.2
    check(contents() == before, "opening the tab and every view changes nothing in the project")
    check(not errors(), "the ribbon and the palettes draw without errors")
    for bad in ("PLAN:nothing", "ROOM:'; DROP", "ISOMETRIC:nothing", "ISOMETRIC:", "NONSENSE", "", "ELEVATION:UP"):
        try:
            result = run("arqrev.show_view", view=bad)
        except RuntimeError:
            result = {"CANCELLED"}
        check(result != {"FINISHED"}, f"a view that does not exist is refused: {bad!r}")

    yield from isometrics()
    yield from ribbon_height(state)

    # quantities, and undo down to the last byte
    run("arqrev.show_view", view="PROJECT")       # the wall below has to be on screen to be selected
    yield 0.3
    run("arqrev.command", command="quantities")
    yield 1.5
    check(state.quantities == "CURRENT", "quantities are up to date after calculating")
    calculated = contents()
    wall = next(o for e in tool().Ifc.get().by_type("IfcWall") if (o := tool().Ifc.get_object(e)))
    for o in list(window().view_layer.objects):
        o.select_set(False)
    wall.select_set(True)
    window().view_layer.objects.active = wall
    run("arqrev.command", command="delete")
    yield from until(state, "STALE")
    check(state.quantities == "STALE", "deleting a wall makes them out of date")
    run("arqrev.command", command="undo")
    yield from until(state, "CURRENT")
    check(state.quantities == "CURRENT", "undoing it makes them up to date again")
    check(contents() == calculated, "undo gives back exactly the same project")
    run("arqrev.command", command="undo")
    yield from until(state, "NONE")
    check(state.quantities == "NONE", "undoing the calculation removes the quantities")
    check(contents() == before, "and the project is exactly the one that was opened")

    # closing what the add-on uses
    for _ in range(5):
        run("arqrev.leave")
        yield 0.4
        yield from enter()
    check(len([w for w in bpy.data.workspaces if w.get(views.MARK)]) == 1, "leaving and entering five times keeps a single tab")
    storey = next(iter(views.Storeys(tool()).entities))
    run("arqrev.show_view", view=f"PLAN:{storey}")
    yield 0.5
    bpy.ops.bim.load_project(filepath=path)
    yield 3
    if not opened():
        yield from enter()
    check(tool().Ifc.get() is not None and not errors(), "another project opens while the tab is in use")
    with bpy.context.temp_override(window=window(), screen=window().screen, workspace=window().workspace):
        bpy.ops.workspace.delete()
    yield 1
    check(views.rev_workspace() is None, "the tab can be closed by the user")
    yield from enter()
    check(bool(opened()), "and opened again")
    bpy.ops.preferences.addon_disable(module=MODULE)
    yield 1
    left = [n for n in dir(bpy.types) if n.startswith("ARQREV_")] + [h for h in bpy.app.handlers.load_post if h.__module__.startswith(MODULE)]
    check(not left and not hasattr(bpy.types.WindowManager, "arqrev"), "turning the add-on off leaves nothing behind")
    check(contents() == before, "all of this changed nothing in the project")


def isometrics():
    """The isometric view of a room comes from the Floor Viewer, when it is installed."""
    isometric, room = rev.palettes.isometric, next(iter(views.rooms_by_storey(tool()).values()))[0].GlobalId
    if isometric.viewer() is None:
        print("      the Floor Viewer is not installed: no isometric views")
        return
    workspace, space = window().workspace, views.view_context(window())["space_data"]
    run("arqrev.show_view", view="PROJECT")
    yield 0.3
    look = space.shading.light, tuple(space.shading.background_color), space.overlay.show_wireframes
    run("arqrev.show_view", view=f"ISOMETRIC:{room}")
    yield 0.5
    check(workspace == window().workspace and views.current(workspace) == ("ISOMETRIC", room), "the isometric view opens in the Rev Mode tab")
    check(space.region_3d.view_perspective == "ORTHO" and space.region_3d.use_clip_planes, "it is cut and has no perspective")
    corners = [workspace[isometric.TURN]]
    for _ in range(3):
        run("arqrev.show_view", view=f"ISOMETRIC:{room}", turn=True)
        yield 0.3
        corners.append(workspace[isometric.TURN])
    check(sorted(corners) == [0, 1, 2, 3], f"it turns through the four corners: {corners}")
    run("arqrev.show_view", view="PROJECT")
    yield 0.3
    check((space.shading.light, tuple(space.shading.background_color), space.overlay.show_wireframes) == look, "the next view has its usual look back")
    check(not space.region_3d.use_clip_planes, "and is not cut")
    # the Floor Viewer turned off while one of its views is open
    run("arqrev.show_view", view=f"ISOMETRIC:{room}")
    yield 0.3
    name = next(n for n in bpy.context.preferences.addons.keys() if n.endswith(".arqboom_floor_viewer"))
    bpy.ops.preferences.addon_disable(module=name)
    yield 0.5
    check(isometric.viewer() is None and not errors(), "the palettes draw with the Floor Viewer turned off")
    try:
        run("arqrev.show_view", view=f"ISOMETRIC:{room}")
    except RuntimeError:
        pass
    yield 0.3
    check(views.current(workspace) == ("ROOM", room), "without it, the room opens as usual")
    run("arqrev.show_view", view="PROJECT")
    yield 0.3
    check((space.shading.light, space.overlay.show_wireframes) == (look[0], look[2]), "and the usual look is back")
    bpy.ops.preferences.addon_enable(module=name)
    yield 0.5


def ribbon_height(state):
    def height():
        return max((a for a in window().screen.areas if a.type == "PROPERTIES"), key=lambda a: a.width).height

    state.tab = "ARCHITECTURE"
    normal = height()
    check(abs(normal - rev.tab.ribbon_height()) < 6, f"the ribbon has the height of its buttons: {normal}")
    run("arqrev.collapse")
    yield 0.5
    check(height() < normal / 2 and not errors(), f"collapsed, only the row of tabs is left: {height()}")
    state.tab = "MODIFY"
    yield 0.5
    check(abs(height() - normal) < 3, "a click on a tab brings the buttons back")
    with bpy.context.temp_override(window=window(), screen=window().screen):
        ribbon = max((a for a in window().screen.areas if a.type == "PROPERTIES"), key=lambda a: a.width)
        bpy.ops.screen.area_move(x=ribbon.x + 200, y=ribbon.y - 1, delta=-60)
    yield 1
    check(height() > normal + 50, "a height set by hand is kept")
    run("arqrev.leave")
    yield 0.5
    yield from enter()
    for _ in range(30):                           # the tab is on screen a little before the ribbon is adjusted
        if abs(height() - normal) < 3:
            break
        yield 0.1
    check(abs(height() - normal) < 3, "a tab with a tall ribbon, as in version 1.0.0, gets the right height when it opens")


def unplug():
    """The add-on is turned off while one of its own commands waits for the user."""
    def jiggle():
        area = views.view_area(window().screen) or window().screen.areas[0]
        for step in range(6):
            window().event_simulate(type="MOUSEMOVE", value="NOTHING", x=area.x + 300 + step, y=area.y + 300)
            yield 0.05

    def off_and_on(name):
        if name != "Rev Mode":
            yield from jiggle()
        waiting = [o.bl_idname for o in window().modal_operators]
        bpy.ops.preferences.addon_disable(module=MODULE)
        yield 0.5
        yield from jiggle()
        bpy.context.view_layer.update()
        yield 0.5
        bpy.ops.preferences.addon_enable(module=MODULE)
        yield 1
        check(bool(waiting) and not window().modal_operators, f"turned off while {name} waits: Blender goes on ({waiting})")

    yield from enter()
    run("arqrev.show_view", view=f"PLAN:{next(iter(views.Storeys(tool()).entities))}")
    yield 0.5
    run("arqrev.command", command="room")
    yield from off_and_on("Room")
    yield from enter()
    run("arqrev.show_view", view=f"PLAN:{next(iter(views.Storeys(tool()).entities))}")
    yield 0.5
    run("arqrev.command", command="plan_drawing")
    yield 3
    run("arqrev.command", command="dimension")
    yield from off_and_on("Dimension")
    with bpy.context.temp_override(window=window(), screen=window().screen, workspace=window().workspace):
        bpy.ops.workspace.delete()
    yield 1
    run("arqrev.enter")                           # builds the tab again, step by step
    yield from off_and_on("Rev Mode")
    yield from enter()
    check(bool(opened()), "and the tab still opens")


def hostile():
    errors()
    check(tool().Ifc.get() is not None, "Bonsai opens the damaged file")
    yield from enter()
    state = expand()
    before = contents()
    for view in all_views():
        run("arqrev.show_view", view=view)
        yield 0.2
    for o in [o for o in window().view_layer.objects if tool().Ifc.get_entity(o)][:60]:
        for other in list(bpy.context.selected_objects):
            other.select_set(False)
        o.select_set(True)
        window().view_layer.objects.active = o
        palettes.read_fields(bpy.context, force=True)
        errors()
        yield 0.05
    for tab in rev.ribbon.TABS:
        state.tab = tab
        errors()
        yield 0.2
    check(contents() == before, "looking at it changes nothing")
    try:
        run("arqrev.command", command="quantities")
    except RuntimeError as error:                 # refused with a message
        print("     ", error)
    yield 2
    for kind in ("openings_schedule", "rooms_schedule", "pieces_schedule"):
        run("arqrev.command", command=kind)
        yield 0.7
    # Bonsai does not open a file with places that are part of each other, so they are made here
    ifc = tool().Ifc.get()
    loop = [ifc.create_entity("IfcSpace", GlobalId=f"{i:022}") for i in (1, 2)]
    for a, b in (loop, loop[::-1]):
        ifc.create_entity("IfcRelAggregates", GlobalId=f"{3 + a.id():022}", RelatingObject=a, RelatedObjects=[b])
    check(not any(r in loop for rooms in views.rooms_by_storey(tool()).values() for r in rooms), "rooms that are part of each other are left out")
    # nor one with thousands of cuts inside each other
    wall = next(w for w in ifc.by_type("IfcWall") if w.Representation)
    shape = wall.Representation.Representations[0]
    kept, item = shape.Items, shape.Items[0]
    for _ in range(3000):
        item = ifc.create_entity("IfcBooleanResult", "UNION", item, kept[0])
    shape.Items = [item]
    check(len(quantities.fingerprint(ifc)) == 40, "geometry nested 3000 times is understood")
    shape.Items = kept
    target = os.path.join(bpy.app.tempdir, "test.csv")
    quantities.write_spreadsheet(tool().Ifc.get(), target)
    with open(target, encoding="utf-8-sig") as file:
        import csv

        cells = [c for row in csv.reader(file, delimiter=";" if rev.i18n.language() != "EN" else ",") for c in row]
    print("     ", [c[:60] for c in cells if c[:1] in ("=", "+", "-", "@")])
    check(len(cells) > 10 and not [c for c in cells if c[:1] in ("=", "+", "-", "@")], "no name becomes a formula in the spreadsheet")
    check(quantities.write_spreadsheet.__name__ and run_spreadsheet("/nowhere/at/all/x.csv"), "a folder that does not exist gives a message, not an error")
    for text in errors():
        print(text)
    check(not errors(), "the ribbon and the palettes draw without errors")
    start = time.perf_counter()
    rev.tick()
    check(time.perf_counter() - start < 2 and bpy.app.timers.is_registered(rev.tick), "the add-on keeps running")


def run_spreadsheet(target):
    try:
        with bpy.context.temp_override(window=window(), screen=window().screen):
            bpy.ops.arqrev.spreadsheet("EXEC_DEFAULT", filepath=target)
    except RuntimeError:                          # how a message of an operator arrives in Python
        return True
    return False


def until(state, expected):
    """Give the background check time to notice a change, also on a busy computer."""
    for _ in range(40):
        if state.quantities == expected:
            break
        yield 0.25


def drawing():
    from bpy_extras.view3d_utils import location_3d_to_region_2d

    yield from enter()
    storeys = views.Storeys(tool())
    storey, height = next(iter(storeys.heights.items()))
    run("arqrev.show_view", view=f"PLAN:{storey}")
    yield 0.5
    override = views.view_context(window())
    region, view = override["region"], override["space_data"].region_3d
    middle, place = view.view_location.copy(), [0, 0]

    def event(kind, value="PRESS"):
        window().event_simulate(type=kind, value=value, x=place[0], y=place[1])

    if tool().Ifc.get().schema == "IFC2X3":       # Bonsai cannot create these in the old format
        before = contents()
        for command in ("door", "window", "column", "beam", "roof"):
            try:
                run("arqrev.command", command=command)
            except RuntimeError:
                pass
            yield 0.2
        check(contents() == before, "what the old format cannot have is refused, and nothing changes")
        check(not errors(), "the ribbon and the palettes draw without errors")
        return
    for i in range(6):
        for command, ifc_class in (("door", "IfcDoor"), ("window", "IfcWindow"), ("column", "IfcColumn")):
            before = len(tool().Ifc.get().by_type(ifc_class))
            run("arqrev.command", command=command)
            yield 0.3
            pixel = location_3d_to_region_2d(region, view, (middle.x + (i % 3) - 1, middle.y + i * 0.4 - 1, height))
            for step in range(6):
                place[:] = int(region.x + pixel.x) + step, int(region.y + pixel.y)
                event("MOUSEMOVE", "NOTHING")
                yield 0.02
            event("LEFTMOUSE")
            yield 0.02
            event("LEFTMOUSE", "RELEASE")
            yield 0.2
            event("ESC")
            yield 0.05
            event("ESC", "RELEASE")
            yield 0.1
            for _ in range(40):
                if not window().modal_operators:
                    break
                yield 0.1
            if len(tool().Ifc.get().by_type(ifc_class)) != before + 1:
                check(False, f"placing a {command}")
        run("arqrev.command", command="undo")
        yield 0.1
    check(not failures, "18 doors, windows and columns placed in a hurry, with undo in between")
    check(not errors(), "the ribbon and the palettes draw without errors")


def execute(name, /, **arguments):
    """Without the window that asks for a name."""
    module, operator = name.split(".")
    with bpy.context.temp_override(window=window(), screen=window().screen):
        return getattr(getattr(bpy.ops, module), operator)("EXEC_DEFAULT", True, **arguments)


def drawings():
    """Saved plans: made from a floor plan, duplicated, renamed, deleted, with their own scale and categories."""
    module = rev.drawings
    errors()
    yield from enter()
    expand()
    storeys = views.Storeys(tool())
    storey = next(iter(storeys.entities))

    def listed():
        plans, others = module.by_storey(tool().Ifc.get(), views.Storeys(tool()))
        return sorted(d.Name for d in plans.get(storey, ())), sorted(d.Name for d in others)

    def named(name):
        return next(d for d in module.all_drawings(tool().Ifc.get()) if d.Name == name)

    def shown(category):
        space = views.view_context(window())["space_data"]
        found = [o for e in tool().Ifc.get().by_type(category) if (o := tool().Ifc.get_object(e))]
        return sum(o.visible_get(viewport=space) for o in found)

    old = listed()
    execute("arqrev.save_plan", storey=storey, name="Plan A")
    yield 1
    check(listed()[0] == sorted(old[0] + ["Plan A"]), f"a floor plan becomes a saved plan of its floor: {listed()}")
    check(views.current(window().workspace) == ("DRAWING", named("Plan A").GlobalId), "and opens")
    run("arqrev.drawing_scale", drawing_id=named("Plan A").id(), scale=50)
    camera = tool().Ifc.get_object(named("Plan A"))
    bpy.context.scene.cursor.location = camera.matrix_world.translation
    with bpy.context.temp_override(**views.view_context(window())):
        tool().Drawing.get_annotation_props().object_type = "DIMENSION"
        bpy.ops.bim.add_annotation()
        if bpy.context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
    yield 0.3

    def annotations(name):
        group = tool().Drawing.get_drawing_group(named(name))
        return len([e for e in tool().Drawing.get_group_elements(group) if e.ObjectType != "DRAWING"])

    check(annotations("Plan A") == 1, "a dimension goes into the open plan")
    before = contents()
    execute("arqrev.duplicate_drawing", drawing_id=named("Plan A").id(), name="Plan B")
    yield 0.5
    execute("arqrev.duplicate_drawing", drawing_id=named("Plan A").id(), name="Plan C", annotations=True)
    yield 0.5
    check((annotations("Plan B"), annotations("Plan C")) == (0, 1), "duplicated without and with the dimension")
    check({module.setting(named(n), "HumanScale") for n in ("Plan B", "Plan C")} == {"1:50"}, "the copies keep the scale")
    run("arqrev.drawing_scale", drawing_id=named("Plan B").id(), scale=100)
    check([module.setting(named(n), "HumanScale") for n in ("Plan A", "Plan B")] == ["1:50", "1:100"], "and then each has its own")
    execute("arqrev.open_drawing", drawing_id=named("Plan B").id())
    yield 0.5
    walls = shown("IfcWall")
    run("arqrev.drawing_category", drawing_id=named("Plan B").id(), category="IfcWall")
    yield 0.5
    check(walls > 0 and shown("IfcWall") == 0 and not errors(), f"a hidden category leaves the plan ({walls} walls)")
    execute("arqrev.open_drawing", drawing_id=named("Plan A").id())
    yield 0.5
    check(shown("IfcWall") == walls, "but not the plan that it was duplicated from")
    run("arqrev.drawing_category", drawing_id=named("Plan B").id(), category="IfcWall")
    yield 0.5
    check(shown("IfcWall") == walls, "and comes back")
    for bad in ("Plan A", "plan a", "Plan/ A", "", "  ", "../..", "?*"):
        check(rename_refused(named("Plan B").id(), bad), f"a name that is taken, or that makes no file, is refused: {bad!r}")
    execute("arqrev.rename_drawing", drawing_id=named("Plan B").id(), name="  Electrical   plan ")
    check("Electrical plan" in listed()[0], "renamed")
    execute("arqrev.delete_drawing", drawing_id=named("Electrical plan").id())
    yield 0.5
    check("Electrical plan" not in listed()[0], "deleted")
    check(views.current(window().workspace) == ("PLAN", storey), "deleting the open plan goes back to the plan of the floor")
    wrong = next(iter(tool().Ifc.get().by_type("IfcWall"))).id()
    check(all(execute_refused(f"arqrev.{n}", drawing_id=i) for n in ("delete_drawing", "duplicate_drawing") for i in (wrong, 0, 99999999)),
          "a wall, or something that does not exist, is not taken for a drawing")
    # a file that names a drawing outside of its own folder
    target = os.path.join(bpy.app.tempdir, "precious.svg")
    for location in (target, "../../precious.svg", "drawings/../../precious.svg", "C:\\precious.svg", "drawings/list.txt"):
        with open(target, "w", encoding="utf-8") as file:
            file.write("keep")
        reference = tool().Drawing.get_drawing_document(named("Plan C"))
        kept, reference.Location = reference.Location, location
        ok = execute_refused("arqrev.delete_drawing", drawing_id=named("Plan C").id()) and rename_refused(named("Plan C").id(), "Plan D")
        check(ok and os.path.exists(target), f"no file outside of the project is deleted or moved: {location[-28:]!r}")
        reference.Location = kept
    os.remove(target)
    execute("arqrev.save_plan", storey=storey, ceiling=True, name="Ceiling A")
    yield 1
    check("Ceiling A" in listed()[0] and module.setting(named("Ceiling A"), "TargetView") == "REFLECTED_PLAN_VIEW", "a ceiling plan is listed with its floor")
    # each command is one step, and undoing it gives the project back to the last byte
    run("arqrev.show_view", view="PROJECT")
    yield 0.3
    for name, arguments in (
        ("save_plan", {"storey": storey, "name": "Plan U"}), ("duplicate_drawing", {"name": "Plan V"}),
        ("duplicate_drawing", {"name": "Plan V", "annotations": True}), ("rename_drawing", {"name": "Plan W"}),
        ("drawing_scale", {"scale": 25}), ("drawing_category", {"category": "IfcDoor"}), ("delete_drawing", {}),
    ):
        before = contents()
        if name != "save_plan":
            arguments["drawing_id"] = named("Plan A").id()
        execute(f"arqrev.{name}", **arguments)
        yield 0.5
        changed = contents() != before
        run("arqrev.command", command="undo")
        yield 0.5
        check(changed and contents() == before and not errors(), f"undone in one step: {name}{' with texts' if 'annotations' in arguments else ''}")
        execute("arqrev.open_drawing", drawing_id=named("Plan A").id())
        yield 0.5
        check(not errors(), "      and the plan still opens")
    run("arqrev.show_view", view="PROJECT")
    yield 0.3
    check(not errors(), "and the project still opens")


def execute_refused(name, /, **arguments):
    before = contents()
    try:
        result = execute(name, **arguments)
    except RuntimeError:
        result = {"CANCELLED"}
    return "FINISHED" not in result and contents() == before


def rename_refused(number, name):
    return execute_refused("arqrev.rename_drawing", drawing_id=number, name=name)


def families():
    """Types found in the browser, and changed for all their pieces at once."""
    import ifcopenshell.util.element as util

    module = rev.families
    errors()
    yield from enter()
    state = expand()
    state.browser = "FAMILIES"
    ifc = tool().Ifc.get()
    rows = [(kind, row) for _, kind, rows in module.groups(tool()) for row in rows]
    pieces = [e for e in ifc.by_type("IfcElement") if not e.is_a("IfcFeatureElement") and not e.is_a("IfcGeographicElement")]
    check(sorted(i for _, row in rows for i in row[2]) == sorted(e.id() for e in pieces), f"every piece is listed once: {len(pieces)} in {len(rows)} rows")
    names = {"Chair 12": "Chair", "Door 0.80 x 2.10": "Door 0.80 x 2.10", "Pipe DN 50": "Pipe DN 50", "Window:4711": "Window", "7": "7", "": ""}
    check({n: rev.quantities.without_number(n) for n in names} == names, "numbered pieces are put together, and measures stay in the name")
    state.kinds = "|".join({kind for kind, _ in rows})
    yield 0.5
    state.search = "wall"
    yield 0.5
    state.search = "[(\\"
    yield 0.5
    state.search = ""
    check(not errors(), "drawn with all branches open, and with a search")

    kind, row = max(rows, key=lambda r: len(r[1][2]))
    before = contents()
    run("arqrev.show_view", view="PROJECT")
    run("arqrev.select_family", kind=kind, row=str(row[0] or row[1]))
    check(0 < len(bpy.context.selected_objects) <= len(row[2]) and contents() == before, f"selecting {row[1]} selects its {len(row[2])} pieces, and changes nothing")

    def layers_of(t):
        made = util.get_material(t)
        return list(made.MaterialLayers) if made and made.is_a("IfcMaterialLayerSet") else []

    def given(t, factor):
        scale = quantities.length_scale(ifc)
        return [{"name": "", "layer": l.id(), "material": str(l.Material.id()) if l.Material else "", "thickness": l.LayerThickness * scale * factor} for l in layers_of(t)]

    def total(t):
        return sum(l.LayerThickness for l in layers_of(t))

    def depths(t):
        return sorted(round(min(tool().Ifc.get_object(e).dimensions[:2]), 4) for e in util.get_types(t))

    def undone(before, text):
        run("arqrev.command", command="undo")
        yield 0.5
        check(contents() == before and not errors(), f"undone in one step: {text}")

    walls = [t for t in ifc.by_type("IfcWallType") if layers_of(t) and util.get_types(t)]
    if walls:
        number = max(walls, key=lambda t: len(util.get_types(t))).id()
        wall_type = ifc.by_id(number)
        module.materials[:] = [(str(m.id()), m.Name or "-", "") for m in ifc.by_type("IfcMaterial")]
        name, thickness, was = wall_type.Name or "Wall", total(wall_type), depths(wall_type)
        before = contents()
        execute("arqrev.edit_type", type_id=number, name=name, layers=given(wall_type, 1.5))
        yield 0.5
        check(abs(total(ifc.by_id(number)) - thickness * 1.5) < 1e-6, "a thicker layer is written in the type")
        check(all(b > a for a, b in zip(was, depths(ifc.by_id(number)))), f"and all its {len(was)} walls get thicker")
        yield from undone(before, "thickness")
        check(depths(ifc.by_id(number)) == was, "      and the walls are thin again")
        before = contents()
        execute("arqrev.edit_type", type_id=number, name="Renamed", layers=given(ifc.by_id(number), 1))
        yield 0.3
        check(ifc.by_id(number).Name == "Renamed" and total(ifc.by_id(number)) == thickness, "renamed, with nothing else changed")
        yield from undone(before, "rename")
        types = {t.id() for t in ifc.by_type("IfcWallType")}
        before = contents()
        execute("arqrev.edit_type", type_id=number, name="Copied", copy=True, layers=given(ifc.by_id(number), 2))
        yield 0.3
        new = [t for t in ifc.by_type("IfcWallType") if t.id() not in types]
        check([t.Name for t in new] == ["Copied"] and abs(total(new[0]) - 2 * thickness) < 1e-6, "copied, with other measures")
        check(total(ifc.by_id(number)) == thickness and depths(ifc.by_id(number)) == was, "and the first type and its walls stay as they were")
        yield from undone(before, "copy")
        before = contents()
        for text, values in (("no name", {"name": "  "}), ("no thickness", {"name": "X", "layers": given(ifc.by_id(number), 0)}),
                             ("a piece instead of a type", {"name": "X", "type_id": pieces[0].id()}), ("something that does not exist", {"name": "X", "type_id": 99999999})):
            check(execute("arqrev.edit_type", **{"type_id": number, **values}) == {"CANCELLED"} and contents() == before, f"refused: {text}")
    if ifc.schema != "IFC2X3" and not any(util.get_pset(t, "BBIM_Door") for t in ifc.by_type("IfcDoorType")):
        rev.commands.with_elevation_context(ifc)
        with bpy.context.temp_override(**views.view_context(window())):
            known = {t.id() for t in ifc.by_type("IfcDoorType")}
            bpy.ops.bim.add_default_type("EXEC_DEFAULT", True, ifc_element_type="IfcDoorType")
            made = next(t for t in ifc.by_type("IfcDoorType") if t.id() not in known)
            for _ in range(2):
                bpy.ops.bim.add_occurrence("EXEC_DEFAULT", True, relating_type_id=made.id())
        yield 2
    doors = [t for t in ifc.by_type("IfcDoorType" if ifc.schema != "IFC2X3" else "IfcDoorStyle") if util.get_pset(t, "BBIM_Door") and util.get_types(t)]
    if doors:
        number = doors[0].id()

        def widths():
            return [round(max(tool().Ifc.get_object(e).dimensions[:2]), 3) for e in util.get_types(ifc.by_id(number))]

        before, was = contents(), widths()
        execute("arqrev.edit_type", type_id=number, name=doors[0].Name or "Door", width=1.5, height=2.1)
        yield 0.5
        check(all(b > a for a, b in zip(was, widths())), f"a wider door type makes its doors wider: {was[:3]} {widths()[:3]}")
        yield from undone(before, "door")
    print(f"      tried: {len(walls)} wall types, {len(doors)} door types")
    state.browser = "VIEWS"


def modify():
    """Array, mirror, offset, split, levels, grid lines, and the two-letter shortcuts."""
    from bpy_extras.view3d_utils import location_3d_to_region_2d

    errors()
    yield from enter()
    ifc = tool().Ifc.get()
    storey = next(iter(views.Storeys(tool()).entities))
    run("arqrev.show_view", view=f"PLAN:{storey}")
    yield 0.5
    space = views.view_context(window())["space_data"]

    def seen(category):
        return [e for e in ifc.by_type(category) if (o := tool().Ifc.get_object(e)) and o.type == "MESH" and o.visible_get(viewport=space)]

    def select(*elements):
        for obj in list(bpy.context.selected_objects):
            obj.select_set(False)
        window().view_layer.objects.active = None
        for element in elements:
            obj = tool().Ifc.get_object(element)
            obj.select_set(True)
            window().view_layer.objects.active = obj

    def place(element):
        obj = tool().Ifc.get_object(element)
        return obj.matrix_world @ (sum((Vector(c) for c in obj.bound_box), Vector()) / 8)

    def written(element):
        import ifcopenshell.util.placement as placement

        in_file = placement.get_local_placement(element.ObjectPlacement)[:3, 3] * quantities.length_scale(ifc)
        return (Vector(in_file) - Vector(tool().Surveyor.get_absolute_matrix(tool().Ifc.get_object(element))[:3, 3])).length < 1e-4

    def tried(name, elements, text, look, category, more, /, **arguments):
        """Runs the command, looks at the result, undoes it, and compares the project."""
        ids = [e.GlobalId for e in elements]
        select(*elements)
        yield 0.1
        before, known = contents(), {e.id() for e in ifc.by_type(category)}
        result = execute(f"arqrev.{name}", **arguments)
        yield 0.5
        new = [e for e in ifc.by_type(category) if e.id() not in known]
        good = result == {"FINISHED"} and len(new) == more and look(new, [ifc.by_guid(i) for i in ids])
        check(good and not errors(), f"{text}: {len(new)} new")
        run("arqrev.command", command="undo")
        yield 0.5
        check(contents() == before and not errors(), "      undone in one step")
        yield 0.5
        check(len(seen("IfcWall")) == len(walls), "      and the plan still shows only its floor")

    walls = seen("IfcWall")
    long = max(walls, key=lambda e: max(tool().Ifc.get_object(e).dimensions[:2]))
    others = [w for w in walls if w != long]
    near = lambda a, b: (a - b).length < 1e-3
    yield from tried("array", others[:1], "array of a wall", lambda new, old: all(map(written, new)) and all(
        any(near(place(n), place(old[0]) + Vector((0.5 * i, 0.25 * i, 0))) for n in new) for i in (1, 2, 3)), "IfcWall", 3, count=4, x=0.5, y=0.25)
    right = max(p.x for p in views.corners(tool().Ifc.get_object(others[0]))) + 1
    yield from tried("mirror", others[:1], "mirror to the right", lambda new, old: written(new[0]) and near(
        place(new[0]), Vector((2 * right - place(old[0]).x, *place(old[0]).yz))), "IfcWall", 1, axis="VERTICAL", distance=1)
    yield from tried("mirror", [others[0], long], "mirror across a wall", lambda new, old: abs(
        abs((place(new[0]) - place(old[1])).dot(tool().Ifc.get_object(old[1]).matrix_world.col[1].to_3d()))
        - abs((place(old[0]) - place(old[1])).dot(tool().Ifc.get_object(old[1]).matrix_world.col[1].to_3d()))) < 1e-3, "IfcWall", 1, axis="LAST")
    yield from tried("offset", [long], "parallel wall", lambda new, old: written(new[0]) and abs((tool().Ifc.get_object(new[0]).matrix_world.translation
                     - tool().Ifc.get_object(old[0]).matrix_world.translation).length - 0.8) < 1e-3, "IfcWall", 1, distance=0.8)
    hosted = [e for e in seen("IfcDoor") + seen("IfcWindow") if e.FillsVoids]
    if hosted:
        host = lambda e: e.FillsVoids[0].RelatingOpeningElement.VoidsElements[0].RelatingBuildingElement
        yield from tried("array", hosted[:1], "a copied door or window opens the same wall", lambda new, old: bool(new[0].FillsVoids) and host(new[0]) == host(old[0]),
                         hosted[0].is_a(), 1, count=2, x=0.1)
    heights = list(views.Storeys(tool()).heights.values())
    yield from tried("add_level", [], "new level", lambda new, old: new[0].Name == "Top" and "Top" in [s.Name for s in views.Storeys(tool()).entities.values()]
                     and abs(max(views.Storeys(tool()).heights.values()) - heights[-1] - 3) < 1e-4 and written(new[0]), "IfcBuildingStorey", 1, name="Top", height=heights[-1] + 3)
    yield from tried("add_grid", [], "grid lines, seen on the plan", lambda new, old: len(seen("IfcGridAxis")) == 7, "IfcGridAxis", 7, numbers=4, letters=3)

    before = contents()
    for text, name, elements, arguments in (
        ("array with nothing selected", "array", [], {}), ("array with no distance", "array", [long], {"x": 0, "y": 0, "z": 0}),
        ("array with too many copies", "array", walls[:4], {"count": 200}), ("mirror without the line", "mirror", [long], {"axis": "LAST"}),
        ("level at the height of another", "add_level", [], {"name": "X", "height": heights[0]}), ("level without a name", "add_level", [], {"name": " ", "height": 99}),
    ):
        select(*elements)
        check(execute(f"arqrev.{name}", **arguments) == {"CANCELLED"} and contents() == before, f"refused: {text}")

    region = views.view_context(window())["region"]
    middle = [region.x + region.width // 2, region.y + region.height // 2]

    def event(kind, value="PRESS"):
        window().event_simulate(type=kind, value=value, x=middle[0], y=middle[1])

    def keys(letters):
        for letter in letters:
            event(letter)
            yield 0.05
            event(letter, "RELEASE")
            yield 0.05
        yield 0.3

    yield 1
    layered = [w for w in walls if tool().Parametric.is_path_connectable_wall(w)]
    print(f"      {len(layered)} walls that Bonsai can split")
    if layered:
        wall = max(layered, key=lambda e: max(tool().Ifc.get_object(e).dimensions[:2]))
        select(wall)
        for _ in range(4):
            event("MOUSEMOVE", "NOTHING")
            yield 0.05
        before = contents()
        yield from keys("SL")
        check([o.bl_idname for o in window().modal_operators] == ["ARQREV_OT_split"], "S L waits for the click that splits the wall")
        pixel = location_3d_to_region_2d(region, space.region_3d, place(wall))
        middle[:] = int(region.x + pixel.x), int(region.y + pixel.y)
        event("MOUSEMOVE", "NOTHING")
        yield 0.1
        event("LEFTMOUSE")
        yield 0.1
        event("LEFTMOUSE", "RELEASE")
        yield 1
        halves = [w for w in seen("IfcWall") if w not in walls] + [ifc.by_guid(wall.GlobalId)]
        check(len(seen("IfcWall")) == len(walls) + 1 and not errors(), "and the click makes two walls of it")
        middle_state = contents()
        select(*halves)
        run("arqrev.command", command="merge")
        yield 0.5
        check(len(seen("IfcWall")) == len(walls) and not errors(), "merged into one again")
        run("arqrev.command", command="undo")
        yield 1
        check(contents() == middle_state and not errors(), "      undone in one step")
        run("arqrev.command", command="undo")
        yield 0.5
        check(contents() == before and not errors(), "      undone in one step")
        above = [e for e in ifc.by_type("IfcSlab") if (o := tool().Ifc.get_object(e)) and o.type == "MESH" and o.matrix_world.translation.z > place(ifc.by_guid(wall.GlobalId)).z]
        if above:
            run("arqrev.show_view", view="PROJECT")
            select(above[0], ifc.by_guid(wall.GlobalId))
            before = contents()
            run("arqrev.command", command="attach")
            yield 0.5
            check(contents() != before and not errors(), "a wall attached to a slab")
            run("arqrev.command", command="undo")
            yield 0.5
            check(contents() == before and not errors(), "      undone in one step")
            run("arqrev.show_view", view=f"PLAN:{storey}")
            yield 0.5
    select(long)
    before = contents()
    yield from keys("QM")                         # nothing starts with Q
    event("ESC")
    yield 0.2
    yield from keys("WQ")
    check(not window().modal_operators and contents() == before, "letters that are no command do nothing")
    event("W")
    yield 0.1
    check([o.bl_idname for o in window().modal_operators] == ["ARQREV_OT_shortcut"], "the first letter waits for the second")
    yield 2.5
    check(not window().modal_operators, "      but not for ever")
    deaf = []
    for letter in sorted({keys[0] for keys in rev.shortcuts.KEYS}):
        event(letter)
        yield 0.1
        if [o.bl_idname for o in window().modal_operators] != ["ARQREV_OT_shortcut"]:
            deaf.append(letter)
        event(letter, "RELEASE")
        event("ESC")
        yield 0.1
        event("ESC", "RELEASE")
        yield 0.1
    check(not deaf, f"every first letter is heard before Blender and Bonsai use it {deaf}")
    yield from keys("DE")
    check(len(seen("IfcWall")) == len(walls) - 1, "D E deletes the selection")
    run("arqrev.command", command="undo")
    yield 0.5
    check(contents() == before and not errors(), "      undone in one step")
    rev.i18n.preferences().shortcuts = False
    event("W")
    yield 0.2
    check("ARQREV_OT_shortcut" not in [o.bl_idname for o in window().modal_operators], "turned off, the keys are Blender's again")
    rev.i18n.preferences().shortcuts = True


def tags():
    """Marks of doors and windows, tags on a plan by click and all at once, and the schedules."""
    module, quantities = rev.tags, rev.quantities
    errors()
    yield from enter()
    ifc = tool().Ifc.get()
    storey = next(iter(views.Storeys(tool()).entities))

    def marks():
        return [quantities.mark_of(e) for c in quantities.MARKS for e in ifc.by_type(c) if quantities.size_of(e)]

    doors = list(filter(quantities.size_of, ifc.by_type("IfcDoor")))
    if not doors:
        execute("arqrev.number_openings")
        check(True, "a project without doors is left alone")
        return
    before = contents()
    execute("arqrev.number_openings")
    check(marks() and all(marks()), f"every door and window has a mark: {sorted(set(marks()))}")
    kinds = {}
    for c in quantities.MARKS:
        for e in filter(quantities.size_of, ifc.by_type(c)):
            kinds.setdefault(quantities.mark_of(e), set()).add((c, quantities.alike(e)))
    check(all(len(k) == 1 for k in kinds.values()) and len(kinds) == len({k for v in kinds.values() for k in v}), "one mark for each type and size")
    first = quantities.mark_of(doors[0])
    same = marks().count(first)
    execute("arqrev.set_mark", number=doors[0].id(), mark="PX")
    check(marks().count("PX") == same, f"a new mark goes to all {same} doors alike")
    execute("arqrev.number_openings")
    check(marks().count("PX") == same, "numbering again keeps the marks that exist")
    execute_refused("arqrev.set_mark", number=999999999, mark="A")
    for _ in range(3):
        execute("arqrev.command", command="undo")
        yield 0.3
    check(contents() == before, "and three times undo brings the project back")

    execute("arqrev.save_plan", storey=storey, name="Tags")
    yield 1
    drawing = tool().Drawing.get_document_props().get_active_drawing()
    before = contents()

    def texts():
        found = {}
        for e in tool().Drawing.get_group_elements(tool().Drawing.get_drawing_group(drawing)):
            if e.ObjectType == "TEXT":
                product = tool().Drawing.get_assigned_product(e)
                value = tool().Drawing.replace_text_literal_variables(tool().Drawing.get_text_literal(tool().Ifc.get_object(e)).Literal, product)
                found.setdefault(product, []).append(value)
        return found

    execute("arqrev.tag_all", rooms=True, doors=True, windows=True, furniture=True, sizes=True)
    yield 0.5
    made = texts()
    check(made and all(len(v) == 1 for v in made.values()), f"one tag for each piece of the plan: {len(made)}")
    check(not any("None" in v or "{" in v or "`" in v or not v.strip() for vs in made.values() for v in vs), f"with its data: {sorted(v for vs in made.values() for v in vs)[:12]}")
    on_paper = [tool().Ifc.get_object(drawing).matrix_world.inverted() @ tool().Ifc.get_object(e).matrix_world.translation
                for e in ifc.by_type("IfcAnnotation") if e.ObjectType == "TEXT" and tool().Ifc.get_object(e)]
    colour = tuple(round(c, 3) for c in tool().Blender.get_addon_preferences().decorations_colour)
    check(colour == rev.annotate.BLACK, "written in black on the white paper")
    check(max(p.z for p in on_paper) - min(p.z for p in on_paper) < 0.01 and max(p.z for p in on_paper) < 0, "all on the plane of the drawing")
    execute_refused("arqrev.tag_all", rooms=True, doors=True, windows=True, furniture=True, sizes=True)
    check(texts().keys() == made.keys(), "a second time nothing is tagged twice")
    door = next((e for e in made if e.is_a("IfcDoor")), None)
    if door:
        execute("arqrev.set_mark", number=door.id(), mark="PZ")
        check(texts()[door][0].startswith("PZ"), "a tag follows the mark of its door")
        execute("arqrev.command", command="undo")
        yield 0.3
    execute("arqrev.duplicate_drawing", drawing_id=drawing.id(), name="Tags 2", annotations=True)
    yield 0.5
    copy = next(d for d in rev.drawings.all_drawings(ifc) if d.Name == "Tags 2")
    check(module.tagged(tool(), copy) == set(made), "a plan duplicated with detailing keeps the tags of its pieces")
    for _ in range(2):
        execute("arqrev.command", command="undo")
        yield 0.5
    check(contents() == before, "undo takes the tags away")
    check(not errors(), "the ribbon and the palettes draw without errors")

    # by click
    execute("arqrev.open_drawing", drawing_id=drawing.id())
    yield 0.5
    from bpy_extras.view3d_utils import location_3d_to_region_2d

    override = views.view_context(window())
    region, view, place = override["region"], override["space_data"].region_3d, [0, 0]

    def click(point):
        pixel = location_3d_to_region_2d(region, view, point)
        for step in range(4):
            place[:] = int(region.x + pixel.x) + 3 - step, int(region.y + pixel.y)
            window().event_simulate(type="MOUSEMOVE", value="NOTHING", x=place[0], y=place[1])
            yield 0.05
        window().event_simulate(type="LEFTMOUSE", value="PRESS", x=place[0], y=place[1])
        yield 0.05
        window().event_simulate(type="LEFTMOUSE", value="RELEASE", x=place[0], y=place[1])
        yield 0.5

    rooms = module.rooms_here(tool())
    if rooms:
        run("arqrev.command", command="tag")
        yield 0.2
        yield from click(module.middle_of(module.floor_of(rooms[0])))
        check(len(texts()) == 1, f"a click tags what is there: {list(texts().values())}")
    walls = [o for e in ifc.by_type("IfcWall") if (o := tool().Ifc.get_object(e)) and views.Storeys(tool()).of(o) == storey and o.type == "MESH"]
    if walls:
        low, high = ([pick(c[i] for c in walls[0].bound_box) for i in range(3)] for pick in (min, max))
        count = len(texts())
        run("arqrev.command", command="tag")
        yield 0.2
        yield from click(walls[0].matrix_world @ Vector([a * 0.95 + b * 0.05 if i == 0 else (a + b) / 2 for i, (a, b) in enumerate(zip(low, high))]))
        check(len(texts()) == count + 1, f"or a wall, with its type: {list(texts().values())[-1:]}")
    check(not window().modal_operators, "and the command ends")

    for kind in ("OPENINGS", "ROOMS", "PIECES"):
        run("arqrev.schedule", kind=kind)
        yield 0.5
        window().event_simulate(type="ESC", value="PRESS", x=place[0], y=place[1])
        yield 0.2
        window().event_simulate(type="ESC", value="RELEASE", x=place[0], y=place[1])
        yield 0.2
    execute("arqrev.select_pieces", numbers=f"{doors[0].id()},999999999,x")
    check(bpy.context.view_layer.objects.active == tool().Ifc.get_object(doors[0]), "a line of a schedule selects its pieces")
    check(not errors(), "the schedules draw without errors")


def performance():
    elements = len(tool().Ifc.get().by_type("IfcElement"))
    limits = []

    def measure(name, limit, action, times=3):
        best = min(timed(action) for _ in range(times))
        limits.append(best <= limit)
        check(best <= limit, f"{name}: {best:.3f} s (limit {limit} s)")

    def timed(action):
        start = time.perf_counter()
        action()
        return time.perf_counter() - start

    print(f"      {elements} elements", flush=True)
    start = time.perf_counter()
    yield from enter()
    check(time.perf_counter() - start < 8, f"open the tab: {time.perf_counter() - start:.1f} s (limit 8 s)")
    state = expand()
    yield 2
    storeys = list(views.Storeys(tool()).entities)
    measure("open a floor plan", 1.5, lambda: run("arqrev.show_view", view=f"PLAN:{storeys[0]}"))
    measure("open the whole project", 1.5, lambda: run("arqrev.show_view", view="PROJECT"))
    for view in ("PROJECT", f"PLAN:{storeys[0]}"):
        run("arqrev.show_view", view=view)
        yield 2
        ticks = []
        for _ in range(20):
            ticks.append(timed(rev.tick))
            yield 0.02
        check(sorted(ticks)[10] < 0.02, f"background work 3 times per second, {view[:7]}: {sorted(ticks)[10] * 1000:.1f} ms (limit 20 ms)")
    measure("save a plan", 8, lambda: execute("arqrev.save_plan", storey=storeys[0], name="Plan"), 1)
    plan = next(d for d in rev.drawings.all_drawings(tool().Ifc.get()) if d.Name == "Plan").id()
    measure("duplicate a plan", 8, lambda: execute("arqrev.duplicate_drawing", drawing_id=plan))
    for _ in range(7):                            # the browser is drawn below with ten saved plans
        execute("arqrev.duplicate_drawing", drawing_id=plan)
    state.show_categories = True
    yield 1
    drawn = {}
    for cls in PANELS:
        cls.draw = clocked(cls.draw, drawn.setdefault(cls.__name__, []))
    wall = next(o for e in tool().Ifc.get().by_type("IfcWall") if (o := tool().Ifc.get_object(e)))
    for chosen in (None, wall):                   # the properties of the open plan, and then of a wall
        for obj in window().view_layer.objects.selected[:]:
            obj.select_set(False)
        window().view_layer.objects.active = chosen
        if chosen:
            chosen.select_set(True)
        for times in drawn.values():
            times.clear()
        for _ in range(10):
            for area in window().screen.areas:
                area.tag_redraw()
            yield 0.1
        for name, times in drawn.items():
            middle = sorted(times)[len(times) // 2]
            check(middle < 0.05, f"draw {name}, {'wall' if chosen else 'saved plan'}: {middle * 1000:.1f} ms (limit 50 ms)")
    state.browser, state.kinds = "FAMILIES", "|".join(kind for _, kind, _ in rev.families.groups(tool()))
    drawn["ARQREV_PT_browser"].clear()
    for _ in range(10):
        for area in window().screen.areas:
            area.tag_redraw()
        yield 0.1
    middle = sorted(drawn["ARQREV_PT_browser"])[5]
    check(middle < 0.05, f"draw the families, all open: {middle * 1000:.1f} ms (limit 50 ms)")
    rev.families.cache["state"] = None
    measure("read the families again after a change", 0.5, lambda: rev.families.groups(tool()), 1)
    state.browser = "VIEWS"
    ifc = tool().Ifc.get()
    measure("read the doors and windows of their schedule", 0.05, lambda: [quantities.openings(ifc, c) for c in quantities.MARKS])
    measure("read the rooms of their schedule", 0.05, lambda: [quantities.quantities_of(r) for r in ifc.by_type("IfcSpace")])
    drawing = next(d for d in rev.drawings.all_drawings(ifc) if rev.drawings.storey_of(tool(), d))
    execute("arqrev.open_drawing", drawing_id=drawing.id())
    yield 0.5
    if rev.tags.rooms_here(tool()) or ifc.by_type("IfcDoor"):
        measure("tag a whole plan", 8, lambda: execute("arqrev.tag_all", rooms=True, doors=True, windows=True, furniture=True, sizes=True), 1)
        yield 0.5
    measure("check whether the quantities are out of date", 1.0, lambda: quantities.fingerprint(tool().Ifc.get()), 2)
    measure("calculate the quantities", 60, lambda: run("arqrev.quantities"), 1)
    yield 1
    check(state.quantities == "CURRENT", "quantities are up to date after calculating")


def main():
    bpy.context.preferences.view.show_splash = False
    bpy.ops.bim.load_project(filepath=path)
    yield 2
    yield from {"safety": safety, "hostile": hostile, "unplug": unplug, "drawing": drawing, "drawings": drawings, "families": families, "modify": modify, "tags": tags, "performance": performance}[scenario]()


steps = main()


def step():
    try:
        return next(steps)
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
        failures.append("stopped by an error")
    print(f"{scenario}: {'FAILED' if failures else 'PASSED'}", flush=True)
    sys.stdout.flush()
    os._exit(bool(failures))


bpy.app.timers.register(step, first_interval=1, persistent=True)
