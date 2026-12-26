# Metropolaris status

Keep this file under 60 lines. Update it when a version is released or work starts or stops.

## Versions
- **1.65** [Water](REFERENCE.md#water-in-164), [one Roads tool](REFERENCE.md#roads-bridges-and-railways-in-163) and steady districts. Published as `v1.65` at `259b27c`; it includes 1.63 and 1.64. All 26 H22 suites passed (HYTHON). The verified GitHub download cooked 28 lots after installation. Water stills in Karma XPU. The 1.64 HUD was driven by script in a live viewer; no live GUI check of 1.65, no hand test of the Water tools. The next change to City goes into 1.66.
- **1.62** [Night Pull Assets and experimental surface GSplats](NIGHT_MODE.md). Published as `v1.62` at `1f27965`. All 21 H22 suites passed. The verified GitHub download cooked 28 lots after installation. Private Live v014 preserves all 23,143 transforms from v013. Night v004 verified in Karma XPU. Both HIPs reload with cache fallback. No live GUI check.
- **1.61** was a local milestone. Its Night Mode work is included in 1.62.
- City 1.61 includes [Night Mode](NIGHT_MODE.md) in Lookdev. Both HDAs built. All 20 public suites passed. Private 42-building XPU study verified. Live GUI brush check pending.
- **1.60** for Houdini 22.0.368 includes independent lighting masters, Fast Preview, Lookdev recovery and Render & Sample.
- Start with [Manhattan Aerial v012](../h22/Manhattan/Aerial/metropolaris_manhattan_live_v012.hip) in daylight, [Render v001](../h22/Look_Publish/metropolaris_render_v001.hip) or [Lighting v002](../h22/Look_Publish/metropolaris_lighting_v002.hip). See the [handoff](HANDOFF.md).
- v009 keeps the bounded dusk setup. Avoid full-light v008 for editing after a reported GPU timeout. Live viewport retest pending.

## Paths
- Code trunk is the root of this checkout on `main` (repo and folder `Metropolaris`). Find it with `git rev-parse --show-toplevel`.
- Private production scenes are in `h22/Manhattan/Night/` (ignored by Git). Old HDAs, scenes, releases and history are in the
  sibling folder `Metropolaris_archive`. Keep workstation paths in local notes.

## In progress

## Open items
- Surface GSplats remain opt-in. On the private close-up, three matched XPU runs gave median 33.85 s hybrid vs 32.57 s mesh while the aerial built. Trained MCMC splats, full aerial rendering and the 4K motion study remain unverified.
- Bring the full City suite (`validate_metropolaris.py`, at 1.46 in `Metropolaris_archive`) up to date with 1.58:
  with `METROPOLARIS_TEST_SLOW=2` it stops at line 472, "ground pad not colour coded" (regression or intended).

## Known issues
- Release only from this checkout (`tools/release.py`); the archive cannot build a package.
