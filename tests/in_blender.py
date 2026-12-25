# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests that need Blender with a window, Bonsai and the add-on installed:

    blender --enable-event-simulate -P tests/in_blender.py -- SCENARIO PROJECT.ifc

Scenarios: safety (looking changes nothing, undo, other projects, tabs closed), hostile (a damaged file), unplug (turned off in the
middle of a command), drawing (many
elements placed in a hurry) and performance. The last line is PASSED or FAILED. The IFC file is not saved.
"""
import faulthandler
import hashlib
import os
import sys
import time
import traceback

import bpy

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
    for name in ("show_elevations", "show_rooms", "show_drawings", "show_types"):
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
    for kind in ("openings_schedule", "rooms_schedule"):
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
    drawn = {}
    for cls in PANELS:
        cls.draw = clocked(cls.draw, drawn.setdefault(cls.__name__, []))
    wall = next(o for e in tool().Ifc.get().by_type("IfcWall") if (o := tool().Ifc.get_object(e)))
    wall.select_set(True)
    window().view_layer.objects.active = wall
    for _ in range(10):
        for area in window().screen.areas:
            area.tag_redraw()
        yield 0.1
    for name, times in drawn.items():
        middle = sorted(times)[len(times) // 2]
        check(middle < 0.05, f"draw {name}: {middle * 1000:.1f} ms (limit 50 ms)")
    measure("check whether the quantities are out of date", 1.0, lambda: quantities.fingerprint(tool().Ifc.get()), 2)
    measure("calculate the quantities", 60, lambda: run("arqrev.quantities"), 1)
    yield 1
    check(state.quantities == "CURRENT", "quantities are up to date after calculating")


def main():
    bpy.context.preferences.view.show_splash = False
    bpy.ops.bim.load_project(filepath=path)
    yield 2
    yield from {"safety": safety, "hostile": hostile, "unplug": unplug, "drawing": drawing, "performance": performance}[scenario]()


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
