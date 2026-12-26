# Metropolaris status

Keep this file under 60 lines. Update it when a version is released or work starts or stops.

## Versions
- **1.62** [Night Pull Assets and experimental surface GSplats](NIGHT_MODE.md). Published as `v1.62` at `1f27965`. All 21 H22 suites passed. The verified GitHub download cooked 28 lots after installation. Private Live v014 preserves all 23,143 transforms from v013. Night v004 verified in Karma XPU. Both HIPs reload with cache fallback. No live GUI check.
- **1.61** was a local milestone. Its Night Mode work is included in 1.62.
- City 1.61 includes [Night Mode](NIGHT_MODE.md) in Lookdev. Both HDAs built. All 20 public suites passed. Private 42-building XPU study verified. Live GUI brush check pending.
- **1.60** for Houdini 22.0.368 includes independent lighting masters, Fast Preview, Lookdev recovery and Render & Sample.
- Start with [Manhattan Aerial v012](../h22/Manhattan/Aerial/metropolaris_manhattan_live_v012.hip) in daylight, [Render v001](../h22/Look_Publish/metropolaris_render_v001.hip) or [Lighting v002](../h22/Look_Publish/metropolaris_lighting_v002.hip). See the [handoff](HANDOFF.md).
- v009 keeps the bounded dusk setup. Avoid full-light v008 for editing after a reported GPU timeout. Live viewport retest pending.

## Paths
- Code trunk is the root of this checkout on `main` (repo `Metropolaris`; the owner's folder is still `metropolaris-city`). Find it with `git rev-parse --show-toplevel`.
- Private master is the separate Metropolaris workspace for production scenes, licensed demos and old HDAs.
  Keep workstation paths in local notes.

## In progress
- City 1.65: drawn roads no longer move automatic districts or the skyline (`src/metropolaris.py`, `tests/validate_road_districts.py`). City and Building 1.65 are built in `otls/` (local, untracked until release), not pushed or released. All 26 suites pass (HYTHON). No live GUI check. · 2026-12-26
- City 1.64 [Water section](REFERENCE.md#water-in-164): built, not released. All 25 suites pass (HYTHON). Stills in Karma XPU. The HUD opens and draws in a live Houdini 22 viewer (GUI, driven by script); no hand test with the mouse yet. [Manhattan Live v017](../h22/Manhattan/Midtown/README.md) uses it. `otls/` holds the 1.63 and 1.64 development builds for the demos; the next change to City goes into 1.65. ? 2026-12-26
- City 1.63 performance and 3D Roads tool ([design](superpowers/specs/2026-12-22-road-tool-1.63-design.md)): built and committed locally, not pushed or released. All 24 suites pass. Drawing, height, length, snapping, bridges, railway and interchange groups checked in Houdini 22 (VK viewer); the demo rendered in Karma XPU. Ctrl wheel not checked by hand. Road edit on Manhattan 20 s, target was 10 s. · 2026-12-22
- City 1.63: corner pieces lost at paving cells are fixed. `otls/metropolaris_city_1.63.hda` is rebuilt with the fix (local, untracked until release); all 24 suites pass on it (HYTHON). No live GUI check. · 2026-12-25

## Open items
- Surface GSplats remain opt-in. On the private close-up, three matched XPU runs gave median 33.85 s hybrid vs 32.57 s mesh while the aerial built. Trained MCMC splats, full aerial rendering and the 4K motion study remain unverified.
- Bring the full City suite (`validate_metropolaris.py`, at 1.46 in the private master) up to date with 1.58:
  with `METROPOLARIS_TEST_SLOW=2` it stops at line 472, "ground pad not colour coded" (regression or intended).

## Known issues
- A street drawn from some of the outer streets renames the blocks along that street, so their parcels are cut anew: up to 58 of about 450 lots in a 1050 x 900 m grid city (seen in City 1.65, same block names in 1.64). The districts stay. A fix changes lot IDs, which saved locks and overrides use.
- Release only from this checkout (`tools/release.py`); the private master cannot build a package.
