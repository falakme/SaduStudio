# Sadu scarf modeling

[Scarf reference](../../static/scarf-sample.webp)

`scarf.sculta` describes a posed scarf as a single 3 mm thick sheet. Each row is a curve across the fabric, from the short hem through the neck wrap to the long hem. The pose approximates the photographed drape. Use the catalog for production dimensions.

From this directory, check the geometry and export the base shape with Sculta 0.4.6.

```sh
sculta eval --strict --out scarf.glb --render scarf.png --view iso scarf.sculta
```

Run `python3 build.py` with NumPy installed to rebuild [the standalone scarf](../../static/scarf.mesh) and [the fitted scarf](../../static/scarf-worn.mesh). The script runs Sculta in strict mode, refines the warp, maps the weave and bakes shadows between the folds. If you change the number of rows or columns, update the fold indices, column count and drape offsets in `on_form`.

The fitted pose opens the loop around the neck and curves the ends around the chest. The tailor's form is built from oval sections in `mannequin` in the studio renderer. Both poses use the same design. The Mannequin toggle only changes the 3D preview.

The [studio renderer](../../static/cloth.js) applies the customer's design to the cloth, adds the twisted fringe and places any lettering on the outward face of the long drop. Check the result from both sides in the scarf customizer.
