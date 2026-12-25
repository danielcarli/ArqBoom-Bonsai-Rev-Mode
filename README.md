# ArqBoom Bonsai Rev Mode

*[Português](README.pt-BR.md) · [Español](README.es.md)*

Add-on for [Blender](https://www.blender.org/) with [Bonsai](https://bonsaibim.org/). It adds a tab laid out the way architects know from other BIM programs: a ribbon at the top, properties and a project browser on the left, and floor plans on white with the cut walls in dark grey.

![A floor in 3D](docs/floor.png)

Drawing and editing are still done by Bonsai. The project is the same IFC file, with or without Rev Mode.

## Install

You need Blender 5.1 or later, with Bonsai installed.

**With updates from inside Blender (recommended):**

1. In **Edit > Preferences > Get Extensions > Repositories**, click **+ > Add Remote Repository**.
2. Paste the address below and tick **Check for Updates on Startup**.
3. Search for "ArqBoom" and click **Install**.

```
https://raw.githubusercontent.com/danielcarli/ArqBoom-Extensions/main/index.json
```

**From a file:** download [`arqboom_rev_mode-1.5.0.zip`](dist/arqboom_rev_mode-1.5.0.zip) (**Download raw file**), do not unzip it, and drag it into the Blender window. Uninstall this copy before you switch to the address above, because two copies of an add-on clash.

## Use

1. Open a project with **File > Open IFC Project**.
2. At the top of the 3D viewport, click **Rev Mode**.
3. In the project browser, on the left, click a floor plan, a floor in 3D, an elevation or a room.
4. Use the buttons of the ribbon. The bottom of the window says what to click at each step, and **Esc** ends a command.

**Leave Rev Mode** goes back to the usual tabs. The button beside it sets the language: English, Portuguese or Spanish.

The triangle at the right end of the ribbon hides the buttons and leaves only the row of tabs, for small screens. The same triangle, or a click on a tab, brings them back.

### Your own plans

![A floor with two plans of its own](docs/plans.png)

The plans in the browser are ways to look at the model. **Duplicate Plan**, in the properties, makes a plan of your own from the open floor, and it appears under that floor. Each plan has its own name, scale, dimensions, texts and visible categories, so the same floor can have one plan for the furniture and another for the floor finishes. **New Ceiling Plan** makes one that looks up.

Right-click a plan of yours, a section or an elevation in the browser to **Duplicate**, **Duplicate with Detailing** (takes the dimensions and texts along), **Rename** or **Delete** it. They are drawings of Bonsai, kept in the IFC file.

### Families

![The chairs of a house, selected from the list of families](docs/families.png)

**Families**, at the top of the project browser, lists every piece of the project by kind and type, with a search. A click selects all the pieces alike in the open view. The **+** places another one.

The pencil, or **Edit Type** in the properties, opens what all the pieces of a type have in common: its name, the layers of a wall or slab, or the width and height of a door or window made in Bonsai. The window says how many pieces will change, and can make a new type instead. Pieces without a type are listed by name and changed one by one.

### Copies, levels, grids and shortcuts

![Grid lines on a floor plan, and a chair repeated by Array](docs/modify.png)

The **Modify** tab has **Array**, to repeat pieces at equal steps, **Mirror**, **Offset** for a parallel wall, **Split Wall**, **Merge Walls** and **Attach to Roof**. Copied walls bring their doors and windows along.

**Level**, in the **Architecture** tab, adds a floor with its own plan. **Grid** draws numbered and lettered lines, which show on the plans.

With the mouse over the drawing, type two letters to start a command, one after the other. After the first letter, the bottom of the window lists the choices.

| | |
|---|---|
| Build | `WA` wall, `DR` door, `WN` window, `CL` column, `BM` beam, `SB` floor, `RF` roof, `ST` stair, `RL` railing, `CM` component, `RM` room, `LL` level, `GR` grid |
| Modify | `MD` select, `MV` move, `CO` copy, `RO` rotate, `AR` array, `MM` mirror, `DE` delete, `TR` trim to corner, `EX` extend, `AL` align, `OF` offset, `SL` split wall, `AT` attach to roof |
| Annotate | `DI` dimension, `TX` text, `TG` tag, `ME` measure |

In the Rev Mode tab they take the place of Blender's one-letter keys, such as `G` to move. To have those back, untick **Two-Letter Shortcuts** in the **View** tab.

### Tags and schedules

![Tags on a floor plan](docs/tags.png)

Open one of your own plans and use **Tag All**, in the **Annotate** tab: every room gets its name and area, and every door and window its mark and size. **Tag** does it for one piece at a time, with a click. A tag shows what is in the project, so it changes with it, and it is printed with the drawing.

Doors and windows without a mark are numbered along the way (`D1`, `W1`). The ones of the same type and size share a mark. Change it in the properties, or in the **Doors and Windows** schedule of the **Quantities** tab.

In the schedules, a click on a type selects its pieces. **All Pieces** lists everything in the project, with a search.

### Room isometrics

![The isometric view of a kitchen](docs/isometric.png)

With the [ArqBoom Bonsai 3D Floor Viewer](https://github.com/danielcarli/ArqBoom-Bonsai-3D-Floor-Viewer) 1.2 or later also installed, **3D Views > Room Isometrics** lists the rooms of each floor. A click opens the room in the same tab, without the ceiling and the two walls in front. **Turn**, in the properties, shows it from the next corner.

### Quantities

The button at the top measures the areas, volumes and sizes of the whole project and keeps them in the IFC file. If something changes afterwards, it turns red and says that the numbers are out of date. The **Quantities** tab lists doors, windows and rooms and saves a spreadsheet.

The area of a door or window is its nominal width times its height. Pieces without those sizes are left out, and the table says how many they are.

## Limits

- **Mirror** turns the copy, it does not reverse its shape. Check which way the doors open.
- Doors and windows that came from another program as fixed shapes cannot change size.
- The schedules open in a window and are saved as a spreadsheet. They cannot be placed on a drawing yet.
- A dimension belongs to its plan, but does not follow a wall that moves.
- In IFC2X3 projects Bonsai cannot create new doors, windows, columns, beams and roofs. The add-on says so instead of trying.
- The grey of the cut walls is only on the screen, not in printable drawings.
- A file with rooms that are part of each other, in a loop, hangs Bonsai itself on opening.
- Tested on Blender 5.3.1 with Bonsai 0.9.0 on Linux.

## Tests

With Bonsai and the add-on installed:

```sh
blender -b --command extension build --source-dir arqboom_rev_mode --output-dir dist
python tests/check_strings.py            # every text has its translations
python tests/test_security.py            # imports, files, network, permissions, contents of the zip
# the next two need a Python with ifcopenshell and numpy
python tests/make_sample.py sample.ifc
python tests/make_hostile.py sample.ifc hostile.ifc
# scenarios: safety, hostile, unplug, drawing, drawings, families, modify, tags, performance
blender --enable-event-simulate -P tests/in_blender.py -- safety sample.ifc
```

## Licence

[GPL-3.0-or-later](LICENSE), the same as Bonsai. This is an independent project, not affiliated with Bonsai, IfcOpenShell, the Blender Foundation or Autodesk.
