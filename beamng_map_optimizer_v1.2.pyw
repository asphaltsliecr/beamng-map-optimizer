#!/usr/bin/env python3
"""BeamNG / BeamMP Map Optimizer. Double-click to open the window."""
import importlib
import io
import json
import math
import os
import queue
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import webbrowser
import zipfile
import zlib
from collections import Counter
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD  # drag and drop
except ImportError:
    TkinterDnD = None

Image = None


def load_pillow():
    global Image
    try:
        from PIL import Image as module
        module.MAX_IMAGE_PIXELS = None
        Image = module
    except ImportError:
        Image = None


load_pillow()

HOME = os.path.expanduser("~")
MODS = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.join(HOME, "AppData", "Local"),
                    "BeamNG", "BeamNG.drive", "current", "mods")
BACKUPS = os.path.join(HOME, "BeamNG map backups")
MARK = b"made-by-beamng-map-optimizer"
VERSION = "1.2"
GITHUB = "https://github.com/asphaltsliecr/beamng-map-optimizer/blob/main/README.md"

# shown in the About panel: add a line here when you change something
WHATS_NEW = (
    "About panel is centered, with two columns and a scroll bar",
    "Rock detection (remove small rocks, or all of them)",
    "Collision can be set to Semi or Off",
    "Remove stacked duplicate objects",
    "Fixed: broadleaf trees were mistaken for roads",
    "Limit view distance, under Extra tweaks",
    "Map list button shows the maps in your mods folder",
    "Click the map box to open your mods folder, or drop a map in",
    "Drag and drop a map anywhere on the window to load it",
    "A glowing drop zone appears while you drag a file over",
    "Lamp shadow, water reflection and effect options",
    "Extra tweaks in groups, with a toggle-all button",
    "New loading screen that waits until everything is ready",
    "Install to my mods folder is on by default",
    "Buttons and switches push down when clicked",
    "Full-height scroll bar for the optimization levels",
)
HOW_IT_WORKS = (
    "Thins trees, bushes and ground grass to the level you pick. Rocks and fences never count as vegetation.",
    "Shrinks large textures and can clear clutter props and road wear.",
    "Builds a new zip and runs a safety check. Your original map's contents are never edited.",
)

# share of each kind that stays; gc = (grass density, grass draw distance)
MODES = {
    "keep":   dict(label="Leave vegetation alone (textures only)", tree=1, plant=1, unknown=1, gc=None),
    "light":  dict(label="Light: keep 80% of trees, 50% of bushes", tree=.8, plant=.5, unknown=1, gc=(.7, .9)),
    "medium": dict(label="Medium: keep 60% of trees, 30% of bushes", tree=.6, plant=.3, unknown=1, gc=(.5, .75)),
    "heavy":  dict(label="Heavy: keep 40% of trees, 10% of bushes", tree=.4, plant=.1, unknown=1, gc=(.3, .6)),
    "none":   dict(label="REMOVE ALL VEGETATION", tree=0, plant=0, unknown=0, gc=(0, 0)),
}
TEXTURES = {"Keep original": None, "Max 4096 px": 4096, "Max 2048 px": 2048, "Max 1024 px": 1024}
KINDS = {"tree": "Tree", "plant": "Bush / grass", "rock": "Rock", "solid": "Solid (fence, cliff...)", "unknown": "Unknown"}

# rocks have their own setting. Anything that also looks man-made stays solid.
ROCK = re.compile(r"rock(?!et)|boulder|pebble|(?<!cobble)(?<!key)(?<!mile)(?<!head)(?<!grave)(?<!tomb)(?<!flag)stone(?!work)")
NOT_ROCK = ("bench", "stair", "step", "arch", "statue", "barn", "church", "tower", "ruin", "tunnel", "dam", "pier",
            "monument", "fountain", "floor", "tile", "brick", "shed", "castle", "cottage")
BIG = ("boulder", "large", "big", "huge", "giant", "outcrop", "mountain")
BIG_SCALE = 2  # a rock stretched this much counts as big

# "solid" is checked first and never removed
SOLID = ("fence", "rail", "barrier", "guard", "wall", "post", "pole", "sign", "light", "lamp",
         "cone", "tire", "tyre", "build", "house", "bridge",
         "cliff", "road", "street", "curb", "kerb", "marker", "wire", "pipe", "prop_")
PLANTS = ("grass", "bush", "shrub", "fern", "weed", "flower", "plant", "reed", "clover", "ivy",
          "undergrowth", "sapling", "foliage", "nettle", "bramble", "heather", "tuft", "cattail")
TREES = ("tree", "pine", "oak", "birch", "spruce", "maple", "palm", "cypress", "cedar", "beech",
         "aspen", "poplar", "willow", "eucalyptus", "conifer", "juniper", "redwood", "sequoia",
         "olive", "forest_")
SHORT_TREES = {"fir", "ash", "elm", "yew"}
JUNK_EXT = (".blend", ".blend1", ".blend2", ".psd", ".xcf", ".max", ".fbx", ".bak", ".tmp", ".kra",
            ".spp", ".sbs", ".ztl")
JUNK_NAMES = ("thumbs.db", "desktop.ini", ".ds_store")


class Cancelled(Exception):
    pass


def classify(name, shape=""):
    text = name.lower()
    if shape:
        text += " " + " ".join(shape.replace("\\", "/").lower().split("/")[-2:])
    text = text.replace("broad", "")  # "broadleaf" is not a road
    if any(w in text for w in SOLID):
        return "solid"
    plant = any(w in text for w in PLANTS)
    tree = any(w in text for w in TREES) or bool(SHORT_TREES & set(re.split(r"[^a-z]+", text)))
    if ROCK.search(text):  # mixed names like "rock_grass" are left alone, to be safe
        return "solid" if plant or tree or any(w in text for w in NOT_ROCK) else "rock"
    return "plant" if plant else "tree" if tree else "unknown"


def is_big(name, shape="", obj=None):
    text = f"{name} {stem(str(shape))}".lower()
    if any(w in text for w in BIG):
        return True
    scale = (obj or {}).get("scale", 1)
    try:
        return max(map(float, scale if isinstance(scale, list) else [scale])) >= BIG_SCALE
    except (TypeError, ValueError):
        return True  # can't tell, so keep it


def share(mode, kind, rocks="keep", big=False):
    """How much of this kind stays, from 0 to 1."""
    if kind == "rock":
        return int(rocks == "keep" or (rocks == "small" and big))
    return 1 if kind == "solid" else MODES[mode][kind]


def no_collision(kind, big, level):
    if level == "ghost":
        return kind in ("tree", "plant", "rock")
    return level == "small" and (kind == "plant" or (kind == "rock" and not big))


def spot(obj):
    """Two objects with the same spot are stacked exactly on top of each other."""
    if "pos" not in obj and "position" not in obj:
        return None
    return json.dumps([obj.get(k) for k in ("type", "shapeName", "pos", "position", "rotationMatrix", "scale")])


def mb(n):
    return f"{n / 1048576:,.1f} MB"


def is_junk(path):
    p = path.lower()
    return p.endswith(JUNK_EXT) or p.rsplit("/", 1)[-1] in JUNK_NAMES


def lines_of(zf, info):
    with zf.open(info) as raw:
        yield from io.BufferedReader(raw, 1 << 20)


def parse(line):
    try:
        obj = json.loads(line.decode("utf-8-sig").strip().rstrip(","))
        return obj if isinstance(obj, dict) else None
    except (ValueError, UnicodeDecodeError):
        return None


def chosen(line, keep):
    return (zlib.crc32(line.strip()) % 10000) < keep * 10000


# ------------------------------------------------------------------ textures

def dds_info(head):
    if len(head) < 128 or head[:4] != b"DDS ":
        return None
    u = lambda off: struct.unpack_from("<I", head, off)[0]
    h, w, mips, pf_flags, fourcc, bits, caps2 = u(12), u(16), u(28), u(80), head[84:88], u(88), u(112)
    data, block, bpp, simple = 128, 0, 0, not caps2 & (0x200 | 0x200000)
    if pf_flags & 0x4:
        if fourcc == b"DX10" and len(head) >= 148:
            data, fmt = 148, u(128)
            if u(140) > 1 or u(136) & 0x4:
                simple = False
            if fmt in (70, 71, 72, 79, 80, 81):
                block = 8
            elif 73 <= fmt <= 78 or 82 <= fmt <= 84 or 94 <= fmt <= 99:
                block = 16
            elif fmt in (27, 28, 29, 87, 88, 90, 91, 92, 93):
                bpp = 4
        elif fourcc in (b"DXT1", b"ATI1", b"BC4U", b"BC4S"):
            block = 8
        elif fourcc in (b"DXT2", b"DXT3", b"DXT4", b"DXT5", b"ATI2", b"BC5U", b"BC5S"):
            block = 16
    elif bits in (8, 16, 24, 32):
        bpp = bits // 8
    return dict(w=w, h=h, mips=max(mips, 1), block=block, bpp=bpp, data=data, simple=simple)


def level_bytes(w, h, block, bpp):
    if block:
        return max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * block
    return w * h * bpp


