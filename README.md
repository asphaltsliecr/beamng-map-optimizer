# BeamNG Map Optimizer

> **🎉 New update: v1.3 just dropped!** [Download it here](https://github.com/asphaltsliecr/beamng-map-optimizer/releases/latest)

<img width="700" alt="BeamNG Map Optimizer main window" src="https://github.com/user-attachments/assets/16ed1dbd-d56f-4797-a6b3-c4d59a125fc3" />

Make heavy BeamNG.drive maps lighter by removing vegetation, shrinking large textures and cutting down extra detail.

Made by **khmah** and **Claude**. It was built to make huge MapNG maps run smoother, but it works on other maps too.

## What's new in v1.3

- **Quick presets:** apply **Balanced**, **Max FPS** or **BeamMP Lite** in one click, or save your own presets
- **Batch queue:** drop several maps or pick them from **Map list**, then optimize them all with **Build all**
- **Live savings estimate:** see how much space a texture size limit saves and the expected zip size before you build
- **New Settings cog:** set CPU priority, turn on fast start or fast scan, and pick the GPU BeamNG.drive should use
- **Legacy `.forest.json` support:** old forest files are now counted and thinned too
- **Unused asset check:** the scan finds models and textures no level or script uses, with an optional cleanup toggle
- **Smarter vegetation list:** filter by category, click headers to sort, and your type changes are remembered per map
- **Full report export:** **Save report** now includes the settings used and the final results
- **Extra tweaks expanded:** remove volumetric fog, rain and snow effects, ambient sound emitters, and use maximum zip compression for BeamMP
- **Fixed:** the top-right **X** button now closes the app, and **Maximize** no longer breaks the layout

## Features

- **Quick presets:** Balanced, Max FPS, BeamMP Lite, plus your own saved presets
- **Batch queue:** optimize many maps with the same settings in one go
- **Vegetation levels:** keep, light, medium, heavy, remove all, or set your own tree and bush amounts
- **Ground grass:** thinned along with bushes, or removed completely
- **Rocks:** keep all, remove small or remove all. Cliffs always stay
- **Collision:** Normal, Semi (bushes and small rocks) or Off (trees, bushes and all rocks)
- **Map loading:** click the map box, use **Map list**, or drag and drop one or many zips
- **Texture limits:** 4096, 2048, 1024 or a custom size, with a live savings estimate
- **Vegetation list:** search it, filter it, sort it and fix anything that was detected wrong. Overrides are saved per map
- **Map report:** object counts, large textures, likely unused assets, big models and likely problems
- **Settings panel:** CPU priority, fast start, fast scan and the GPU preference for BeamNG.drive
- **Safety check:** the new zip is checked before your original is moved
- **Backups:** restore your original map from inside the app
- Removes leftover files such as `.psd` and `.blend` from the new zip

### Extra tweaks

These are all off until you turn them on.

| Tweak | What it does |
| --- | --- |
| Remove small clutter props | Removes things like trash, crates, barrels and benches |
| Remove road cracks and stains | Removes road wear decals such as cracks and skid marks |
| Simplify road curves | Uses less detail on road curves |
| Remove stacked duplicates | Removes unnamed objects sitting exactly on top of each other |
| Turn off lamp shadows | Lamps still light up but don't cast shadows |
| Simpler water reflections | Turns off full reflections on water |
| Remove volumetric fog | Removes volumetric fog volumes, which can boost GPU FPS |
| Remove smoke and dust effects | Removes unnamed particle effects |
| Remove rain and snow effects | Removes unnamed weather effects |
| Remove ambient sound emitters | Removes unnamed sound emitters |
| Remove likely unused models and textures | Removes assets no level, material or script refers to. Use with care |
| Limit view distance to 2 km | Lowers the view distance on maps set higher |
| Maximum zip compression (BeamMP) | Uses the highest zip compression for smaller BeamMP uploads |

## Settings

Click the **gear icon** next to the **i** button in the top-right corner.

- **CPU priority:** Low, Normal, Above or High. Changes the optimizer's process priority right away.
- **Fast start and no animations:** skips the loading screen blend and the finish animation.
- **Fast scan:** skips the unused asset check during the map scan.
- **Graphics and GPU:** shows the graphics adapters Windows reports and lets you set the Windows GPU preference for **BeamNG.drive** (System default, High performance or Power saving). It finds your Steam copy automatically, or you can click **Locate BeamNG.drive.exe**. Restart BeamNG to apply the change.

The optimizer runs on the CPU. The GPU setting applies to BeamNG.drive, so the game uses the GPU you pick.

## Download

1. Go to the [latest release](https://github.com/asphaltsliecr/beamng-map-optimizer/releases/latest).
2. Download and unzip `BeamNG.Optimizer.exe`.
3. Run it. You don't need Python.

The app isn't code-signed, so Windows may warn you about an unknown publisher. If you trust this download, choose **More info**, then **Run anyway**.

## How to use

1. Close BeamNG.

2. Pick your map zip with the map box or **Map list**, or drag it onto the window. Drop several zips to add the extra ones to the batch queue.

   <img width="600" alt="Choosing a map" src="https://github.com/user-attachments/assets/5d8fe5d6-c048-463b-ab99-2e490a055011" />

3. Pick a quick preset, or choose a vegetation level, texture size, rock and collision settings, and any extra tweaks. The stats line shows the estimated savings for the texture size you pick.

   <img width="260" alt="Optimization options" src="https://github.com/user-attachments/assets/3a62e4a7-c941-426d-a072-e8b8090c0424" />

4. Click **Make optimized map**, or use **Build all** to optimize every map in the batch queue.

   <img width="200" alt="Make optimized map button" src="https://github.com/user-attachments/assets/297d3f82-684e-4ad5-b0a0-4f23fcb282ae" />

5. Clear the cache in the BeamNG launcher, then load the map.

   <img width="500" alt="Clearing the cache and loading the map" src="https://github.com/user-attachments/assets/13cdd8cd-26ff-4e44-b040-180e7be44194" />

The map keeps its original name in the game's map list.

**BeamMP servers:** put the new zip in `Resources/Client` and remove the old one.

## Good to know

- Keep your own copy of any map you care about.
- Results depend on the map. Removing vegetation won't fix every performance problem.
- Legacy `.forest.json` files are thinned too. Binary `.forest` files can't be edited.
- **Remove likely unused models and textures** is a guess based on file references. Test the map after using it.
- Very small custom texture sizes may break a map.
- The window has a fixed size, so the layout stays clean. **Maximize** still works.
- The app looks for mods in `%LOCALAPPDATA%\BeamNG\BeamNG.drive\current\mods`. If you moved your user folder, turn off **Install to my mods folder** and copy the new zip over yourself. This switch turns back on each time you open the app.
- Your settings, custom presets, per-map type overrides and the BeamNG.drive path are stored in `%USERPROFILE%\.beamng_map_optimizer.json`.
- Ask the map's author before sharing an optimized copy of their map.

## Run or build from source

You need Windows and Python 3.

```
py -m pip install pillow tkinterdnd2 pyinstaller
py beamng_map_optimizer.pyw
py -m PyInstaller --onefile --windowed --collect-all tkinterdnd2 --name "BeamNG Optimizer" beamng_map_optimizer.pyw
```

## Found a bug?

Open an issue with the map's name, your settings, a screenshot and your `beamng.log`.

---

This is an unofficial fan-made tool. It isn't affiliated with or endorsed by BeamNG GmbH or the BeamMP team.
