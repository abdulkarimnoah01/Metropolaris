<p align="center"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/metropolaris_logo_dark.png">
  <img src="docs/images/metropolaris_logo.png" alt="Metropolaris - Procedural City System" width="320">
</picture></p>

# Metropolaris

**One Solaris node that builds, dresses, animates and lights a whole city.** Start from a street grid, your own curves or
a real map, then draw roads, districts and water straight in the viewport. The result is a USD city for Karma.

![Midtown Manhattan from the air in low sun, the Empire State Building in the centre](docs/images/manhattan_live_v017.webp)

*Manhattan Live v017: 23,143 buildings on the OpenStreetMap plan, rendered in Karma XPU from one Solaris scene.*
*Building models: KitBash3D Manhattan, Neo Tokyo, London and Every City (not included). The plan, streets, districts, traffic and water are generated.*

[What it does](#what-it-does) · [The screen](#the-screen) · [Your first city](#your-first-city) · [The tools](#the-tools) ·
[I want to...](#i-want-to) · [Manhattan Live](#manhattan-live-v017) · [Install](#install) · [Demo scenes](#demo-scenes) · [All docs](#documentation)

## What it does

The same city from the same camera, in three stages. It uses only the generated buildings in this repository.

| 1. Plan | 2. Deploy | 3. Render |
|---|---|---|
| ![Coloured district blocks in the viewport](docs/images/ui/city_1_plan.webp) | ![The same blocks replaced by building models](docs/images/ui/city_2_deploy.webp) | ![The same city rendered in Karma with facades, sun and water](docs/images/ui/city_3_render.webp) |
| Streets, lots and districts. Each colour is a district. | Your building models take the lots that suit them. The viewport shows light proxies. | Full models, materials, sun, street lamps, traffic and water in Karma. |

```mermaid
flowchart LR
    subgraph IN["What you give it"]
        A["Street grid<br/>(built in)"]
        B["OpenStreetMap area<br/>or GeoJSON"]
        C["Your curves<br/>or a Blueprint"]
        D["Your USD models<br/>(Asset Library)"]
    end
    subgraph NODE["Metropolaris City node"]
        E["Plan<br/>streets, lots, districts"] --> F["Shape<br/>roads, zoning, water, parks"]
        F --> G["Deploy<br/>models on the lots"]
        G --> H["Life<br/>traffic, crowds, dressing"]
        H --> I["Look<br/>sun, lamps, night, haze"]
    end
    A --> E
    B --> E
    C --> E
    D --> G
    I --> J["Karma render<br/>with AOVs and Cryptomatte"]
    I --> K["Published USD city<br/>one payload per tile"]
```

You can go back to any stage at any time. Edits made by hand are stored in the node and stay when the city is built again.

A second node, **Metropolaris Building**, makes detailed buildings and exports them as USD models for the Asset Library.

## The screen

Select the node, put the pointer over the viewport and press **Enter**. This is the real interface, version 1.64.

![Houdini with the Metropolaris tools in the viewport, the parameters on the right and one node in the network](docs/images/ui/overview.webp)

| | | |
|---|---|---|
| **1** | Section bar | Eight sections, from Plan / Layout to Water. **F6** turns Edit Mode on, so the letter keys work. |
| **2** | Tools | The tools of the open section, each with its key. |
| **3** | Inspector | The settings of the tool, or of what you clicked. |
| **4** | Districts | How many buildings each district has, and how many models are ready for it. |
| **5** | Asset Library | Your USD buildings, trees, cars and props, by category. |
| **6** | Deploy | Puts the library on the city. |
| **7** | Parameters | The sections again, with every setting. |
| **8** | The node | All of it is this one node in `/stage`. |

## Your first city

You need Houdini 22 and the [install](#install) below. No kits and no downloads.

1. **Make the city.** In a Solaris network press **Tab**, type *Metropolaris* and place the node. You get a 1 km street grid
   with about 500 buildings. Change **City Size**, **Street Pattern** and **Block Size** on the **Plan** tab.
2. **Start the tools.** Put the pointer over the viewport and press **Enter**, then **F6**.
3. **Draw a river.** Press **B**, choose **River**, click a few points and press **Enter**.
4. **Bridge it.** Press **E** and choose **Highway**. Click the first point on a street, press **Page Up** to raise the next
   points, cross the water, press **Page Down** to come back to the ground and press **Enter**. The panel shows the grade and
   the clearance while you draw.
5. **Bring in buildings.** In the Asset Library list choose **Commercial**, press **USD Files...** and pick
   `mh_com_00.usd` to `mh_com_15.usd` in [`buildings/manhattan`](buildings/manhattan). Choose **Residential** and add
   `mh_res_00.usd` to `mh_res_19.usd`. Press **Deploy**. Districts without models keep their coloured blocks.
6. **Give it life and light.** Press **J** and choose **Standard** traffic. Press **L** and choose **Day**, **Dusk** or
   **Night**. Press play.
7. **Render.** Set the viewport to Karma, or open **Render & Sample** for camera, size, samples and AOVs. The city brings the
   cameras `Skyline`, `Street` and `Plan`.

A road drawn beyond the edge of an automatically zoned city moves the city's centre, so districts can shift. Draw the main
roads before you fine-tune the districts.

## The tools

Every picture is the real tool in the Solaris viewport.

### Plan / Layout

| Zoning · `W` | Roads · `E` |
|---|---|
| ![Zoning tool: a top view of the lots with a palette of districts](docs/images/ui/zoning.webp) | ![Roads tool: a highway bridge following the mouse over a river](docs/images/ui/roads.webp) |
| Paint districts on lots, blocks or your own outline. **Develop** sets occupancy, coverage and floors. [Guide](docs/REFERENCE.md#zoning-mode-in-150) | Draw roads, highways, ramps, bridges, interchanges and rail. The deck follows the mouse with length, grade and height. [Guide](docs/REFERENCE.md#roads-bridges-and-railways-in-163) |

The other tools of this section are **Inspect** `Q`, **Buildings** `R`, **Place** `T`, **Demolish** `Y` and **Railways** `U`. [Guide](docs/REFERENCE.md#plan-155)

### Water, Key Zones, Vegetation and Lookdev

| Water · `B` | Key Zones · `K` |
|---|---|
| ![Water tool: a selected river with its width](docs/images/ui/water.webp) | ![Key Zones tool: an outlined area with its layers](docs/images/ui/key_zones.webp) |
| Rivers, canals, lakes, seas and islands, still or as a seamless loop. [Guide](docs/REFERENCE.md#water-in-164) | Outline the place your camera sees and dress it in layers: furniture, signals, small details, decals. [Guide](docs/REFERENCE.md#key-zones-139) |

| Vegetation · `G` | Lookdev · `L` |
|---|---|
| ![Vegetation tool: selected park areas, ready to scatter](docs/images/ui/vegetation.webp) | ![Lookdev panel: day and night looks, street lamps and traffic signals](docs/images/ui/lookdev.webp) |
| Pick green areas or draw one, then scatter trees, shrubs and grass. [Guide](docs/REFERENCE.md#park-groups-templates-and-sections-138) | Day, dusk, night, haze and clay. One set of controls for every lamp and one for the signals. [Guide](docs/REFERENCE.md#street-and-traffic-lighting-159) |

### Crowds, Traffic, Atmosphere and the Blueprint

| Crowds · `C` | Blueprint window |
|---|---|
| ![Crowds panel: population, time of day and motion](docs/images/ui/crowds.webp) | ![Blueprint window: the city as a map with numbered planning steps](docs/images/ui/blueprint.webp) |
| Fill the sidewalks, set the hour and choose how people walk. [Guide](docs/CROWDS.md) | The city as a map, with numbered steps from boundary to publish. Press **Open Blueprint** on the Plan tab. [Guide](docs/REFERENCE.md#blueprint) |

**Traffic** `J` runs the cars, from off to full signals and queues ([guide](docs/REFERENCE.md#traffic)).
**Atmosphere** `D` places smoke and steam; haze, fog and clouds are in the parameters ([guide](docs/REFERENCE.md#terrain-and-atmosphere)).

### Asset Library and Deploy

<img src="docs/images/ui/asset_library.webp" alt="The Asset Library above the node's parameters" width="620">

- Files go into the category that is selected in the list. The category decides the district they are placed in.
- **Match** keeps the lots and picks a model that fits each one. **Refill** cuts the street rows again to the widths of your models.
- Models in **Other** or without a category are not placed on lots. [Guide](docs/REFERENCE.md#asset-library)

## I want to...

| I want to | Go to |
|---|---|
| use a real place | Plan tab, **Get Map From OpenStreetMap...**, choose an area and download it |
| plan on a map, not in 3D | Plan tab, **Convert To Blueprint**, then **Open Blueprint** |
| make the towers taller | **Arch / Density**: Max Height and Skyline Radius |
| replace one building | drag a library model onto it in the viewport |
| move or turn one building | `R`, click it and use the handle |
| light windows at night | **Lookdev → Night Mode → Pull Assets** ([guide](docs/NIGHT_MODE.md)) |
| make the viewport lighter | **Performance → Viewport Proxy**; Karma still renders the full models |
| render less geometry | **Performance → Camera Optimisation** and **Level Of Detail** ([guide](docs/REFERENCE.md#performance-at-scale)) |
| get building masks in comp | **Render & Sample → AOVs → Named Cryptomattes** ([guide](docs/REFERENCE.md#render--sample-in-city-160)) |
| hand the city to someone else | **Publish → Publish USD** writes one root file and a payload per tile |

**Keys** (after **Enter** and **F6** in the viewport)

| `Q` | `W` | `E` | `R` | `T` | `Y` | `U` | `K` | `G` | `D` | `J` | `C` | `L` | `B` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Inspect | Zoning | Roads | Buildings | Place | Demolish | Rail | Key Zones | Vegetation | Atmosphere | Traffic | Crowds | Lookdev | Water |

**Enter** finishes what you draw, **Backspace** takes the last point back, **Esc** cancels, **Ctrl+Z** undoes. **Shift+F9** shows or hides the interface.

## Manhattan Live v017

[Open the scene](h22/Manhattan/Midtown/metropolaris_manhattan_live_v017.hip) with City 1.64 and look through `/cameras/camera3`.
Without the kits it draws the same city as massing blocks, with the same light, haze and water:

![The same Midtown view without the kits: massing blocks in low sun](docs/images/manhattan_live_v017_massing.webp)

Set **KitBash Root** to your own licensed kits and every lot takes the model of the picture at the top.
[Setup, cameras and controls](h22/Manhattan/Midtown/README.md) · [How Manhattan was built and measured](docs/MANHATTAN_CASE_STUDY.md) · [Build it yourself](docs/MANHATTAN.md)

## Install

Requires Houdini 22. Tested with Houdini 22.0.368.

**From a clone** (this has City 1.64, the version in the pictures):

```powershell
git clone https://github.com/abdulkarimnoah01/Metropolaris.git
cd Metropolaris
$p = "$env:USERPROFILE\Documents\houdini22.0\packages"; New-Item -Force -ItemType Directory $p | Out-Null
'{"hpath": "' + ((Get-Location).Path -replace '\\','/') + '"}' | Set-Content "$p\metropolaris.json"
```

This puts the repository on Houdini's path, so `otls/` loads. The Update button then pulls with git.

**From a release:** unpack `Metropolaris-<version>.zip` from the Releases page and run *Install Metropolaris.cmd*. It writes the
same kind of package and adds a **Metropolaris** menu.

Restart Houdini, open a Solaris network, press **Tab** and type *Metropolaris*.

City 1.63 and 1.64 are development builds. The last released version is 1.62. Saved scenes keep the version they were made with.

## Demo scenes

| Scene | What it shows |
|---|---|
| [Manhattan Live v017](h22/Manhattan/Midtown/metropolaris_manhattan_live_v017.hip) | Midtown from the air in low sun, with the 1.64 water |
| [Roads tool](h22/Streets/metropolaris_road_tool_v001.hip) | bridges, ramps and an interchange to edit, City 1.63 |
| [Manhattan Live v004](h22/Manhattan/Live/metropolaris_manhattan_live_v004.hip) | a street in Midtown with moving traffic, crowds and paving |
| [Manhattan overview](h22/Manhattan/Overview/metropolaris_manhattan.hip) | lower and mid Manhattan, 21,263 buildings, all generated |
| [Crowds](h22/Traffic_Crowds/metropolaris_crowds_v003.hip) | 320 pedestrians with Standard traffic |
| [Render & Sample](h22/Look_Publish/metropolaris_render_v001.hip) | cameras, sampling, building IDs, Cryptomatte and light groups |
| [Blueprint](h22/Plan/metropolaris_blueprint.hip) | a master plan drawn on the map |
| [Atmosphere](h22/Look_Publish/metropolaris_atmosphere.hip) | industrial smog at dusk, an animated shot |

All scenes, by topic: [h22/README.md](h22/README.md).

## Documentation

| | |
|---|---|
| [Reference](docs/REFERENCE.md) | every section, tool and parameter |
| [Crowds](docs/CROWDS.md) · [Night Mode](docs/NIGHT_MODE.md) · [Manhattan](docs/MANHATTAN.md) | guides |
| [Version history](docs/CHANGELOG.md) | what each version added |
| [Map file format](docs/SCHEMA.md) | the GeoJSON the city reads |
| [Handoff](docs/HANDOFF.md) · [Decisions](docs/DECISIONS.md) · [Status](docs/STATUS.md) | for developers |

<details>
<summary><b>Repository layout and building from source</b></summary>

```
otls/            Houdini 22 City and Building HDAs, every released version (released files never change) and the builds in development
h22/             Houdini 22 demo scenes in topic folders (Manhattan, Plan, Streets, ...); they find the HDAs through the package
launchers/       double-click launchers that open a demo with this folder on HOUDINI_PATH
src/             the generator, the panels, the viewport state and the updater (embedded in the HDA when built)
tools/           HDA builders and the release tools (bump_version, run_suites, release, make_release)
tests/           the Houdini 22 suites (tools/run_suites.py) and the package check
buildings/       generated USD buildings used by the demos
assets/          tagged demo assets, the traffic signal model and its maps
textures/        street and grass textures
fixtures/        plans as GeoJSON (Manhattan, Dotonbori, a district fixture)
rules/           a rule preset
installer/       the release installer and the Metropolaris menu
vendor/          shapely wheels and their licences
h20.5/           the last Houdini 20.5 builds (1.50 and earlier), kept for old scenes; not in new releases
docs/            STATUS, handoff, reference, decisions, changelog, release log, proposals
VERSION          the version in development
```

Generated output (`release/`, `cache/`, `usd/`, `renders/`, `backup/`) stays local and is ignored by Git.

Edit `src/` and run `hython tools/build_metropolaris.py` and `hython tools/build_building.py`; never edit an HDA by hand
(see [Build from source](docs/REFERENCE.md#build-from-source)).

</details>

## Credits and data

- Street, park, water and building data in `fixtures/` comes from [OpenStreetMap](https://www.openstreetmap.org/copyright), © OpenStreetMap contributors, ODbL.
- The KitBash3D kits seen in the pictures are paid products of KitBash3D and are not part of this repository.
- Houdini, Solaris and Karma are products of SideFX; this project needs a Houdini license.

## License

[MIT](LICENSE).
