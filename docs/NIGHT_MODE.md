# Night Mode in City 1.62

## Start with Pull Assets

In **Lookdev → Night Mode**, press **Pull Assets**. This reads the USD buildings already placed within **Shot & Cache**, grouped by source path. Set the center, radius and building budget first if your subject sits away from the origin. Each pull checks cached source layers, textures and mask edits, converts available glass color maps to a separate linear emission atlas and switches the node to Night and Preview. The last pull counts unique source panes. Show Analysis reports placed copies. A mask can cover the same texture many times without forcing all windows to light together.

Glass without a usable color map uses generated interiors. Emissive facade islands use the existing detector. Unsupported surfaces stay unchanged. Original textures, UVs and materials are never overwritten. No USD buildings in range? Deploy buildings or enable Night Mode manually for procedural glass bands.

## Optional background GSplats

Set the upstream **Shot Camera** and frame range in **Lookdev → GSplat Generator**. Set the delivery resolution in Render & Sample. Press **Build Changed & Preview** to generate surface splats locally for the active look. This button reads the same shot area as Pull Assets. Scrubbing never starts a build.

- **Mesh** restores all original prototypes. **Hybrid** remaps eligible lots to shared USD ParticleField3DGaussianSplat prototypes. If the existing model has a proxy, the viewport keeps it. Review in Karma XPU.
- The largest projected height across the specified frames selects 25,000 samples from 40 to under 180 pixels or 100,000 from 180 through 500. Smaller or closer assets, Key Zones, landmarks, lots crossing the camera plane, and known meshes cheaper by triangle count keep the original representation. Add lot IDs or district tags in Keep Mesh.
- The prototype uses surface sampling and static diffuse sky shading. Windows, streets, people and traffic remain live. Check window intersections, soft rooflines and reflections. Switch back to Mesh for final work if either the look or the render time suffers.
- The shot needs a camera with USD time samples for the entire move. A frame-dependent camera with just one available transform must be baked upstream first. Keep tile visibility and source LOD stable for moving shots. Use cameras with the default expand-aperture policy.
- Cache records include source layers and resolved textures. Moving lots reuses a cache. Rebuild after changes to files, camera, resolution or look. Missing or stale cache entries keep the original model. Keep the cache local to the licensed project.
- This experimental path does not train an ML model or require a Python package installation. The separate training study and performance targets remain open.


## Light a shot

Choose **Lookdev → Lighting Mode → Night**, leave **Windows & Signs** on and expand **Night Mode**. Enable the layer. It starts disabled for existing day scenes. Lighting Mode controls the sky independently. The time slider schedules occupancy and has no effect on sunlight.

1. Set **Shot Center X / Z**, **Radius** and **Building Budget** under Shot & Cache. Start with a small radius around the subject and full render geometry in that area. Stacked Boxes can stay on for the viewport. Distant box-only LODs without an asset reference have no pane data.
2. Select **Analyze** and click **Show Analysis** for asset names, cache folders, counts and warnings. Teal marks candidates from glass groups. Amber marks emissive-map candidates for review. Check them against the source. Unsupported facades stay dark.
3. In Interactive Mode choose **Lookdev** (L). Use **Mask** to confirm, erase, grow, shrink or reset a candidate. Select Similar Bays matches dimensions on that asset. Red shows an erased candidate. Corrections apply to all copies with that filename. Use unique filenames.
4. **Occupancy** previews the schedule. In **Paint**, choose Window, Floor or Building and Force On, Force Off or Inherit, then click a visible pane. Last Building shows the picked ID. Mask and Paint operate on the nearest candidate along the ray. They do not check non-window occluders. Use a clear view of the facade.
5. Return to **Preview** for Karma. Copy a selected building ID to **Landmark ID** and raise Crown Gain to approve four warm fixtures near its upper glass. Street Spill adds a budgeted entrance rig. Check placement on irregular shapes. Sign Gain scales city-generated signs. No light is created per pane.
6. Set **Animated Occupancy** for time to advance from frame 1. The default is 120 frames per hour. Set the starting hour to 23 to cross midnight at frame 121. Automatic interior detail uses a fixed distance from Shot Center to avoid switches while moving the camera.

## Direct occupancy

The three curve samples are 19, 22 and 03 hours. Linear interpolation wraps midnight. Profiles are residential, office, hotel, commercial, hospital, industrial and abandoned. The clock sets occupancy, with Day / Night Blend as a separate shot control. Use decimal hours and fractional probabilities.

**Schedules & Overrides** accepts JSON. Substitute real building IDs, district tags, floors and windows.

~~~json
{
  "city": {"gain_mul": 0.8},
  "district:commercial": {"curve": [0.9, 0.45, 0.1]},
  "type:office": {"occupancy_mul": 0.85},
  "building:lot42": {"profile": "office", "temperature": 4400},
  "floor:lot42:8": {"occupancy": 0.6},
  "window:lot42:17": {"force": 0}
}
~~~

Later rows by scope take priority. Remove a field to inherit it. The multiplier suffix works for gain, occupancy and temperature. A forced selection takes priority over an occupancy change. Masks are applied last. Native emission already present in a kit remains visible.

## Cache and boundaries

The last lighting LOP adds emissive panels over existing glass and leaves source USD and daytime UVs intact. Instances use stable building IDs and shared MaterialX graphs. Per-face color, room, floor and window attributes live on the room mesh. The first analysis of an asset writes six float EXRs and a compressed geometry index. The cache depends on source layers, resolved maps, mask edits and detection settings. Keep the folder with published shots or recook it before exporting. Scene-linear atlas color uses filtered shading. Integer identities come directly from geometry. Window edits should be reviewed after a model revision that adds or removes panes.

Current detection favors vertical rectangular glass and repeated rectangular islands in a facade emission map. Floors and rooms are estimated spatially. Unmapped flat albedo, complex glazing, UDIM-specific segmentation, new freehand window shapes, true parallax rooms and volumetric fog are outside this build. The interior atlas provides curtains, blinds and silhouette variation. Generated facade bands use flat emission. The budget selects deployed models first and fills remaining slots from generated facade bands. Existing sky, signal and street lighting controls remain independent.

Run `python tools/run_suites.py night lighting karma` with Houdini 22.0.368.
