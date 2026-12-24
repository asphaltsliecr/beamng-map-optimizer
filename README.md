# BeamNG Map Optimizer

Make heavy BeamNG.drive and BeamMP maps lighter by removing vegetation and shrinking large textures.

Made by **khmah**. Powered by Claude: the app was built with its help, and doesn't use AI while running.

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
2. Download the zip and unzip it.
3. Run `BeamNG Map Optimizer.exe`. You don't need Python.

The app isn't code-signed, so Windows may warn you about an unknown publisher. If you trust this download, choose **More info**, then **Run anyway**.

## How to use

1. Close BeamNG.
2. Pick your map zip.
3. Choose a vegetation level and texture size.
4. Click **Make optimized map**.
5. Clear the cache in the BeamNG launcher, then load the map.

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
py -m PyInstaller --onefile --windowed --name "BeamNG Map Optimizer" beamng_map_optimizer.pyw
```

## Found a bug?

Open an issue with the map's name, your settings, a screenshot and your `beamng.log`.

---

This is an unofficial fan-made tool. It isn't affiliated with or endorsed by BeamNG GmbH or the BeamMP team.
