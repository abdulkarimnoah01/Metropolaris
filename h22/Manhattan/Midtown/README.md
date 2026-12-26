# Manhattan Live v017 · Midtown

![Camera 3 with the kits connected](../../../docs/images/manhattan_live_v017.webp)

Open [v017](metropolaris_manhattan_live_v017.hip) in Houdini 22.0.368 with City 1.64 (a development build, in `otls/`).
Keep it in this folder: it reads the [street plan](../../../fixtures/manhattan.geojson) by a relative path. The first cook
takes about a minute.

- 23,143 buildings, 70 model assignments and 340 lots set by hand.
- `/cameras/camera3` is the picture above. `Midtown_Aerial`, `Fifth_34th` and `Crosswalk` are under `/World/Cameras`.
- `DaySun` and `DaySky` light the scene: a clear low sun and Karma's physical sky.
- The haze is in **Atmosphere** on the City node, the sea in **Water**.
- `facade_look` holds the facade tones: stone, glass, red brick and the Empire State crown. It needs the kits.

## Without the kits

![Camera 3 as massing](../../../docs/images/manhattan_live_v017_massing.webp)

The scene opens as massing blocks. It contains no licensed models, textures, HDRIs or caches.

## Connect your kits

Set **KitBash Root** on `/stage/Metropolaris` to the parent of your USD folders. Each kit keeps its original USD filenames,
materials and textures.

| Folder under KitBash Root | Example |
| --- | --- |
| `Manhattan/Manhattan` | `KB3D_MIM_Skyscraper_C.usdc` |
| `Tokyo/Assets` | `KB3D_NTO_BldgLG_H.usdc` |
| `london kitbash/Assets` | `KB3D_LND_BldgLGSkyscraper_E.usdc` |
| `EveryCity` | `KB3D_EVC_TowerCrystal.usdc` |

With a kit missing, its lots take the closest model you have. Leave **Deploy** alone to keep the assignments. Save your
own edits outside the repository so your paths stay private.

The picture above also has two faint mist volumes from an asset that is not part of this repository.

The map is © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), Open Database License.
