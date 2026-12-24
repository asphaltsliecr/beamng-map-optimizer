# BeamNG Map Optimizer

<img width="700" alt="BeamNG Map Optimizer window" src="https://github.com/user-attachments/assets/77429ca9-67aa-4e1d-bd72-7565e91552a6" />

Make heavy BeamNG.drive and BeamMP maps lighter by removing vegetation and shrinking large textures.

Made by **khmah** and **Claude**: this was made for making huge MapNG maps smoother/run, but works for any map.

## Features

- **Vegetation levels:** keep, light, medium, heavy, remove all, or set your own tree and bush amounts
- **Ground grass:** thinned along with bushes, or removed completely
- **Texture limits:** 4096, 2048, 1024 or a custom size
- **Vegetation list:** search it and fix anything that was detected wrong
- **Map report:** object counts, large textures and likely problems
- **Safety check:** the new zip is checked before your original is moved
- **Backups:** restore your original map from inside the app
- Removes leftover files such as `.psd` and `.blend` from the new zip

## Download

1. Go to the **Releases** page of this repository.
2. Download `BeamNG Optimizer.exe`.
3. Run it. You don't need Python.

The app isn't code-signed, so Windows may warn you about an unknown publisher. If you trust this download, choose **More info**, then **Run anyway**.

## How to use

1. Close BeamNG.

2. Pick your map zip.

   <img width="600" alt="Choosing a map" src="https://github.com/user-attachments/assets/5d8fe5d6-c048-463b-ab99-2e490a055011" />

3. Choose a vegetation level and texture size.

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
- The app looks for mods in `%LOCALAPPDATA%\BeamNG\BeamNG.drive\current\mods`. If you moved your user folder, turn off **Install to my mods folder** and copy the new zip over yourself.
- Ask the map's author before sharing an optimized copy of their map.

## Run or build from source

You need Windows and Python 3.

```
py -m pip install pillow pyinstaller
py beamng_map_optimizer.pyw
py -m PyInstaller --onefile --windowed --name "BeamNG Optimizer" beamng_map_optimizer.pyw
```

## Found a bug?

Open an issue with the map's name, your settings, a screenshot and your `beamng.log`.

---

This is an unofficial fan-made tool. It isn't affiliated with or endorsed by BeamNG GmbH or the BeamMP team.
