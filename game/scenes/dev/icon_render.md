# icon_render.tscn

Renders the app icon's foreground: the taxi's tail mid-drift on a transparent background, written
to `assets/authored/icon/taxi_layer.png`, then quits. `tools/make_icon.py` lays it on the night
asphalt and writes every icon the exports read; re-run it after a render.

```
godot --path game --resolution 1024x1024 --windowed res://scenes/dev/icon_render.tscn -- --menu=off
```

Needs a window (`get_viewport().transparent_bg` and a drawn frame), not `--headless`. The pose is
the script's defaults; `--yaw=`, `--steer=`, `--cam=`, `--look=`, `--fov=`, `--puffs=` and `--out=`
override them for a trial render.

- `Lighting`: `clean_daylight.tscn`, instanced, so the taxi is lit and outlined as it drives. Its
  sky never shows: the viewport is transparent.
- `IconRender` (`icon_render.gd`): stands `taxi.tscn` on an undrawn slab, lets it settle on its
  springs, freezes and poses it, holds the brake lamps lit and adds the smoke. Nothing of the city
  is drawn (hard rule 7).
