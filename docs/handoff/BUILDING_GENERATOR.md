# Building generator handoff

*Metropolaris Building*, `metropolaris::building::1.65`, a SOP node for Houdini 22. State of 26 December 2026.
The user guide is in [REFERENCE](../REFERENCE.md#building-generator-sop). This page is for whoever changes the node next.

![Residential, Commercial and Office](../images/building_styles.jpg)

## What it is

One node makes one detailed, rectangular building from parameters and exports it as a USD file. The City then uses a
folder of those files as a model library. It does not run inside the City: the only link between the two is the USD files.

**The generator has not changed since 1.0.** The network, the parameters and the default building are identical in the ten
versions compared, from 1.0 to 1.65. Only the version number and the Update button moved along with the City.

## Where it lives

| File | Role |
|---|---|
| `src/building_layout.vex` | the brain: decides which module goes where, one point per module |
| `tools/build_building.py` | builds the HDA: modules, assembly, materials, export network, parameters |
| `otls/metropolaris_building_<version>.hda` | the built node; never edit it by hand |
| `tests/validate_building.py` | the test |
| `src/hda_update.py` | the Update button, shared with the City |
| `docs/images/metropolaris_icon.png` | the icon, embedded at build time |
| `buildings/manhattan/` | 36 exported examples, made by `tools/manhattan_buildings.py` |
| `buildings/gen_00.usd` to `gen_19.usd` | 20 exported examples from the old showcase |

In Houdini: inside a Geometry (SOP) network press **Tab** and type *Metropolaris Building*. It is not in the Solaris menu.

## How it works

```mermaid
flowchart LR
    P[Parameters] --> L["layout<br>VEX, one point per module"]
    M["modules<br>window, balcony, shop, ..."] --> C["assemble<br>Copy to Points by piece"]
    L --> C --> B["clean, base_centre<br>base on the ground, centred"] --> O["preview_colours, OUT"]
    O --> E["export LOP network<br>11 materials, one USD file"]
```

1. **Modules.** Each is built once and carries a `piece` name: `window`, `balcony`, `curtain`, `shop`, `door`, `blank`,
   `box_trim`, `box_wall`, `box_roof`, `box_metal`, `ac`, `tank`. Wall panels are 1 x 1 squares that the layout scales to the bay
   and floor. Depth along Z stays in metres.
2. **Layout.** For each tier and wall it splits the wall into whole bays and places one module per bay and floor. Then it adds
   ledges, cornice, roof, parapet, downspouts and roof items. Random choices use only the seed and the position, so the same
   parameters always give the same building.
3. **Assembly.** Copy to Points matches `piece`. Match Size puts the base at Y 0 and centres the bounding box.
4. **Export.** A HScript button renders `export/rop`. The file is flattened, with one mesh and one material per part.

There is no Python in the generator. The only Python is the Update button, and the test enforces that.

## Rules to keep

The City, the export or saved scenes rely on these.

- Y-up, metres, base at Y 0, bounding box centred on the origin, street front toward +Z.
- Every primitive has a `name`, which the export uses to bind its material. One of: `wall trim glass frame metal shop door sign awning roof wood`.
- The USD has the default prim `/Building`, meshes in `/Building/geo`, materials in `/Building/materials`.
- `style` is read by number in the layout: 0 Residential, 1 Commercial, 2 Office. Add new styles at the end.
- Do not rename or remove parameters. Saved scenes hold their values.

## Measured in Houdini 22.0.368 (hython)

| Building | Polygons | Triangles |
|---|---|---|
| Residential, 20 x 16 m, 8 floors (default) | 5,094 | 10,188 |
| Commercial, same size | 4,590 | 9,180 |
| Office, same size | 2,868 | 5,736 |
| Residential, 40 x 30 m, 30 floors, 3 tiers | 32,006 | 64,012 |
| Residential, 80 x 60 m, 60 floors, 3 tiers | 141,168 | 282,336 |

The default building exports to a 162 KB file. The smallest footprint, one floor and more tiers than floors all cook without errors.

## Limits to know

- **Rectangles only.** The node has no input, so it cannot take a lot shape, an L plan or a corner building.
- **No UVs and no normals.** The geometry has only position, `name` and `Cd`. Materials are flat colours, so image textures
  need UVs or a projection first.
- **Exported size is larger than Width and Depth.** Cornice, awnings and balconies stick out: 20 x 16 m becomes 20.7 x 17.65 m.
- **The walls are not centred when the front sticks out.** The bounding box is centred, so the default building's walls sit
  about 0.5 m toward the back.
- **Walls are thin, one-sided panels.** There is no interior. Heavy polygon reduction breaks them; the City uses boxes instead.
- **One look for all sides.** Shops, door, awnings and balconies are only on the front. Blind columns are only on the sides.
- **Small roofs drop items.** Stair core and tank need a top tier over 8 x 8 m, and the stair core more than 3 floors. AC
  units keep 3.5 m apart, so fewer than asked can appear.
- `tools/manhattan_buildings.py` still creates version 1.46. The result is the same, but the file has to exist in `otls/`.
- Not tested: Night Mode on these buildings, and the node's parameter panel and Export button by hand in the Houdini window.

## Change it

1. Read `AGENTS.md`. Released HDAs are never rebuilt: start the next version with `python tools/bump_version.py 1.66`.
   City and Building share one number, so build both.
2. Edit `src/building_layout.vex` or `tools/build_building.py`.
3. Build and test:

```
hython tools/build_building.py
hython tools/build_metropolaris.py
hython tests/validate_building.py
```

| To add | Do this |
|---|---|
| a module | `mods.append(module(C, "<piece>", [...]))` in the builder, then `put("<piece>", ...)` in the layout |
| a parameter | add it to the `ptg` folders in the builder, read it with `ch*("../<name>")` in the layout |
| a part or material | a `MATS` row and a `preview_colours` case in the builder, and `PARTS` in the test |
| a style | a new last entry in the `style` menu, then its cases in the layout |

Two traps, both already handled in the builder: a Grid in XY faces -Z, so it is reversed. PolyExtrude writes its front and side
groups only when the `output...grp` switches are on.

## Status and next steps

- `validate_building.py` passes on 1.65 (HYTHON). It covers size, orientation, part names, seeds, export and use in a City.
- Ideas noted earlier, not started or decided: footprints from an input polygon, a simple `bounds` variant for the City's
  detail levels, and barns for farm districts.
- UVs and normals would be needed before realistic textured facades.
