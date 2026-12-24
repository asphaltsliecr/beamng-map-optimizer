# BeamNG Map Optimizer

> **🎉 New update: v1.2 just dropped!** [Download it here](https://github.com/asphaltsliecr/beamng-map-optimizer/releases/latest)

<img width="700" alt="BeamNG Map Optimizer main window" src="https://github.com/user-attachments/assets/8073c0db-9116-4ab4-b081-1331a7a7ceae" />

Make heavy BeamNG.drive maps lighter by removing vegetation, shrinking large textures and cutting down extra detail.

Made by **khmah** and **Claude**. It was built to make huge MapNG maps run smoother, but it works on other maps too.

## What's new in v1.2

- **Rock detection:** remove small rocks, or all of them
- **Collision setting:** drive through bushes and rocks, or trees too
- **Remove stacked duplicates** and **Limit view distance** tweaks
- **Map list** button that shows the maps in your mods folder
- **Post-Optimization Message:** new animation after finishing making optimized map, with better ui
- Drag and drop a map anywhere on the window
- Extra tweaks sorted into groups
- Centered About panel with two columns and a scroll bar
- Fixed: broadleaf trees were mistaken for roads

## Features

- **Vegetation levels:** keep, light, medium, heavy, remove all, or set your own tree and bush amounts
- **Ground grass:** thinned along with bushes, or removed completely
- **Rocks:** keep all, remove small or remove all. Cliffs always stay
- **Collision:** Normal, Semi (bushes and small rocks) or Off (trees, bushes and all rocks)
- **Map loading:** click the map box, use **Map list** or drag and drop a zip
- **Texture limits:** 4096, 2048, 1024 or a custom size
- **Vegetation list:** search it and fix anything that was detected wrong
- **Map report:** object counts, large textures, big models and likely problems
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
| Turn off lamp shadows | Lamps still light up but don't cast shadows |
| Simpler water reflections | Turns off full reflections on water |
| Remove smoke and dust effects | Removes unnamed particle effects |
| Remove stacked duplicates | Removes unnamed objects sitting exactly on top of each other |
| Limit view distance to 2 km | Lowers the view distance on maps set higher |

## Download

1. Go to the [latest release](https://github.com/asphaltsliecr/beamng-map-optimizer/releases/latest).
2. Download and unzip `BeamNG.Optimizer.exe`.
3. Run it. You don't need Python.

The app isn't code-signed, so Windows may warn you about an unknown publisher. If you trust this download, choose **More info**, then **Run anyway**.

## How to use

1. Close BeamNG.

2. Pick your map zip with the map box or **Map list**, or drag it onto the window.

   <img width="600" alt="Choosing a map" src="https://github.com/user-attachments/assets/5d8fe5d6-c048-463b-ab99-2e490a055011" />

3. Choose a vegetation level, texture size, rock and collision settings, and any extra tweaks.

   <img width="260" alt="Optimization options" src="https://github.com/user-attachments/assets/3a62e4a7-c941-426d-a072-e8b8090c0424" />

4. Click **Make optimized map**.

   <img width="200" alt="Make optimized map button" src="https://github.com/user-attachments/assets/297d3f82-684e-4ad5-b0a0-4f23fcb282ae" />

5. Clear the cache in the BeamNG launcher, then load the map.

   <img width="500" alt="Clearing the cache and loading the map" src="https://github.com/user-attachments/assets/13cdd8cd-26ff-4e44-b040-180e7be44194" />

The map keeps its original name in the game's map list.

**BeamMP servers:** put the new zip in `Resources/Client` and remove the old one.

## Good to know

- Keep your own copy of any map you care about.
- Results depend on the map. Removing vegetation won't fix every performance problem.
- Old-format forest files can't be thinned.
- Very small custom texture sizes may break a map.
- The app looks for mods in `%LOCALAPPDATA%\BeamNG\BeamNG.drive\current\mods`. If you moved your user folder, turn off **Install to my mods folder** and copy the new zip over yourself. This switch turns back on each time you open the app.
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