def shrink_dds(blob, limit):
    info = dds_info(blob[:148])
    if not info or not info["simple"] or not (info["block"] or info["bpp"]):
        return None
    w, h, mips, block, bpp = info["w"], info["h"], info["mips"], info["block"], info["bpp"]
    offset = info["data"]
    while max(w, h) > limit and mips > 1:
        nw, nh = max(1, w // 2), max(1, h // 2)
        if block and (nw % 4 or nh % 4):
            break
        offset += level_bytes(w, h, block, bpp)
        w, h, mips = nw, nh, mips - 1
    if offset == info["data"] or offset >= len(blob):
        return None
    head = bytearray(blob[:info["data"]])
    struct.pack_into("<II", head, 12, h, w)
    flags = struct.unpack_from("<I", head, 8)[0]
    if flags & 0x80000:
        struct.pack_into("<I", head, 20, level_bytes(w, h, block, bpp))
    elif flags & 0x8:
        struct.pack_into("<I", head, 20, w * bpp if bpp else max(1, (w + 3) // 4) * block)
    struct.pack_into("<I", head, 28, mips)
    return bytes(head) + blob[offset:]


def shrink_png(blob, limit):
    if Image is None:
        return None
    try:
        img = Image.open(io.BytesIO(blob))
        if img.mode not in ("RGB", "RGBA", "L", "LA") or max(img.size) <= limit:
            return None
        w, h = img.size
        while max(w, h) > limit:
            w, h = max(1, w // 2), max(1, h // 2)
        out = io.BytesIO()
        img.resize((w, h), Image.LANCZOS).save(out, "PNG")
        return out.getvalue()
    except Exception:
        return None  # unreadable picture: keep the original


def stem(path):
    return path.replace("\\", "/").rsplit("/", 1)[-1].split(".")[0].lower()


def terrain_textures(zf):
    """Terrain textures must keep matching sizes, so find them and leave them alone."""
    keep = set()
    for info in zf.infolist():
        if not info.filename.lower().endswith(("materials.json", ".cs")):
            continue
        text = zf.read(info).decode("utf-8", "replace")
        if "TerrainMaterial" not in text:
            continue
        try:
            blocks = [json.dumps(e) for e in json.loads(text).values()
                      if isinstance(e, dict) and str(e.get("class", "")).startswith("TerrainMaterial")]
        except (ValueError, AttributeError):
            blocks = [text]
        for block in blocks:
            keep.update(stem(s) for s in re.findall(r'"([^"\n]+)"', block) if "/" in s or "." in s)
    return keep


def may_shrink(path, terrain):
    low = path.lower()
    return not (any(w in low for w in ("terrain", "preview", "minimap", "/ui/")) or stem(low) in terrain)


def forest_shapes(zf):
    shapes = {}
    for info in zf.infolist():
        if info.filename.lower().endswith("manageditemdata.json"):
            try:
                for key, e in json.loads(zf.read(info).decode("utf-8-sig")).items():
                    if isinstance(e, dict):
                        shapes[e.get("internalName", key)] = e.get("shapeFile", "")
            except (ValueError, AttributeError):
                pass
    return shapes


# ------------------------------------------------------------------ analyze

def analyze(path, progress, cancel):
    out = []
    say = out.append
    with zipfile.ZipFile(path) as zf:
        files = [i for i in zf.infolist() if not i.is_dir()]
        total_bytes = sum(i.file_size for i in files) or 1
        say(f"Map: {os.path.basename(path)}")
        say(f"Zip size: {mb(os.path.getsize(path))}   Unpacked: {mb(total_bytes)}")

        shapes = forest_shapes(zf)
        forest, covers, static_all, static_veg, memory, big, done = Counter(), [], 0, 0, 0, [], 0
        old_forest, models = 0, 0
        roads, dupes = 0, 0
        for i in files:
            if cancel.is_set():
                raise Cancelled
            progress(done / total_bytes, i.filename)
            done += i.file_size
            low = i.filename.lower()
            if low.endswith(".forest4.json"):
                seen = set()
                for line in lines_of(zf, i):
                    obj = parse(line) if line.strip() else None
                    if obj and "type" in obj:
                        forest[str(obj["type"])] += 1
                        key = spot(obj)
                        if key:
                            dupes += key in seen
                            seen.add(key)
            elif low.endswith((".forest", ".forest.json")):
                old_forest += 1
            elif low.endswith("items.level.json"):
                for line in lines_of(zf, i):
                    obj = parse(line)
                    if not obj:
                        continue
                    if obj.get("class") == "TSStatic":
                        static_all += 1
                        static_veg += classify("", str(obj.get("shapeName", ""))) in ("tree", "plant")
                    elif obj.get("class") == "DecalRoad":
                        roads += 1
                    elif obj.get("class") == "GroundCover":
                        covers.append(obj)
            elif low.endswith((".dae", ".cdae", ".dts")):
                models += i.file_size
            elif low.endswith((".dds", ".png")):
                with zf.open(i) as f:
                    head = f.read(148)
                w = h = 0
                if low.endswith(".dds"):
                    d = dds_info(head)
                    if d:
                        w, h = d["w"], d["h"]
                        memory += level_bytes(w, h, d["block"] or (0 if d["bpp"] else 16), d["bpp"]) * 4 // 3
                elif head[:8] == b"\x89PNG\r\n\x1a\n" and len(head) >= 24:
                    w, h = struct.unpack(">II", head[16:24])
                    memory += w * h * 4 * 4 // 3
                if max(w, h) > 2048:
                    big.append((i.file_size, w, h, i.filename))

        total = sum(forest.values())
        say(f"\nForest (vegetation/scatter) objects: {total:,}")
        say(f"Individually placed objects: {static_all:,}  (trees/plants among them: {static_veg:,})")
        say(f"Ground grass layers: {len(covers)}")
        say(f"3D models: {mb(models)}")
        say(f"Road decals: {roads:,}")
        shapes_by_size = [i for i in files if i.filename.lower().endswith((".dae", ".cdae", ".dts"))]
        for i in sorted(shapes_by_size, key=lambda x: -x.file_size)[:8]:
            say(f"  {mb(i.file_size):>10}  {i.filename}")
        say(f"Textures over 2048 px: {len(big)}")
        for size, w, h, n in sorted(big, reverse=True)[:8]:
            say(f"  {w}x{h}  {mb(size)}  {n}")
        say(f"Rough memory if every texture loads at once: {mb(memory)}")
        say("\n10 biggest files:")
        for i in sorted(files, key=lambda x: -x.file_size)[:10]:
            say(f"  {mb(i.file_size):>10}  {i.filename}")

        types = [(n, c, classify(n, shapes.get(n, ""))) for n, c in forest.most_common()]
        say("\nForest types:")
        for n, c, k in types:
            say(f"  {c:>9,}  {k:8} {n}")

        rock_total = sum(c for _, c, k in types if k == "rock")
        found = []
        if rock_total:
            found.append(f"{rock_total:,} rocks found. See the Rocks setting.")
        if dupes:
            found.append(f"{dupes:,} stacked duplicate forest objects. 'Remove stacked duplicates' fixes this.")
        if old_forest:
            found.append(f"{old_forest} old-format forest files. This app can NOT remove what is in them.")
        if total > 300_000:
            found.append(f"{total:,} forest objects is a lot. Thinning or removing should help.")
        if static_all > 8_000:
            found.append(f"{static_all:,} individually placed objects. These are heavy.")
        if memory > 6 * 1024 ** 3:
            found.append("Textures alone could use over 6 GB. Set textures to 1024 or 2048.")
        if models > 1024 ** 3:
            found.append("Over 1 GB of 3D models. First load will be slow whatever you remove.")
        say("\nLikely problems:")
        out.extend("  - " + f for f in (found or ["Nothing obvious from counts and sizes."]))
    return "\n".join(out), types, {n for n, _, _ in types if is_big(n, shapes.get(n, ""))}


# ------------------------------------------------------------------ optimize

def optimize(path, dest, mode, max_tex, kinds, progress, cancel):
    settings = MODES[mode]
    stats = Counter()
    tmp = dest + ".part"
    try:
        with zipfile.ZipFile(path) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
            dst.comment = MARK
            files = [i for i in src.infolist() if not i.is_dir()]
            for folder in (i for i in src.infolist() if i.is_dir()):
                dst.writestr(folder, b"")
            shapes, terrain = forest_shapes(src), terrain_textures(src)
            total = sum(i.file_size for i in files) or 1
            done = 0

            def kind_of(name):
                return kinds.get(name) or classify(name, shapes.get(name, ""))

            rocks, collision = settings.get("rocks", "keep"), settings.get("collision", "normal")
            scaled = set()  # forest types with at least one stretched item
            if rocks != "keep" or collision != "normal":
                for i in files:
                    if i.filename.lower().endswith(".forest4.json"):
                        for line in lines_of(src, i):
                            if cancel.is_set():
                                raise Cancelled
                            obj = parse(line)
                            if obj and is_big("", "", obj):
                                scaled.add(str(obj.get("type")))

            for i in files:
                if cancel.is_set():
                    raise Cancelled
                progress(done / total, i.filename)
                done += i.file_size
                low = i.filename.lower()
                if is_junk(low):
                    stats["junk files removed"] += 1
                    continue
                entry = zipfile.ZipInfo(i.filename, i.date_time)
                entry.compress_type = zipfile.ZIP_DEFLATED

                if (mode == "none" or collision != "normal") and low.endswith("manageditemdata.json"):
                    # unload models that are no longer placed, and switch collision off
                    try:
                        data = json.loads(src.read(i).decode("utf-8-sig"))
                        kept = {}
                        for key, e in data.items():
                            if isinstance(e, dict):
                                name = e.get("internalName", key)
                                kind = kind_of(name)
                                big = name in scaled or is_big(name, e.get("shapeFile", ""))
                                if mode == "none" and not share(mode, kind, rocks, big):
                                    stats["object types unloaded"] += 1
                                    continue
                                if no_collision(kind, big, collision):
                                    e["collidable"] = False
                                    stats["forest types made drive-through"] += 1
                            kept[key] = e
                        dst.writestr(entry, json.dumps(kept, indent=1))
                        continue
                    except (ValueError, AttributeError):
                        pass

                if low.endswith((".forest4.json", "items.level.json")):
                    is_forest = low.endswith(".forest4.json")
                    seen = set()
                    with tempfile.SpooledTemporaryFile(max_size=32 << 20) as buf:
                        for line in lines_of(src, i):
                            if cancel.is_set():
                                raise Cancelled
                            obj = parse(line) if line.strip() else None
                            cls = obj.get("class") if obj else None
                            if settings.get("dupes") and obj and not obj.get("name") \
                                    and (cls == "TSStatic" or (is_forest and "type" in obj)):
                                key = spot(obj)
                                if key in seen:
                                    stats["stacked duplicates removed"] += 1
                                    continue
                                if key:
                                    seen.add(key)
                            if cls in THINNED:
                                line = thin_object(obj, line, settings, stats)
                                if line is None:
                                    continue
                            if obj and is_forest and "type" in obj:
                                name = str(obj["type"])
                                kind = kind_of(name)
                                big = is_big(name, shapes.get(name, ""), obj)
                                if not chosen(line, share(mode, kind, rocks, big)):
                                    stats["rocks removed" if kind == "rock" else "forest objects removed"] += 1
                                    continue
                            elif cls == "TSStatic":
                                model = str(obj.get("shapeName", ""))
                                kind, big = classify("", model), is_big("", model, obj)
                                named = bool(obj.get("name"))  # scripts may use named objects
                                if kind in ("tree", "plant") and (mode == "none" or not named) \
                                        and not chosen(line, share(mode, kind)):
                                    stats["placed trees/plants removed"] += 1
                                    continue
                                if kind == "rock" and not named and not share(mode, kind, rocks, big):
                                    stats["placed rocks removed"] += 1
                                    continue
                                if not named and no_collision(kind, big, collision) \
                                        and obj.get("collisionType") != "None":
                                    obj["collisionType"] = "None"
                                    line = rewrite(obj)
                                    stats["placed objects made drive-through"] += 1
                            elif cls == "GroundCover" and (settings["gc"] or settings.get("no_grass")):
                                if mode == "none" or settings.get("no_grass"):
                                    stats["ground grass layers removed"] += 1
                                    continue
                                line = tune_cover(obj, *settings["gc"])
                                stats["ground grass layers thinned"] += 1
                            buf.write(line)
                        empty = buf.tell() == 0
                        buf.seek(0)
                        if not (is_forest and empty):
                            with dst.open(entry, "w", force_zip64=i.file_size > 1 << 30) as w:
                                shutil.copyfileobj(buf, w, 1 << 20)
                    continue

                if max_tex and low.endswith((".dds", ".png")) and may_shrink(i.filename, terrain):
                    blob = src.read(i)
                    new = (shrink_dds if low.endswith(".dds") else shrink_png)(blob, max_tex)
                    if new is not None:
                        stats["textures shrunk"] += 1
                    dst.writestr(entry, new if new is not None else blob)
                    continue

                with src.open(i) as r, dst.open(entry, "w", force_zip64=i.file_size > 1 << 30) as w:
                    shutil.copyfileobj(r, w, 1 << 20)
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return stats


CLUTTER = ("trash", "garbage", "litter", "debris", "rubble", "pallet", "crate", "barrel", "bottle",
           "bench", "chair", "bucket", "pebble", "clutter", "newspaper")
WEAR = ("crack", "stain", "skid", "patch", "damage", "rubber", "leak", "wear", "grunge", "tread", "tiremark")


LIGHTS = ("PointLight", "SpotLight")
WATER = ("WaterPlane", "WaterBlock", "River")
THINNED = ("TSStatic", "DecalRoad", "ParticleEmitterNode", "LevelInfo") + LIGHTS + WATER
VIEW_LIMIT = 2000  # metres
REVEAL, FADE = .9, .2  # seconds for the About lines to all start, and to fade in


def rewrite(obj):
    return (json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def thin_object(obj, line, settings, stats):
    """Props, road decals, lamps, water and effects. Returns the line to keep, or None to drop it."""
    cls = obj["class"]
    if cls == "LevelInfo":  # only ever lowers the distance
        try:
            far = float(obj.get("visibleDistance", 0))
        except (TypeError, ValueError):
            return line
        if settings.get("distance") and far > VIEW_LIMIT:
            obj["visibleDistance"] = VIEW_LIMIT
            stats["view distance limited"] += 1
            return rewrite(obj)
        return line
    if cls == "ParticleEmitterNode":
        if settings.get("particles") and not obj.get("name"):  # named ones may be used by scripts
            stats["particle effects removed"] += 1
            return None
        return line
    for option, classes, field, note in (("lights", LIGHTS, "castShadows", "lamp shadows turned off"),
                                         ("water", WATER, "fullReflect", "water reflections simplified")):
        if cls in classes:
            if settings.get(option) and obj.get(field, True) not in (False, 0, "0", "false"):
                obj[field] = False
                stats[note] += 1
                return rewrite(obj)
            return line
    if obj["class"] == "TSStatic":
        model = stem(str(obj.get("shapeName", "")))
        if settings.get("clutter") and not obj.get("name") and any(w in model for w in CLUTTER):
            stats["clutter props removed"] += 1
            return None
        return line
    try:
        drivable = float(obj.get("drivability", -1)) > 0
        angle = float(obj.get("breakAngle", 3))
    except (TypeError, ValueError):
        return line
    if settings.get("wear") and not drivable and any(w in str(obj.get("material", "")).lower() for w in WEAR):
        stats["road wear decals removed"] += 1
        return None
    if settings.get("curves") and not obj.get("improvedSpline") and angle < 6:
        obj["breakAngle"] = 6
        stats["road curves simplified"] += 1
        return (json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")
    return line


def tune_cover(obj, density, distance):
    for key, factor in (("maxElements", density), ("radius", distance),
                        ("dissolveRadius", distance), ("shapeCullRadius", distance)):
        if key in obj:
            try:
                value = float(obj[key]) * factor
                obj[key] = int(value) if key == "maxElements" else round(value, 2)
            except (TypeError, ValueError):
                pass
    obj["shapesCastShadows"] = False
    obj["reflectScale"] = 0
    return (json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


# ------------------------------------------------------------------ files

def level_names(path):
    """Names of the maps inside a zip (empty if it is not a map)."""
    try:
        with zipfile.ZipFile(path) as z:
            return {p[1] for p in (n.split("/") for n in z.namelist())
                    if len(p) > 2 and p[0].lower() == "levels"
                    and (p[2].lower() in ("info.json", "main", "forest") or p[-1].endswith(".mis"))}
    except (OSError, zipfile.BadZipFile):
        return set()


def is_ours(path):
    try:
        with zipfile.ZipFile(path) as z:
            return z.comment == MARK
    except (OSError, zipfile.BadZipFile):
        return False


def inside(path, folder):
    path, folder = (os.path.normcase(os.path.abspath(p)) for p in (path, folder))
    return path.startswith(folder + os.sep)


def free_name(path, may_replace=lambda p: False):
    base, ext = os.path.splitext(path)
    n, result = 2, path
    while os.path.exists(result) and not may_replace(result):
        result = f"{base}_{n}{ext}"
        n += 1
    return result


def output_path(source, install):
    if install and os.path.isdir(MODS):
        folder = MODS
    elif inside(source, MODS):
        folder = os.path.join(HOME, "BeamNG optimized maps")
    else:
        folder = os.path.dirname(os.path.abspath(source))
    base = os.path.splitext(os.path.basename(source))[0]
    base = re.sub(r"_optimized(_\d+)?$", "", base)
    same = lambda p: os.path.abspath(p) == os.path.abspath(source)
    return free_name(os.path.join(folder, base + "_optimized.zip"),
                     lambda p: is_ours(p) and not same(p))


def check_map(source, built):
    with zipfile.ZipFile(built) as z:
        damaged = z.testzip()
    if damaged or level_names(source) - level_names(built):
        os.remove(built)
        raise ValueError("The new map failed its safety check, so it was deleted. Your original was not touched.")


def restore(backup):
    """Put an original back into mods and set aside optimized copies of the same map."""
    names, aside = level_names(backup), os.path.join(HOME, "BeamNG optimized maps")
    for folder in (MODS, os.path.join(MODS, "repo")):
        if os.path.isdir(folder):
            for name in os.listdir(folder):
                other = os.path.join(folder, name)
                if name.lower().endswith(".zip") and is_ours(other) and names & level_names(other):
                    os.makedirs(aside, exist_ok=True)
                    shutil.move(other, free_name(os.path.join(aside, name)))
    os.makedirs(MODS, exist_ok=True)
    dest = free_name(os.path.join(MODS, os.path.basename(backup)))
    shutil.move(backup, dest)
    return dest


def open_folder(path):
    os.makedirs(path, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(path)
    else:
        subprocess.Popen(["xdg-open", path])


# ------------------------------------------------------------------ window

BG, CARD, FIELD, LINE = "#101318", "#1a1e26", "#252a35", "#343b49"
TEXT, DIM, ACCENT, TINT = "#f2f4f8", "#9aa3b5", "#ff7a1a", "#35261c"
GOOD, BAD = "#4ccf8a", "#ff6464"
FONT = "Segoe UI"
SCALE = 1.0
CHOICES = {
    "keep": ("Keep all vegetation", "No trees or bushes are removed"),
    "light": ("Light", "Keeps 80% of trees, 50% of bushes"),
    "medium": ("Medium", "Keeps 60% of trees, 30% of bushes"),
    "heavy": ("Heavy", "Keeps 40% of trees, 10% of bushes"),
    "none": ("Remove all vegetation", "No trees, bushes or grass"),
}
_corners = {}
CHOICES["custom"] = ("Custom", "Pick your own amounts with sliders")
MODES["custom"] = dict(label="Custom", tree=.5, plant=.3, unknown=1, gc=(.5, .75))
TEXTURES["Custom"] = 512
SETTINGS = os.path.join(HOME, ".beamng_map_optimizer.json")


def px(n):
    return int(round(n * SCALE))


def blend(a, b, t):
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t):02x}" for i in (1, 3, 5))


def corners(r, fill, edge, under, lip=0, side=None):
    """Four smooth (anti-aliased) corner pictures, made once and reused."""
    key = (r, fill, edge, under, lip, side)
    if key not in _corners:
        cover = lambda v: min(1, max(0, v))
        bw = max(1, px(1))
        grid = []
        for y in range(r):
            row = []
            for x in range(r):
                d = ((r - x - .5) ** 2 + (r - y - .5) ** 2) ** .5
                back = under
                if side:  # what shows behind a bottom corner: the button's side, then the background
                    low = ((r - x - .5) ** 2 + max(0, r - lip - y - .5) ** 2) ** .5
                    back = blend(under, side, cover(r - low + .5))
                row.append(blend(blend(back, edge, cover(r - d + .5)), fill, cover(r - bw - d + .5)))
            grid.append(row)
        images = []
        for fx, fy in ((0, 0), (1, 0), (0, 1), (1, 1)):
            img = tk.PhotoImage(width=r, height=r)
            img.put(" ".join("{%s}" % " ".join(row[::-1] if fx else row) for row in (grid[::-1] if fy else grid)))
            images.append(img)
        _corners[key] = images
    return _corners[key]


def round_rect(c, x, y, w, h, r, fill, edge=None, under=None, lip=0, side=None):
    edge, under = edge or fill, under or c["bg"]
    r = int(max(1, min(r, w // 2, h // 2)))
    bw = max(1, px(1))

    def box(x1, y1, x2, y2, color):
        c.create_rectangle(x1, y1, x2, y2, fill=color, outline="", width=0)

    box(x + r, y, x + w - r, y + h, fill)
    box(x, y + r, x + w, y + h - r, fill)
    if edge != fill:
        box(x + r, y, x + w - r, y + bw, edge)
        box(x + r, y + h - bw, x + w - r, y + h, edge)
        box(x, y + r, x + bw, y + h - r, edge)
        box(x + w - bw, y + r, x + w, y + h - r, edge)
    spots = ((x, y), (x + w - r, y), (x, y + h - r), (x + w - r, y + h - r))
    images = corners(r, fill, edge, under)[:2] + corners(r, fill, edge, under, lip, side)[2:]
    for img, (cx, cy) in zip(images, spots):
        c.create_image(cx, cy, image=img, anchor="nw")


def raised(c, x, y, w, h, r, fill, edge=None, under=None, down=False, lip=3):
    """A button with a darker side under it. When down, the face drops onto the side.
    Returns the middle of the face, so text and icons move with it."""
    lip = px(lip)
    face = h - lip
    if down:
        round_rect(c, x, y + lip, w, face, r, blend(fill, "#000000", .12), edge, under)
        return y + lip + face // 2
    side = blend(fill, "#000000", .5)
    round_rect(c, x, y + lip, w, face, r, side, under=under)
    round_rect(c, x, y, w, face, r, fill, edge, under, lip, side)
    return y + face // 2


class Card(tk.Frame):
    def __init__(self, master, pad=14, fill=CARD):
        super().__init__(master, bg=BG)
        back = tk.Canvas(self, bg=master["bg"], highlightthickness=0, width=1, height=1)
        back.place(relwidth=1, relheight=1)
        back.bind("<Configure>", lambda e: (back.delete("all"),
                  round_rect(back, 0, 0, e.width, e.height, px(14), fill)))
        self.configure(bg=master["bg"])
        self.body = tk.Frame(self, bg=fill)
        self.body.pack(fill="both", expand=True, padx=px(pad), pady=px(pad * .7))


class RoundBox(tk.Canvas):
    """A rounded field that holds a text box or dropdown."""

    def __init__(self, master, width=1):
        super().__init__(master, width=width, height=px(36), bg=master["bg"], highlightthickness=0)
        self.bind("<Configure>", lambda e: (self.delete("all"),
                  round_rect(self, 0, 0, e.width, e.height, px(14), FIELD)))

    def hold(self, widget):
        widget.place(x=px(10), rely=.5, anchor="w", relwidth=1, width=-px(18))


def streak(canvas, x, y, w, h, r, dx, dy, color, under):
    """Fake motion blur: faded copies trailing behind a moving shape."""
    if abs(dx) + abs(dy) < 2:
        return
    for k, strength in ((1, .15), (.66, .3), (.33, .5)):
        round_rect(canvas, int(x - dx * k), int(y - dy * k), w, h, r, blend(under, color, strength), under=under)


class Moving:
    """Lets a canvas glide a number toward its goal, redrawing until it arrives."""
    at, then, frame, gliding = None, 0, None, False

    def chase(self, goal):
        now = time.monotonic()
        if self.at is None:
            self.at = goal
        if self.frame:
            self.after_cancel(self.frame)
            self.frame = None
        dt = min(now - self.then, .05) if self.gliding else .016
        before, self.then = self.at, now
        self.at += (goal - self.at) * (1 - math.exp(-dt * 18))
        self.gliding = abs(goal - self.at) > .5
        if self.gliding:
            self.frame = self.after(10, self.draw)
        else:
            self.at = goal
        return int(self.at), (self.at - before) * 2.5  # where to draw, how long the trail is


class Control(Moving, tk.Canvas):
    """Base for the clickable widgets: hover, keyboard focus and disabled state."""

    def __init__(self, master, width, height, command=None):
        super().__init__(master, width=width, height=height, bg=master["bg"], bd=0,
                         highlightthickness=0, takefocus=1, cursor="hand2")
        self.command, self.hover, self.focused, self.enabled = command, False, False, True
        self.pressed = False
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Enter>", lambda e: self.flag("hover", True))
        self.bind("<Leave>", lambda e: self.flag("hover", False))
        self.bind("<FocusIn>", lambda e: self.flag("focused", True))
        self.bind("<FocusOut>", lambda e: self.flag("focused", False))
        for event in ("<Button-1>", "<space>", "<Return>"):
            self.bind(event, self.click)
        self.bind("<ButtonRelease-1>", self.let_go)

    def flag(self, name, value):
        setattr(self, name, value)
        self.draw()

    def size(self):
        w, h = self.winfo_width(), self.winfo_height()
        return (w, h) if w > 1 else (int(self["width"]), int(self["height"]))

    def click(self, event):
        """Push the button down. It acts when it comes back up."""
        if self.enabled and not self.pressed:
            self.flag("pressed", True)
            if event.type == tk.EventType.KeyPress:
                self.after(120, self.pop_up, True)

    def let_go(self, event):
        if self.pressed:
            w, h = self.size()
            inside = 0 <= event.x < w and 0 <= event.y < h  # drag off to cancel
            self.after(90, self.pop_up, inside)  # stay down long enough to be seen

    def pop_up(self, act):
        if not self.pressed:
            return
        self.flag("pressed", False)
        if act and self.enabled and self.command:
            self.update_idletasks()  # show it up again before any window opens
            self.command()


class Button(Control):
    def __init__(self, master, text, command, primary=False):
        self.text, self.primary = text, primary
        self.face = tkfont.Font(family=FONT, size=11 if primary else 9, weight="bold")
        super().__init__(master, self.wanted(), px(40 if primary else 34), command)

    def wanted(self):
        return self.face.measure(self.text) + px(44 if self.primary else 28)

    def configure(self, **kw):
        state, text = kw.pop("state", None), kw.pop("text", None)
        if state:
            self.enabled = state != "disabled"
            super().configure(cursor="hand2" if self.enabled else "arrow")
        if text:
            self.text = text
            super().configure(width=self.wanted())
        if kw:
            super().configure(**kw)
        self.draw()

    def draw(self):
        self.delete("all")
        w, h = self.size()
        fill = ACCENT if self.primary else FIELD
        if not self.enabled:
            fill = blend(fill, CARD, .6)
        elif self.hover:
            fill = blend(fill, "#ffffff", .1)
        middle = raised(self, 0, 0, w, h, px(10), fill, TEXT if self.focused else None, down=self.pressed)
        color = DIM if not self.enabled else "#1b0f05" if self.primary else TEXT
        self.create_text(w // 2, middle, text=self.text, fill=color, font=self.face)


class MapField(Control):
    """Shows the chosen map. Click it to pick one."""

    def __init__(self, master, command):
        self.path = None
        self.big = tkfont.Font(family=FONT, size=10, weight="bold")
        self.small = tkfont.Font(family=FONT, size=9)
        super().__init__(master, 1, px(40), command)

    def show(self, path):
        self.path = path
        self.draw()

    def fit(self, text, font, room):
        if font.measure(text) <= room:
            return text
        while text and font.measure(text + "...") > room:
            text = text[:-1]
        return text + "..." if text else ""

    def draw(self):
        self.delete("all")
        w, h = self.size()
        lit = self.enabled and (self.hover or self.focused)
        fill = TINT if lit else FIELD
        edge = ACCENT if lit or not self.path else None
        middle = raised(self, 0, 0, w, h, px(10), fill, edge if self.enabled else None, down=self.pressed)
        if not self.path:
            self.create_text(w // 2, middle, text="Click or drag and drop a map", font=self.big,
                             fill=TEXT if self.enabled else DIM)
            return
        name = self.fit(os.path.basename(self.path), self.big, w - px(28))
        self.create_text(px(14), middle, text=name, anchor="w", font=self.big,
                         fill=TEXT if self.enabled else DIM)
        left = px(28) + self.big.measure(name)
        folder = self.fit(os.path.dirname(self.path), self.small, w - left - px(14))
        self.create_text(left, middle, text=folder, anchor="w", font=self.small, fill=DIM)


class Tile(Control):
    def __init__(self, master, key, var, compact, command):
        self.key, self.var, self.compact = key, var, compact

        def pick():
            var.set(key)
            command()

        super().__init__(master, px(310), px(30 if compact else 44), pick)
        var.trace_add("write", lambda *a: self.draw())

    def draw(self):
        self.delete("all")
        w, h = self.size()
        on = self.var.get() == self.key
        mark = BAD if self.key == "none" else ACCENT
        fill = TINT if on else blend(FIELD, "#ffffff", .06) if self.hover else FIELD
        middle = raised(self, 0, 0, w, h, px(10), fill, mark if on else TEXT if self.focused else None,
                        down=self.pressed)
        if self.pressed:
            fill = blend(fill, "#000000", .12)
        top = px(3) if self.pressed else 0
        dot = px(14)
        ring = mark if on else LINE
        round_rect(self, px(11), middle - dot // 2, dot, dot, dot, ring, under=fill)
        if not on or dot > 8:
            inner = dot - px(8 if on else 4)
            round_rect(self, px(11) + (dot - inner) // 2, middle - inner // 2, inner, inner, inner,
                       TEXT if on else fill, under=ring)
        title, note = CHOICES[self.key]
        x = px(35)
        self.create_text(x, middle if self.compact else top + px(13), text=title, anchor="w",
                         fill=TEXT, font=(FONT, 10, "bold"))
        if not self.compact:
            self.create_text(x, top + px(29), text=note, anchor="w", fill=DIM, font=(FONT, 9))


class Segmented(Control):
    def __init__(self, master, options, var, width):
        self.options, self.var = options, var
        super().__init__(master, px(width), px(32))
        var.trace_add("write", lambda *a: self.draw())
        self.bind("<Left>", lambda e: self.step(-1))
        self.bind("<Right>", lambda e: self.step(1))

    def step(self, move):
        values = [v for v, _ in self.options]
        self.var.set(values[(values.index(self.var.get()) + move) % len(values)])

    def click(self, event):
        self.focus_set()
        if event.type == tk.EventType.ButtonPress:
            i = int(event.x * len(self.options) / self.size()[0])
            self.var.set(self.options[min(max(i, 0), len(self.options) - 1)][0])
            self.flag("pressed", True)

    def draw(self):
        self.delete("all")
        w, h = self.size()
        round_rect(self, 0, 0, w, h, px(10), FIELD, TEXT if self.focused else FIELD)
        each = w / len(self.options)
        values = [v for v, _ in self.options]
        x, trail = self.chase(int(values.index(self.var.get()) * each) + px(3))
        wide = int(each) - px(6)
        streak(self, x, px(3), wide, h - px(6), px(8), trail, 0, ACCENT, FIELD)
        middle = raised(self, x, px(3), wide, h - px(6), px(8), ACCENT, under=FIELD, down=self.pressed, lip=2)
        for i, (value, label) in enumerate(self.options):
            on = abs(x - px(3) - i * each) < each / 2  # dark text only once the highlight is under it
            self.create_text(int((i + .5) * each), middle if on else h // 2, text=label,
                             font=(FONT, 9, "bold"), fill="#1b0f05" if on else DIM)


class Switch(Control):
    def __init__(self, master, var):
        self.var = var
        super().__init__(master, px(44), px(24), lambda: var.set(not var.get()))
        var.trace_add("write", lambda *a: self.draw())

    def draw(self):
        self.delete("all")
        w, h = self.size()
        track = ACCENT if self.var.get() else LINE
        middle = raised(self, 0, 0, w, h, h, track, TEXT if self.focused else None, down=self.pressed, lip=2)
        if self.pressed:
            track = blend(track, "#000000", .12)
        knob = h - px(8)
        x, trail = self.chase(w - knob - px(3) if self.var.get() else px(3))
        streak(self, x, middle - knob // 2, knob, knob, knob, trail, 0, TEXT, track)
        round_rect(self, x, middle - knob // 2, knob, knob, knob, TEXT, under=track)


class Bar(Moving, tk.Canvas):
    def __init__(self, master):
        super().__init__(master, height=px(8), width=1, bg=master["bg"], highlightthickness=0)
        self.value = 0
        self.bind("<Configure>", lambda e: self.draw())

    def __setitem__(self, key, value):
        self.value = value
        self.draw()

    def draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        round_rect(self, 0, 0, w, h, h, FIELD)
        end, trail = self.chase(w * min(max(self.value, 0), 100) / 100)
        if end > 0:
            end = max(h, end)
            streak(self, end - h, 0, h, h, h, -abs(trail), 0, ACCENT, FIELD)  # glow ahead of the tip
            round_rect(self, 0, 0, end, h, h, ACCENT, under=FIELD)


class Slider(Control):
    def __init__(self, master, title, steps, var, unit, command):
        self.title, self.steps, self.var, self.unit, self.changed = title, steps, var, unit, command
        super().__init__(master, px(300), px(46))
        self.bind("<B1-Motion>", self.click)
        self.bind("<Left>", lambda e: self.put(self.steps.index(var.get()) - 1))
        self.bind("<Right>", lambda e: self.put(self.steps.index(var.get()) + 1))

    def put(self, i):
        value = self.steps[min(max(i, 0), len(self.steps) - 1)]
        if value != self.var.get():
            self.var.set(value)
            self.draw()
            self.changed()

    def click(self, event):
        self.focus_set()
        if event.type in (tk.EventType.ButtonPress, tk.EventType.Motion):
            span = self.size()[0] - px(18)
            self.put(round((event.x - px(9)) / span * (len(self.steps) - 1)))

    def draw(self):
        self.delete("all")
        w, knob = self.size()[0], px(18)
        x = int((w - knob) * self.steps.index(self.var.get()) / (len(self.steps) - 1))
        x, trail = self.chase(x)
        self.create_text(0, px(10), text=self.title, anchor="w", fill=TEXT, font=(FONT, 10))
        self.create_text(w, px(10), text=f"{self.var.get()}{self.unit}", anchor="e", fill=ACCENT,
                         font=(FONT, 10, "bold"))
        round_rect(self, 0, px(29), w, px(6), px(3), LINE)
        round_rect(self, 0, px(29), x + knob // 2, px(6), px(3), ACCENT)
        streak(self, x, px(23), knob, knob, knob, trail, 0, TEXT, CARD)
        round_rect(self, x, px(23), knob, knob, knob, TEXT if not self.focused else ACCENT)


class ScrollPill(tk.Canvas):
    """A rounded orange scroll bar: click anywhere on it to jump there, or drag."""

    def __init__(self, master, view):
        super().__init__(master, width=px(18), height=1, bg=master["bg"], highlightthickness=0, cursor="hand2")
        self.view, self.first, self.last, self.offset = view, 0.0, 1.0, 0
        self.target, self.pos, self.then = None, 0.0, 0
        self.was, self.fade, self.job = None, None, None
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Button-1>", self.press)
        self.bind("<B1-Motion>", self.drag)

    def set(self, first, last):
        self.first, self.last = float(first), float(last)
        self.draw()

    def thumb(self):
        """Where the handle sits. The track runs the full height of the window."""
        height, shown = self.winfo_height(), max(.01, self.last - self.first)
        size = min(height, px(90))
        travel = height - size
        top = int(travel * self.first / (1 - shown)) if shown < 1 else 0
        return top, size, 0, travel

    def press(self, event):
        top, size, _, _ = self.thumb()
        self.offset = event.y - top if top <= event.y <= top + size else size // 2
        self.drag(event)

    def drag(self, event):
        _, _, begin, travel = self.thumb()
        if travel > 0:
            self.glide((event.y - self.offset - begin) / travel * (1 - (self.last - self.first)))

    def nudge(self, pixels):
        """Mouse wheel: move the target a little, adding up quick turns."""
        first, last = self.view.yview()
        base = first if self.target is None else self.target
        self.glide(base + pixels * (last - first) / max(1, self.view.winfo_height()))

    def glide(self, target):
        idle = self.target is None
        first, last = self.view.yview()
        self.target = min(max(target, 0), max(0, 1 - (last - first)))
        if idle:
            self.pos, self.then = first, time.monotonic() - .016
            self.ease()

    def ease(self):
        now = time.monotonic()
        dt, self.then = min(now - self.then, .05), now
        self.pos += (self.target - self.pos) * (1 - math.exp(-dt * 14))  # same speed at any frame rate
        first, last = self.view.yview()
        height = self.view.winfo_height() / max(.01, last - first)
        if abs(self.target - self.pos) * height < .5:  # within half a pixel
            self.view.yview_moveto(self.target)
            self.target = None
        else:
            self.view.yview_moveto(self.pos)
            self.job = self.after(8, self.ease)

    def stop(self):
        """Drop any scroll that is still gliding."""
        if self.job:
            self.after_cancel(self.job)
        self.job = self.target = None

    def destroy(self):
        self.stop()
        if self.fade:
            self.after_cancel(self.fade)
        super().destroy()

    def draw(self):
        self.delete("all")
        if self.fade:
            self.after_cancel(self.fade)
            self.fade = None
        width = self.winfo_width()
        top, size, begin, travel = self.thumb()
        trail = 0 if self.was is None else max(-px(36), min(px(36), (top - self.was) * 2))
        self.was = top
        if self.last - self.first < .999:  # nothing to draw when everything already fits
            round_rect(self, 0, begin, width, travel + size, width, BG)
            streak(self, 0, top, width, size, width, 0, trail, ACCENT, BG)
            round_rect(self, 0, top, width, size, width, ACCENT, under=BG)
        if trail:
            self.fade = self.after(40, self.draw)  # clear the trail once it stops


class Splash(tk.Canvas):
    """Loading screen: the text fades in and an orange bar sweeps along the bottom."""

    BYLINE = (("Made by ", False), ("khmah", True), (", powered by ", False), ("Claude", True))

    def __init__(self, master, logo):
        super().__init__(master, bg=BG, highlightthickness=0)
        self.logo, self.step, self.timer = logo, 0, None
        self.goal, self.shown = 0.0, 0.0  # real progress, drawn progress
        self.fonts = {bold: tkfont.Font(family=FONT, size=11, weight="bold" if bold else "normal")
                      for bold in (False, True)}
        self.place(relwidth=1, relheight=1)
        self.spin()

    def spin(self):
        self.step += 1
        self.shown += (self.goal - self.shown) * .15  # glide toward the real progress
        self.draw()
        self.timer = self.after(16, self.spin)

    def fade(self, start, color):
        return blend(BG, color, min(1, max(0, (self.step - start) / 14)))

    def draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        x, y = w // 2, h // 2
        self.create_image(x, y - px(68), image=self.logo)
        self.create_text(x, y - px(14), text="BeamNG Map Optimizer", fill=TEXT, font=(FONT, 20, "bold"))
        left = x - sum(self.fonts[bold].measure(text) for text, bold in self.BYLINE) // 2
        for text, bold in self.BYLINE:  # drawn in pieces so the names can be bold
            self.create_text(left, y + px(22), text=text, anchor="w", font=self.fonts[bold],
                             fill=self.fade(8, TEXT if bold else DIM))
            left += self.fonts[bold].measure(text)
        self.create_text(px(16), h - px(42), text=f"v{VERSION}", anchor="w", fill=self.fade(14, ACCENT),
                         font=(FONT, 10, "bold"))
        self.create_text(px(16), h - px(23), text="For BeamNG.drive and BeamMP", anchor="w",
                         fill=self.fade(18, DIM), font=(FONT, 9))
        self.create_text(x, h - px(24), text=f"{round(self.shown * 100)}%", fill=DIM, font=(FONT, 9, "bold"))
        self.create_rectangle(0, h - px(6), w, h, fill=FIELD, width=0)
        end, speed = int(w * self.shown), max(0, self.goal - self.shown) * w * .3
        for k, strength in ((1, .15), (.66, .3), (.33, .5)):
            self.create_rectangle(end, h - px(6), end + int(speed * k), h, fill=blend(FIELD, ACCENT, strength), width=0)
        self.create_rectangle(0, h - px(6), end, h, fill=ACCENT, width=0)

    def destroy(self):
        if self.timer:
            self.after_cancel(self.timer)
        super().destroy()


def make_logo(n, under):
    """The app icon: a tree on a rounded square. A logo.png beside this file replaces it."""
    try:
        custom = tk.PhotoImage(file=os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png"))
        return custom.subsample(max(1, -(-max(custom.width(), custom.height()) // n)))
    except tk.TclError:
        pass

    def color(u, v):
        r = .24
        dx, dy = max(r - u, u - 1 + r, 0), max(r - v, v - 1 + r, 0)
        if dx * dx + dy * dy > r * r:
            return under
        for top, low, half in ((.14, .52, .22), (.32, .72, .31)):
            if top <= v <= low and abs(u - .5) <= half * (v - top) / (low - top):
                return "#1b0f05"
        return "#1b0f05" if .45 <= u <= .55 and .72 <= v <= .85 else ACCENT

    def pixel(x, y):
        found = [color((x + (i + .5) / 3) / n, (y + (j + .5) / 3) / n) for i in range(3) for j in range(3)]
        return "#" + "".join(f"{sum(int(c[k:k + 2], 16) for c in found) // 9:02x}" for k in (1, 3, 5))

    img = tk.PhotoImage(width=n, height=n)
    img.put(" ".join("{%s}" % " ".join(pixel(x, y) for x in range(n)) for y in range(n)))
    return img


class InfoButton(Control):
    def draw(self):
        self.delete("all")
        d = self.size()[0]
        fill = ACCENT if self.hover or self.focused else FIELD
        face = d - px(3)
        middle = raised(self, px(3) // 2, 0, face, d, d, fill, down=self.pressed)
        self.create_text(d // 2, middle, text="i", font=("Georgia", 13, "bold italic"),
                         fill="#1b0f05" if fill == ACCENT else TEXT)


def label(master, text="", size=9, color=TEXT, bold=False, **kw):
    return tk.Label(master, text=text, bg=master["bg"], fg=color, anchor="w",
                    font=(FONT, size, "bold" if bold else "normal"), **kw)


def dark_title(window):
    if sys.platform != "win32":
        return
    try:
        import ctypes
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        on = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), ctypes.sizeof(on))
    except Exception:
        pass  # older Windows keeps the light title bar


# the main window needs the drop methods mixed in, plain widgets get them on import
APP_BASES = (tk.Tk,) if TkinterDnD is None else (tk.Tk, TkinterDnD.DnDWrapper)


class App(*APP_BASES):
    def __init__(self, start_file=None):
        global SCALE
        super().__init__()
        self.see_through(0)  # no blank window while the first screen is drawn
        _corners.clear()
        self.title(f"BeamNG Map Optimizer v{VERSION}")
        SCALE = self.winfo_fpixels("1i") / 96
        tall, wide = self.winfo_screenheight() - 90, self.winfo_screenwidth() - 40
        self.compact = tall < px(680)
        self.geometry(f"{min(px(1080), wide)}x{min(px(720), tall)}")
        self.minsize(min(px(940), wide), min(px(660), tall))
        self.configure(bg=BG)
        self.style()
        self.logo = make_logo(px(44), BG)
        dark_title(self)
        self.splash = Splash(self, self.logo)
        self.update()  # put the loading screen up before doing the slow work
        self.splash.draw()
        self.update_idletasks()
        self.see_through(1)

        self.queue, self.cancel, self.worker = queue.Queue(), threading.Event(), None
        self.path, self.types, self.kinds, self.report = None, [], {}, ""
        self.mode = tk.StringVar(value="heavy")
        self.texture = tk.StringVar(value="Max 1024 px")
        self.install = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="Click the map box or drag and drop a map to get started.")
        self.no_grass, self.search = tk.BooleanVar(), tk.StringVar()
        self.rocks, self.collision = tk.StringVar(value="keep"), tk.StringVar(value="normal")
        self.big = set()
        self.build()
        self.load_settings()
        self.search.trace_add("write", lambda *a: self.fill_tree())
        self.protocol("WM_DELETE_WINDOW", self.close)
        tk.Misc.tkraise(self.splash)  # keep it on top of everything just built
        self.enable_drop()
        self.open_app(start_file)
        self.after(100, self.poll)

    def style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("TCombobox", fieldbackground=FIELD, background=FIELD, foreground=TEXT, arrowcolor=TEXT,
                    bordercolor=FIELD, lightcolor=FIELD, darkcolor=FIELD, padding=px(6), arrowsize=px(14))
        flat = [(state, FIELD) for state in ("disabled", "pressed", "active", "focus")]
        s.map("TCombobox", background=flat, bordercolor=flat, lightcolor=flat, darkcolor=flat)
        s.map("TCombobox", fieldbackground=[("disabled", FIELD), ("readonly", FIELD)], foreground=[("readonly", TEXT)],
              selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", TEXT)])
        for option, value in (("background", FIELD), ("foreground", TEXT),
                              ("selectBackground", ACCENT), ("selectForeground", "#1b0f05")):
            self.option_add(f"*TCombobox*Listbox.{option}", value)
        s.configure("Treeview", rowheight=px(28), background=CARD, fieldbackground=CARD, foreground=TEXT,
                    borderwidth=0, font=(FONT, 9))
        s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        s.map("Treeview", background=[("selected", LINE)])
        s.configure("Treeview.Heading", background=FIELD, foreground=DIM, relief="flat",
                    font=(FONT, 9, "bold"), padding=px(6))
        s.map("Treeview.Heading", background=[("active", LINE)])
        s.configure("Vertical.TScrollbar", background=LINE, troughcolor=CARD, bordercolor=CARD,
                    lightcolor=LINE, darkcolor=LINE, arrowcolor=DIM, arrowsize=px(12))

    def heading(self, master, step, text):
        row = tk.Frame(master, bg=CARD)
        badge = tk.Canvas(row, width=px(22), height=px(22), bg=CARD, highlightthickness=0)
        round_rect(badge, 0, 0, px(22), px(22), px(11), ACCENT)
        badge.create_text(px(11), px(11), text=step, fill="#1b0f05", font=(FONT, 9, "bold"))
        badge.pack(side="left")
        label(row, text, 11, bold=True).pack(side="left", padx=px(8))
        return row

    def build(self):
        gap = px(6 if self.compact else 10)
        header = tk.Frame(self, bg=BG)
        header.pack(fill="x", padx=px(18), pady=(px(10), 0))
        self.iconphoto(True, self.logo)
        tk.Label(header, image=self.logo, bg=BG).pack(side="left", padx=(0, px(10)))
        titles = tk.Frame(header, bg=BG)
        titles.pack(side="left")
        label(titles, f"BeamNG Map Optimizer v{VERSION}", 17, bold=True).pack(fill="x")
        label(titles, "Lighter maps for BeamNG.drive and BeamMP", 10, DIM).pack(fill="x")
        InfoButton(header, px(30), px(30), self.about).pack(side="right")
        self.about_box = self.toast_box = None
        self.glow_on, self.glow_timer, self.drag_left = False, None, None
        self.bind("<Escape>", lambda e: (self.close_mods(), self.close_about()))

        top = Card(self)
        top.pack(fill="x", padx=px(14), pady=(gap, 0))
        self.heading(top.body, "1", "Your map").pack(side="left", padx=(0, px(8)))
        self.pick_row = tk.Frame(top.body, bg=CARD)
        self.pick_row.pack(side="left", fill="x", expand=True)
        self.mods_btn = Button(self.pick_row, "Map list \u25be", self.toggle_mods)
        self.mods_btn.face.configure(size=10)  # a bit bigger than the other small buttons
        self.mods_btn.configure(width=self.mods_btn.wanted() + px(16), height=px(38))
        self.mods_btn.pack(side="right", padx=(px(8), 0))
        self.field = MapField(self.pick_row, self.browse)
        self.field.pack(side="left", fill="x", expand=True)
        self.mods_box = None
        self.bind_all("<Button-1>", self.click_away, add="+")

        bottom = Card(self)
        bottom.pack(side="bottom", fill="x", padx=px(14), pady=gap)
        line = tk.Frame(bottom.body, bg=CARD)
        line.pack(fill="x")
        self.dot = label(line, "\u25cf", 10, DIM)
        self.dot.pack(side="left")
        tk.Label(line, textvariable=self.status, bg=CARD, fg=TEXT, anchor="w", width=1,
                 font=(FONT, 9)).pack(side="left", fill="x", expand=True, padx=px(6))
        self.bar = Bar(bottom.body)
        self.bar.pack(fill="x", pady=px(6))
        buttons = tk.Frame(bottom.body, bg=CARD)
        buttons.pack(fill="x")
        self.go_btn = Button(buttons, "Make optimized map", self.start, primary=True)
        self.go_btn.pack(side="left")
        self.cancel_btn = Button(buttons, "Cancel", self.cancel.set)
        self.cancel_btn.configure(state="disabled")
        self.cancel_btn.pack(side="left", padx=px(8))
        Button(buttons, "Open backups", lambda: open_folder(BACKUPS)).pack(side="right")
        Button(buttons, "Open mods folder", lambda: open_folder(MODS)).pack(side="right", padx=px(8))
        self.restore_btn = Button(buttons, "Restore original", self.restore_original)
        self.restore_btn.pack(side="right", padx=(px(8), 0))
        Button(buttons, "Save report", self.save_report).pack(side="right")

        middle = tk.Frame(self, bg=BG)
        middle.pack(fill="both", expand=True, padx=px(14), pady=(gap, 0))
        opts = Card(middle)
        opts.pack(side="left", fill="y")
        view = tk.Canvas(opts.body, width=px(310), height=1, bg=CARD, highlightthickness=0,
                         yscrollincrement=1)
        bar = self.pill = ScrollPill(opts.body, view)
        view.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y", padx=(px(6), 0))
        view.pack(side="left", fill="y")
        panel = tk.Frame(view, bg=CARD)
        inner = view.create_window(0, 0, window=panel, anchor="nw")
        panel.bind("<Configure>", lambda e: view.configure(scrollregion=(0, 0, e.width, e.height)))
        view.bind("<Configure>", lambda e: view.itemconfigure(inner, width=e.width))

        def wheel(e):
            over, step = str(e.widget), -e.delta / 120 * px(24)
            if self.about_box:  # the panel on top takes the wheel
                if over.startswith(str(self.about_box)):
                    self.about_pill.nudge(step)
            elif over.startswith(str(opts)) and panel.winfo_reqheight() > view.winfo_height():
                self.pill.nudge(step)

        self.bind_all("<MouseWheel>", wheel)
        self.heading(panel, "2", "Optimization level").pack(fill="x", pady=(0, px(4)))
        for key in MODES:
            tile = Tile(panel, key, self.mode, False, self.fill_tree)
            tile.pack(fill="x", pady=px(2))
        custom = tk.Frame(panel, bg=CARD)
        self.trees_off, self.bushes_off = tk.IntVar(value=50), tk.IntVar(value=70)
        percents = list(range(0, 101, 5))
        Slider(custom, "Trees to remove", percents, self.trees_off, "%", self.set_custom).pack(fill="x")
        Slider(custom, "Bushes to remove", percents, self.bushes_off, "%", self.set_custom).pack(fill="x")
        label(custom, "Ground grass thins along with bushes.", 9, DIM).pack(fill="x")
        label(panel, "Largest texture size (pixels)", 9, DIM).pack(fill="x", pady=(px(6), px(2)))
        sizes = [(k, "Original" if v is None else "Custom" if k == "Custom" else str(v))
                 for k, v in TEXTURES.items()]
        picker = Segmented(panel, sizes, self.texture, 310)
        picker.pack(fill="x")
        own = tk.Frame(panel, bg=CARD)
        size = self.custom_px = tk.IntVar(value=TEXTURES["Custom"])
        Slider(own, "Custom size", [128, 256, 512, 1024, 2048, 4096, 8192], size, " px",
               lambda: TEXTURES.update(Custom=size.get())).pack(fill="x")
        label(own, "Warning: know what you're doing with this, it may break your map.", 9, BAD,
              wraplength=px(300), justify="left").pack(fill="x")

        def reveal(box, var, key, after):
            var.trace_add("write", lambda *a: box.pack(fill="x", pady=px(4), after=after)
                          if var.get() == key else box.pack_forget())

        reveal(custom, self.mode, "custom", tile)
        reveal(own, self.texture, "Custom", picker)
        if Image is None:
            self.pillow_btn = Button(panel, "Install Pillow (for PNG textures)", self.install_pillow)
            self.pillow_btn.pack(fill="x", pady=(px(4), 0))
        grass = tk.Frame(panel, bg=CARD)
        grass.pack(fill="x", pady=(px(8), 0))
        Switch(grass, self.no_grass).pack(side="right")
        label(grass, "Remove all ground grass", 10, bold=True).pack(fill="x")
        for title, var, options in (
                ("Rocks (cliffs always stay)", self.rocks,
                 [("keep", "Keep all"), ("small", "Remove small"), ("all", "Remove all")]),
                ("Collision (Semi = bushes + small rocks,\nOff = trees, bushes + all rocks)", self.collision,
                 [("normal", "Normal"), ("small", "Semi"), ("ghost", "Off")])):
            label(panel, title, 9, DIM, justify="left").pack(fill="x", pady=(px(8), px(2)))
            Segmented(panel, options, var, 310).pack(fill="x")
        self.rocks.trace_add("write", lambda *a: self.fill_tree())

        def divider():
            tk.Frame(panel, bg=LINE, height=max(1, px(1))).pack(fill="x", pady=(px(14), px(8)))

        divider()
        label(panel, "Extra tweaks", 12, bold=True).pack(fill="x")
        self.extra = {}
        for group, items in (
                ("PROPS AND ROADS", (("clutter", "Remove small clutter props"),
                                     ("wear", "Remove road cracks and stains"), ("curves", "Simplify road curves"),
                                     ("dupes", "Remove stacked duplicates"))),
                ("LIGHTING AND WATER", (("lights", "Turn off lamp shadows"), ("water", "Simpler water reflections"))),
                ("EFFECTS", (("particles", "Remove smoke and dust effects"),)),
                ("DISTANCE", (("distance", "Limit view distance to 2 km"),))):
            label(panel, group, 8, ACCENT, True).pack(fill="x", pady=(px(10), 0))
            for key, title in items:
                line = tk.Frame(panel, bg=CARD)
                line.pack(fill="x", pady=(px(8), 0))
                self.extra[key] = tk.BooleanVar()
                Switch(line, self.extra[key]).pack(side="right")
                label(line, title, 10, bold=True).pack(fill="x")

        def toggle_all():
            on = not all(v.get() for v in self.extra.values())  # all on already? then turn them off
            for v in self.extra.values():
                v.set(on)

        Button(panel, "Toggle all extras", toggle_all).pack(fill="x", pady=(px(12), 0))
        divider()
        row = tk.Frame(panel, bg=CARD)
        row.pack(fill="x", pady=(px(8), 0))
        Switch(row, self.install).pack(side="right")
        label(row, "Install to my mods folder", 10, bold=True).pack(fill="x")
        if not self.compact:
            label(row, "An original in mods is moved to backups", 8, DIM).pack(fill="x")

        right = Card(middle)
        right.pack(side="left", fill="both", expand=True, padx=(px(10), 0))
        stats = tk.Frame(right.body, bg=CARD)
        stats.pack(fill="x")
        self.stats = []
        for i, name in enumerate(("Map size", "Forest objects", "Vegetation types", "To be removed")):
            cell = Card(stats, 10, FIELD)
            cell.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else px(6), 0))
            stats.columnconfigure(i, weight=1, uniform="stat")
            value = label(cell.body, "-", 17, ACCENT if i == 3 else TEXT, True)
            value.pack(fill="x")
            label(cell.body, name, 8, DIM).pack(fill="x")
            self.stats.append(value)

        self.kept_text = label(right.body, "", 9, DIM)
        self.kept_text.pack(fill="x", pady=(px(8), px(3)))
        self.kept = Bar(right.body)
        self.kept.pack(fill="x")

        pages = {}
        tab = tk.StringVar(value="veg")
        Segmented(right.body, [("veg", "Vegetation"), ("report", "Report")], tab, 240).pack(
            anchor="w", pady=px(6))
        stack = tk.Frame(right.body, bg=CARD)
        stack.pack(fill="both", expand=True)
        stack.rowconfigure(0, weight=1)
        stack.columnconfigure(0, weight=1)
        for name in ("veg", "report"):
            pages[name] = tk.Frame(stack, bg=CARD)
            pages[name].grid(row=0, column=0, sticky="nsew")
        tab.trace_add("write", lambda *a: pages[tab.get()].tkraise())
        pages["veg"].tkraise()

        veg = pages["veg"]
        tools = tk.Frame(veg, bg=CARD)
        tools.pack(fill="x", pady=(0, px(4)))
        label(tools, "Double-click a row to change its type.", 9, DIM).pack(side="left")

        def reset():
            self.kinds.clear()
            self.fill_tree()

        Button(tools, "Reset types", reset).pack(side="right")
        finder = RoundBox(tools, px(170))
        finder.pack(side="right", padx=px(8))
        finder.hold(tk.Entry(finder, textvariable=self.search, bg=FIELD, fg=TEXT, insertbackground=TEXT,
                             relief="flat", bd=0, highlightthickness=0, font=(FONT, 10)))
        label(tools, "Search", 9, DIM).pack(side="right")
        self.tree = ttk.Treeview(veg, columns=("name", "count", "kind", "action"), show="headings", height=4)
        for col, title, width in (("name", "Name", 220), ("count", "Count", 80),
                                  ("kind", "Detected as", 140), ("action", "Result", 90)):
            self.tree.heading(col, text=title, anchor="e" if col == "count" else "w")
            self.tree.column(col, width=px(width), minwidth=px(60), anchor="e" if col == "count" else "w")
        self.tree.tag_configure("cut", foreground=ACCENT)
        self.tree.tag_configure("stay", foreground=TEXT)
        sb = ttk.Scrollbar(veg, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", self.change_kind)
        self.empty = label(veg, "", 10, DIM)

        rep = pages["report"]
        self.text = tk.Text(rep, wrap="none", height=4, width=20, bg=CARD, fg=TEXT, bd=0,
                            highlightthickness=0, font=("Consolas", 9), padx=px(6), pady=px(6))
        rsb = ttk.Scrollbar(rep, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=rsb.set, state="disabled")
        rsb.pack(side="right", fill="y")
        self.text.pack(fill="both", expand=True)

    def update_stats(self):
        total = cut = 0
        values, note = ["-"] * 4, "Your map's vegetation will appear here."
        if self.report:
            path = self.selected()
            total = sum(c for _, c, _ in self.types)
            cut = sum(c * (1 - share(self.mode.get(), self.kinds.get(n, k), self.rocks.get(), n in self.big))
                      for n, c, k in self.types)
            size = mb(os.path.getsize(path)) if path and os.path.isfile(path) else "-"
            values = [size, f"{total:,}", f"{len(self.types):,}", f"about {round(cut):,}"]
            note = "This map has no forest objects to list."
        kept = 100 * (total - cut) / total if total else 0
        self.kept["value"] = kept
        self.kept_text.configure(text=f"Forest objects kept: about {kept:.0f}%" if total else "Forest objects kept")
        for widget, value in zip(self.stats, values):
            widget.configure(text=value)
        if self.types:
            self.empty.place_forget()
        else:
            self.empty.configure(text=note, bg=CARD)
            self.empty.place(in_=self.tree, relx=.5, rely=.55, anchor="center")

    def saved(self):
        return dict(mode=self.mode, texture=self.texture, trees=self.trees_off, bushes=self.bushes_off,
                    size=self.custom_px, grass=self.no_grass,
                    rocks=self.rocks, collision=self.collision, **self.extra)

    def load_settings(self):
        allowed = dict(mode=CHOICES, texture=TEXTURES, trees=range(0, 101, 5), bushes=range(0, 101, 5),
                       size=[128 << n for n in range(7)], grass=(True, False), install=(True, False),
                       rocks=("keep", "small", "all"), collision=("normal", "small", "ghost"), dupes=(True, False),
                       clutter=(True, False), wear=(True, False), curves=(True, False),
                       lights=(True, False), water=(True, False), particles=(True, False), distance=(True, False))
        try:
            with open(SETTINGS, encoding="utf-8") as f:
                data = json.load(f)
            for key, var in self.saved().items():
                if key in data and data[key] in allowed[key]:
                    var.set(data[key])
        except (OSError, ValueError, TypeError):
            pass  # first run, or an unreadable settings file
        TEXTURES["Custom"] = self.custom_px.get()
        self.set_custom()

    def save_settings(self):
        try:
            with open(SETTINGS, "w", encoding="utf-8") as f:
                json.dump({k: v.get() for k, v in self.saved().items()}, f)
        except OSError:
            pass

    def close(self):
        if self.worker and self.worker.is_alive():
            self.cancel.set()
            self.after(100, self.close)
            return
        self.save_settings()
        self.destroy()

    def restore_original(self):
        path = filedialog.askopenfilename(title="Pick the original to put back", initialdir=BACKUPS,
                                          filetypes=[("Map zip", "*.zip")])
        if not path:
            return
        if not level_names(path) or is_ours(path) or not inside(path, BACKUPS):
            self.dialog("Restore original", "Pick an original map from the backups folder.")
            return
        try:
            dest = restore(path)
        except OSError as e:
            self.dialog("Restore original", f"Close BeamNG and try again.\n\n{e}")
            return
        self.select(dest)
        self.dialog("Original restored", f"Your original map is back in mods:\n{dest}")

    def set_custom(self):
        keep = 1 - self.bushes_off.get() / 100
        MODES["custom"].update(tree=1 - self.trees_off.get() / 100, plant=keep,
                               gc=None if keep >= 1 else (.3 + .7 * keep, .6 + .4 * keep))
        self.fill_tree()

    def about(self):
        """A floating panel drawn inside the app: no title bar and no separate window."""
        if self.about_box:  # clicking "i" again closes it
            self.close_about()
            return
        box = self.about_box = tk.Frame(self, bg=CARD, highlightthickness=px(1),
                                        highlightbackground=LINE, highlightcolor=LINE)
        strip = tk.Frame(box, bg=CARD, height=px(4))
        strip.pack(fill="x")
        sweep = tk.Frame(strip, bg=ACCENT)
        sweep.place(x=0, y=0, relwidth=0, relheight=1)
        body = tk.Frame(box, bg=CARD)
        body.pack(padx=px(22), pady=(px(16), px(14)))

        header = tk.Frame(body, bg=CARD)
        header.pack(fill="x")
        tk.Label(header, image=self.logo, bg=CARD).pack(side="left", padx=(0, px(12)))
        titles = tk.Frame(header, bg=CARD)
        titles.pack(side="left")
        label(titles, "BeamNG Map Optimizer", 15, bold=True).pack(fill="x")
        label(titles, "Lighter maps for BeamNG.drive and BeamMP", 9, DIM).pack(fill="x")

        tab = tk.StringVar(value="new")
        picker = Segmented(body, [("new", "What's new"), ("how", "How it works")], tab, 260)
        picker.pack(fill="x", pady=(px(14), px(12)))

        # the open page scrolls inside a fixed space, so the panel never moves or changes size
        wide = px(580)
        holder = tk.Frame(body, bg=CARD)
        holder.pack(fill="x")
        view = tk.Canvas(holder, width=wide, height=px(228), bg=CARD, highlightthickness=0,
                         yscrollincrement=1)
        pill = self.about_pill = ScrollPill(holder, view)
        view.configure(yscrollcommand=pill.set)
        view.pack(side="left")
        pill.pack(side="right", fill="y", padx=(px(10), 0))

        pages, lines = {}, {"new": [], "how": []}
        for name, items in (("new", WHATS_NEW), ("how", HOW_IT_WORKS)):
            page = tk.Frame(view, bg=CARD)
            pages[name] = view.create_window(0, 0, window=page, anchor="nw", width=wide, state="hidden"), page
            page.columnconfigure((0, 2), weight=1, uniform="half")
            tk.Frame(page, bg=LINE, width=max(1, px(1))).grid(row=0, column=1, sticky="ns", padx=px(14))
            halves = [tk.Frame(page, bg=CARD), tk.Frame(page, bg=CARD)]
            halves[0].grid(row=0, column=0, sticky="nsew")
            halves[1].grid(row=0, column=2, sticky="nsew")
            first = (len(items) + 1) // 2  # the left half takes the extra line
            for i, item in enumerate(items):
                row = tk.Frame(halves[i >= first], bg=CARD)
                row.pack(fill="x", pady=px(4))
                dot = label(row, "\u25cf", 7, CARD)  # starts invisible, then fades in
                dot.pack(side="left", anchor="n", pady=px(3))
                text = label(row, item, 10, CARD, justify="left", wraplength=px(245))
                text.pack(side="left", anchor="n", padx=(px(8), 0))
                lines[name].append((dot, text))

        run = [0]  # a newer animation stops the older one

        def paint(name, amounts):
            for (dot, text), amount in zip(lines[name], amounts):
                dot.configure(fg=blend(CARD, ACCENT, amount))
                text.configure(fg=blend(CARD, TEXT, amount))

        def show(name):
            """Put a page in the scrolling space, at the top, with its lines still invisible."""
            paint(name, [0] * len(lines[name]))
            pill.stop()
            for key, (window, page) in pages.items():
                view.itemconfigure(window, state="normal" if key == name else "hidden")
            view.configure(scrollregion=(0, 0, wide, pages[name][1].winfo_reqheight()))
            view.yview_moveto(0)

        def animate(mine, name, began):
            """Lines fade in one after another. Both pages take the same total time."""
            if mine != run[0] or not box.winfo_exists():
                return
            t = time.monotonic() - began
            gap = REVEAL / max(1, len(lines[name]) - 1)
            paint(name, [min(1, max(0, (t - i * gap) / FADE)) for i in range(len(lines[name]))])
            done = min(1, t / .3)  # the orange line runs across the top
            sweep.place_configure(relwidth=1 - (1 - done) ** 3)
            if t < REVEAL + FADE:
                self.after(16, animate, mine, name, began)

        def leave(mine, old, new, began):
            """Fade the old lines out, then bring in the new page."""
            if mine != run[0] or not box.winfo_exists():
                return
            left = max(0, 1 - (time.monotonic() - began) / .1)
            paint(old, [left] * len(lines[old]))
            if left:
                self.after(16, leave, mine, old, new, began)
                return
            show(new)
            animate(mine, new, time.monotonic())

        current = [tab.get()]

        def switch(*_):
            if tab.get() == current[0]:
                return
            run[0] += 1
            old, current[0] = current[0], tab.get()
            leave(run[0], old, current[0], time.monotonic())

        tab.trace_add("write", switch)

        tk.Frame(body, bg=LINE, height=px(1)).pack(fill="x", pady=px(12))
        footer = tk.Frame(body, bg=CARD)
        footer.pack(fill="x")
        Button(footer, "View on GitHub", lambda: webbrowser.open(GITHUB), primary=True).pack(side="left")
        close = Button(footer, "Close", self.close_about)
        close.pack(side="right")
        label(footer, "Made by khmah  \u00b7  Powered by Claude", 8, DIM).pack(side="left", padx=px(14))

        self.update_idletasks()  # measure the pages
        show(tab.get())
        box.place(relx=.5, rely=.5, anchor="center")  # stays centered when the window is resized
        box.lift()
        close.focus_set()
        animate(run[0], tab.get(), time.monotonic())

    def close_about(self):
        if self.about_box:
            self.about_box.destroy()
            self.about_box = None

    def toast(self, message):
        """A short notice styled like the About panel. No buttons, it fades away by itself."""
        if self.toast_box and self.toast_box.winfo_exists():
            self.toast_box.destroy()
            self.shade.destroy()
        shade = self.shade = tk.Toplevel(self, bg="#000000")  # darkens the app behind the notice
        shade.withdraw()
        shade.overrideredirect(True)
        box = self.toast_box = tk.Toplevel(self, bg=LINE)
        box.withdraw()  # stay hidden until it is in the right place
        box.overrideredirect(True)  # no title bar, so it can't be moved
        card = tk.Frame(box, bg=CARD)
        card.pack(padx=px(1), pady=px(1))
        strip = tk.Frame(card, bg=CARD, height=px(4))
        strip.pack(fill="x")
        sweep = tk.Frame(strip, bg=ACCENT)
        sweep.place(x=0, y=0, relwidth=0, relheight=1)
        row = tk.Frame(card, bg=CARD)
        row.pack(padx=px(22), pady=(px(16), px(18)))
        text = label(row, message, 13, CARD, True)  # starts invisible, then fades in
        text.pack(side="left")

        box.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - box.winfo_reqwidth()) // 2
        y = self.winfo_rooty() + (self.winfo_height() - box.winfo_reqheight()) // 2
        box.geometry(f"+{x}+{y}")
        def cover():  # keep the dark layer exactly over the window, even if it moves
            shade.geometry(f"{self.winfo_width()}x{self.winfo_height()}"
                           f"+{self.winfo_rootx()}+{self.winfo_rooty()}")

        cover()
        shade.attributes("-alpha", 0)
        shade.deiconify()
        shade.attributes("-topmost", True)
        box.deiconify()
        box.attributes("-topmost", True)
        box.lift()  # the notice sits above the dark layer
        started = time.monotonic()

        def animate():
            if not box.winfo_exists():
                return
            t = time.monotonic() - started
            sweep.place_configure(relwidth=1 - (1 - min(1, t / .32)) ** 3)
            text.configure(fg=blend(CARD, TEXT, min(1, t / .25)))
            cover()
            shade.attributes("-alpha", .6 * min(1, t / .25))
            if t > 1.3:  # about a second on screen, then fade out
                left = 1 - (t - 1.3) / .5
                if left <= 0:
                    box.destroy()
                    shade.destroy()
                    return
                box.attributes("-alpha", left)
                shade.attributes("-alpha", .6 * left)
            box.after(16, animate)

        animate()

    def dialog(self, title, message):
        win = tk.Toplevel(self, bg=BG)
        win.title(title)
        win.transient(self)
        win.resizable(False, False)
        card = Card(win, 18)
        card.pack(padx=px(12), pady=px(12))
        label(card.body, title, 13, bold=True).pack(fill="x", pady=(0, px(8)))
        rows = sum(1 + len(part) // 58 for part in message.split("\n"))
        text = tk.Text(card.body, width=62, height=min(rows, 18), wrap="word", bg=CARD, fg=TEXT, bd=0,
                       highlightthickness=0, font=(FONT, 10))
        text.insert("1.0", message)
        text.configure(state="disabled")
        text.pack()
        ok = Button(card.body, "OK", win.destroy, primary=True)
        ok.pack(anchor="e", pady=(px(10), 0))
        win.bind("<Escape>", lambda e: win.destroy())
        win.geometry(f"+{self.winfo_rootx() + px(200)}+{self.winfo_rooty() + px(110)}")
        dark_title(win)

        def hold():
            try:
                win.grab_set()
                ok.focus_set()
            except tk.TclError:
                pass

        win.after(100, hold)

    # ----- map list

    def open_app(self, start_file):
        """Run the loading screen. A map is only loaded if one was passed to the app."""
        started = time.monotonic()
        if start_file and os.path.isfile(start_file):
            self.select(os.path.abspath(start_file))

        def loading():
            busy = (self.worker and self.worker.is_alive()) or not self.queue.empty()
            self.splash.goal = max(self.splash.goal, .65 * self.bar.value / 100 + .3) if busy else 1
            if busy or self.splash.shown < .995 or time.monotonic() - started < 1.5:  # let the bar finish
                self.after(50, loading)
                return
            self.reveal()

        self.after(50, loading)

    def see_through(self, level):
        try:
            self.attributes("-alpha", level)
        except tk.TclError:
            pass

    def reveal(self):
        """Dissolve the loading screen into the main menu. The app window itself stays solid."""
        if self.state() == "iconic":  # minimized: nothing to animate
            self.splash.destroy()
            return
        # a copy of the loading screen sits exactly on top, then slowly fades off the finished app
        cover = tk.Toplevel(self, bg=BG)
        cover.overrideredirect(True)
        cover.geometry(f"{self.winfo_width()}x{self.winfo_height()}+{self.winfo_rootx()}+{self.winfo_rooty()}")
        cover.after(5000, cover.destroy)  # safety net: it can never stay stuck on screen
        copy = Splash(cover, self.logo)
        copy.after_cancel(copy.timer)  # a still picture is enough
        copy.step, copy.goal, copy.shown, copy.timer = self.splash.step, 1, 1, None
        cover.attributes("-topmost", True)
        self.update()
        copy.draw()
        self.update_idletasks()
        self.splash.destroy()  # the app now draws itself, hidden under the copy
        self.after(300, self.dissolve, cover)

    def dissolve(self, cover, started=None):
        started = started or time.monotonic()
        t = min(1, (time.monotonic() - started) / 1.6)  # seconds the blend takes
        if t < 1 and cover.winfo_exists():
            cover.attributes("-alpha", 1 - t * t * (3 - 2 * t))  # gentle start and finish
            self.after(15, self.dissolve, cover, started)
        else:
            cover.destroy()

    def select(self, path):
        self.path = path
        self.field.show(path)
        self.scan()

    def browse(self):
        start = MODS if os.path.isdir(MODS) else HOME
        path = filedialog.askopenfilename(title="Pick your map", initialdir=start,
                                          filetypes=[("Map zip", "*.zip")])
        if path:
            self.choose(path)

    def choose(self, path):
        if not level_names(path):
            self.dialog("Not a map", "That .zip doesn't contain a BeamNG map.")
            return
        self.select(os.path.abspath(path))

    # ----- mods dropdown

    def toggle_mods(self):
        if self.mods_box:
            self.close_mods()
            return
        zips = [(name, folder) for folder, _, files in os.walk(MODS)  # includes mods\repo
                for name in files
                if name.lower().endswith(".zip") and level_names(os.path.join(folder, name))]
        zips.sort(key=lambda z: (z[0].lower(), z[1].lower()))

        box = self.mods_box = tk.Frame(self, bg=CARD, highlightthickness=1, highlightbackground=LINE)
        tree = ttk.Treeview(box, columns=("name", "path"), show="headings", selectmode="browse",
                            height=max(1, min(len(zips), 10)))
        tree.heading("name", text="Name", anchor="w")
        tree.heading("path", text="Path", anchor="w")
        tree.column("name", width=px(260), stretch=False)
        tree.column("path", width=px(300))
        scroll = ttk.Scrollbar(box, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        for i, (name, folder) in enumerate(zips):
            tree.insert("", "end", iid=str(i), values=(name, folder))
        if not zips:
            tree.insert("", "end", iid="none", values=("No maps found", MODS))

        def pick(row):
            if row and row != "none":
                name, folder = zips[int(row)]
                self.close_mods()
                self.choose(os.path.join(folder, name))

        tree.bind("<ButtonRelease-1>", lambda e: tree.identify_region(e.x, e.y) == "cell"
                  and pick(tree.identify_row(e.y)))
        tree.bind("<Return>", lambda e: pick(tree.focus()))
        box.place(in_=self.pick_row, x=0, rely=1, y=px(4), relwidth=1)
        tk.Misc.tkraise(box)
        for widget in (box, tree, scroll):
            self.register_drop(widget)
        if zips:
            tree.focus_set()
            tree.focus("0")
            tree.selection_set("0")

    def close_mods(self):
        if self.mods_box:
            self.mods_box.destroy()
            self.mods_box = None

    def click_away(self, event):
        """Close the dropdown on a click anywhere outside it."""
        if self.mods_box and event.widget is not self.mods_btn \
                and not str(event.widget).startswith(str(self.mods_box)):
            self.close_mods()

    def enable_drop(self):
        """Accept a map dropped anywhere on the window."""
        try:
            if TkinterDnD is None:
                raise RuntimeError("The tkinterdnd2 add-on isn't installed.")
            getattr(TkinterDnD, "require", getattr(TkinterDnD, "_require", None))(self)
            widgets = [self]
            self.glow = tk.Canvas(self, bg=BG, highlightthickness=0)  # shown while dragging
            while widgets:
                widget = widgets.pop()
                widgets += widget.winfo_children()
                self.register_drop(widget)
        except Exception as e:  # say why, the rest of the app still works
            self.after(4000, self.dialog, "Drag and drop is off",
                       f"{e}\n\nYou can still use Browse.")

    def register_drop(self, widget):
        if not hasattr(self, "glow"):  # drag and drop isn't available
            return
        widget.drop_target_register(DND_FILES)
        widget.dnd_bind("<<DropEnter>>", self.drag_over)
        widget.dnd_bind("<<DropPosition>>", self.drag_over)
        widget.dnd_bind("<<DropLeave>>", self.drag_out)
        widget.dnd_bind("<<Drop>>", self.dropped)

    def drag_over(self, event):
        self.close_mods()
        self.drag_left = None
        if not self.glow_on and not self.splash.winfo_exists():
            self.glow_on, self.glow_start = True, time.monotonic()
            self.glow.place(x=0, y=0, relwidth=1, relheight=1)
            tk.Misc.tkraise(self.glow)
            self.draw_glow()
        return event.action

    def drag_out(self, event):
        # moving between widgets also "leaves", so wait a moment before hiding
        self.drag_left = time.monotonic()

    def hide_glow(self):
        self.glow_on, self.drag_left = False, None
        self.glow.place_forget()
        if self.glow_timer:
            self.after_cancel(self.glow_timer)
            self.glow_timer = None

    def draw_glow(self):
        """Orange lights running around the edge, ripples and a bouncing arrow."""
        now = time.monotonic()
        if self.drag_left and now - self.drag_left > .15:
            self.hide_glow()
            return
        t = now - self.glow_start
        grow = 1 - (1 - min(1, t / .25)) ** 3  # everything eases in
        c, w, h = self.glow, self.winfo_width(), self.winfo_height()
        c.delete("all")
        x, y = w // 2, h // 2 - px(30)

        for i in range(3):  # ripples spreading from the middle
            phase = (t * .6 + i / 3) % 1
            r = px(60) + phase * px(190)
            c.create_oval(x - r, y - r, x + r, y + r, width=px(2),
                          outline=blend(BG, ACCENT, (1 - phase) * .6 * grow))

        r = px(54) * grow
        c.create_oval(x - r, y - r, x + r, y + r, fill=ACCENT, outline="")
        arrow = ((-9, -26), (9, -26), (9, 0), (24, 0), (0, 26), (-24, 0), (-9, 0))
        for lag, strength in ((.09, .2), (.06, .35), (.03, .55), (0, 1)):  # earlier positions, faded
            drop = math.sin((t - lag) * 6) * px(7)
            c.create_polygon([v for ax, ay in arrow for v in (x + px(ax) * grow, y + px(ay) * grow + drop)],
                             fill=blend(ACCENT, "#1b0f05", strength), outline="")

        busy = self.worker and self.worker.is_alive()
        c.create_text(x, y + px(120), text="Hold on, still busy" if busy else "Drop your map here",
                      fill=blend(BG, TEXT, grow), font=(FONT, 22, "bold"))
        c.create_text(x, y + px(154), text=".zip files only", fill=blend(BG, DIM, grow), font=(FONT, 11))

        # dashes marching around the border
        inset, thick = px(16), px(5)
        wide, tall = w - 2 * inset, h - 2 * inset
        around, step, dash = 2 * (wide + tall), px(36), px(20)

        def point(d):
            d %= around
            if d < wide:
                return inset + d, inset
            if d < wide + tall:
                return inset + wide, inset + d - wide
            if d < 2 * wide + tall:
                return inset + wide - (d - wide - tall), inset + tall
            return inset, inset + tall - (d - 2 * wide - tall)

        count = max(1, around // step)
        for i in range(count):
            d = i * around / count + t * px(90)
            shine = .5 + .5 * math.sin(i / count * math.tau * 2 - t * 5)
            c.create_line(*point(d - px(12)), *point(d - px(6)), *point(d), width=thick,
                          capstyle="round", fill=blend(BG, ACCENT, .2 * grow))  # trail
            c.create_line(*point(d), *point(d + dash / 2), *point(d + dash), width=thick,
                          capstyle="round", fill=blend(BG, ACCENT, (.35 + .65 * shine) * grow))
        self.glow_timer = self.after(16, self.draw_glow)

    def dropped(self, event):
        self.hide_glow()
        files = self.tk.splitlist(event.data)
        self.after(10, self.load_dropped, files)  # let Explorer finish the drop first
        return event.action

    def load_dropped(self, files):
        if self.splash.winfo_exists():
            return
        if self.worker and self.worker.is_alive():
            self.status.set("Busy. Wait for it to finish or click Cancel, then drop the map again.")
            return
        zips = [f for f in files if f.lower().endswith(".zip")]
        if not zips:
            self.toast("That's not a .zip, dummy")
            return
        path = next((f for f in zips if level_names(f)), None)
        if not path:
            self.dialog("Not a map", "Drop a .zip file that contains a BeamNG map.")
            return
        self.close_about()
        self.select(path)

    def selected(self):
        return self.path

    def clear(self):
        self.types, self.kinds, self.report, self.big = [], {}, "", set()
        self.fill_tree()
        self.show_report("")

    # ----- background work

    def set_busy(self, on):
        state = "disabled" if on else "normal"
        self.close_mods()
        for w in (self.go_btn, self.restore_btn, self.mods_btn):
            w.configure(state=state)
        self.field.enabled = not on
        self.field.configure(cursor="arrow" if on else "hand2")
        self.field.draw()
        self.cancel_btn.configure(state="normal" if on else "disabled")

    def run(self, kind, work):
        self.cancel.clear()
        self.set_busy(True)
        self.dot.configure(fg=ACCENT)

        def job():
            try:
                self.queue.put((kind, work()))
            except Cancelled:
                self.queue.put(("cancelled", None))
            except PermissionError as e:
                self.queue.put(("error", f"Windows blocked a file. Close BeamNG and try again.\n\n{e}"))
            except Exception as e:
                self.queue.put(("error", f"{type(e).__name__}: {e}"))

        self.worker = threading.Thread(target=job, daemon=True)
        self.worker.start()

    def progress(self, fraction, name):
        self.queue.put(("progress", (fraction, name)))

    def scan(self):
        path = self.selected()
        if path:
            self.clear()
            self.status.set("Scanning your map. Large maps can take a while...")
            self.run("scanned", lambda: analyze(path, self.progress, self.cancel))

    def start(self):
        path = self.selected()
        if not path:
            self.dialog("No map", "Choose a map first.")
            return
        mode, max_tex, install = self.mode.get(), TEXTURES[self.texture.get()], self.install.get()
        kinds = dict(self.kinds)
        if mode == "custom":
            MODES["run"], mode = dict(MODES["custom"]), "run"

        MODES[mode].update(no_grass=self.no_grass.get(), rocks=self.rocks.get(), collision=self.collision.get())
        MODES[mode].update({k: v.get() for k, v in self.extra.items()})
        self.save_settings()

        def work():
            before = os.path.getsize(path)
            if install:
                os.makedirs(MODS, exist_ok=True)
            dest = output_path(path, install)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            stats = optimize(path, dest, mode, max_tex, kinds, self.progress, self.cancel)
            self.progress(1, "Checking the new map...")
            check_map(path, dest)
            sizes = f"Zip size: {mb(before)} before, {mb(os.path.getsize(dest))} after"
            backup = problem = None
            if install and inside(path, MODS):
                os.makedirs(BACKUPS, exist_ok=True)
                backup = free_name(os.path.join(BACKUPS, os.path.basename(path)))
                try:
                    shutil.move(path, backup)
                except OSError as e:
                    problem, backup = f"Could not move the original out of mods: {e}", None
            twins = []
            if install:
                levels = level_names(dest)
                for folder in (MODS, os.path.join(MODS, "repo")):
                    if os.path.isdir(folder):
                        for name in os.listdir(folder):
                            other = os.path.join(folder, name)
                            if (name.lower().endswith(".zip") and os.path.abspath(other) != os.path.abspath(dest)
                                    and levels & level_names(other)):
                                twins.append(other)
            return dict(sizes=sizes, dest=dest, stats=stats, backup=backup, problem=problem, twins=twins)

        self.status.set("Building your optimized map...")
        self.run("done", work)

    def poll(self):
        try:
            while True:
                kind, data = self.queue.get_nowait()
                if kind == "progress":
                    self.bar["value"] = data[0] * 100
                    self.status.set(data[1][-95:])
                    continue
                if kind != "pillow":
                    self.set_busy(False)
                    self.dot.configure(fg=BAD if kind == "error" else GOOD if kind in ("scanned", "done") else DIM)
                self.bar["value"] = 100 if kind in ("scanned", "done") else 0
                if kind == "scanned":
                    self.report, self.types, self.big = data
                    self.fill_tree()
                    self.show_report(self.report)
                    total = sum(c for _, c, _ in self.types)
                    self.status.set("Scan complete. Check your settings, then make the optimized map.")
                elif kind == "done":
                    self.finished(data)
                elif kind == "cancelled":
                    self.status.set("Cancelled. Your files were not changed.")
                elif kind == "error":
                    self.status.set("Something went wrong.")
                    self.dialog("Error", data)
                elif kind == "pillow":
                    self.pillow_done(data)
        except queue.Empty:
            pass
        self.after(100, self.poll)

    def finished(self, r):
        lines = ["Your new map is saved here:", r["dest"], r["sizes"], "Safety check passed.", ""]
        lines += [f"{v:,}  {k}" for k, v in r["stats"].items()]
        if r["backup"]:
            lines += ["", "Your original map was backed up to:", r["backup"]]
        if r["problem"]:
            lines += ["", r["problem"], "Close BeamNG and move it out yourself."]
        if r["twins"]:
            lines += ["", "Warning: these files in mods contain the same map. Move them out:"] + r["twins"]
        lines += ["", "Next: clear the cache in the BeamNG launcher, then load the map.",
                  "BeamMP server: put the new zip in Resources/Client and remove the old one."]
        self.status.set("Done. Saved " + os.path.basename(r["dest"]))
        self.dialog("Done", "\n".join(lines))
        if r["backup"]:
            self.path = r["backup"]
            self.field.show(self.path)

    # ----- vegetation list and report

    def fill_tree(self):
        self.tree.delete(*self.tree.get_children())
        for index, (name, count, kind) in enumerate(self.types):
            if self.search.get().lower() not in name.lower():
                continue
            kind = self.kinds.get(name, kind)
            keep = share(self.mode.get(), kind, self.rocks.get(), name in self.big)
            action = "keep all" if keep == 1 else "REMOVE" if keep == 0 else f"keep {keep:.0%}"
            self.tree.insert("", "end", iid=str(index), values=(name, f"{count:,}", KINDS[kind], action), tags=("cut" if keep < 1 else "stay",))
        self.update_stats()

    def change_kind(self, event):
        row = self.tree.identify_row(event.y)
        if not row:
            return
        name, _, detected = self.types[int(row)]
        order = list(KINDS)
        self.kinds[name] = order[(order.index(self.kinds.get(name, detected)) + 1) % len(order)]
        top = self.tree.yview()[0]
        self.fill_tree()
        self.tree.yview_moveto(top)
        self.tree.selection_set(row)

    def show_report(self, text):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.text.configure(state="disabled")

    def save_report(self):
        if not self.report:
            self.dialog("No report yet", "There's no report yet. Wait for the map scan to finish.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile="map_report.txt",
                                            filetypes=[("Text", "*.txt")])
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.report + "\n")

    # ----- pillow

    def install_pillow(self):
        self.pillow_btn.configure(state="disabled", text="Installing...")

        def job():
            try:
                r = subprocess.run([sys.executable, "-m", "pip", "install", "pillow"],
                                   capture_output=True, text=True, timeout=600)
                self.queue.put(("pillow", "" if r.returncode == 0 else r.stderr[-800:]))
            except Exception as e:
                self.queue.put(("pillow", str(e)))

        threading.Thread(target=job, daemon=True).start()

    def pillow_done(self, error):
        importlib.invalidate_caches()
        load_pillow()
        if Image is not None:
            self.pillow_btn.configure(text="Pillow installed")
        else:
            self.pillow_btn.configure(state="normal", text="Install Pillow (for PNG textures)")
            self.dialog("Pillow", error or "Installed. Close this app and open it again.")


def main():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    App(sys.argv[1] if len(sys.argv) > 1 else None).mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        messagebox.showerror("BeamNG Map Optimizer crashed", traceback.format_exc())
