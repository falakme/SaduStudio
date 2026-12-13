"""Bake Sculta's paired sheet vertices, cloth coordinates and occlusion for Three.js."""
from pathlib import Path
from tempfile import TemporaryDirectory
import struct
import subprocess

import numpy as np

HERE = Path(__file__).resolve().parent
TARGET = HERE.parents[1] / "static" / "scarf.mesh"
COLUMNS = 33
STEPS = 4
SHOULDER = 31


def sculta_sheet():
    with TemporaryDirectory() as tmp:
        obj = Path(tmp) / "scarf.obj"
        subprocess.run(["sculta", "eval", "--strict", "--out", obj, HERE / "scarf.sculta"], check=True)
        # Sculta 0.4.6 interleaves the two faces of each point of a sheet.
        points = [line.split()[1:] for line in obj.read_text().splitlines() if line.startswith("v ")]
    grid = np.asarray(points, dtype=float).reshape(-1, COLUMNS, 2, 3)
    if not np.allclose(np.linalg.norm(grid[:, :, 0] - grid[:, :, 1], axis=-1), 3, atol=.001):
        raise ValueError("Expected two skins of 3 mm cloth")
    return grid[..., [0, 2, 1]] * [1, 1, -1]


def refine(grid):
    # Cubic interpolation along the warp keeps both of Sculta's selvedges intact.
    tangents = np.gradient(grid, axis=0)
    t = np.arange(STEPS)[:, None, None, None] / STEPS
    rows = []
    for i in range(len(grid) - 1):
        delta = grid[i + 1] - grid[i]
        rows.append(grid[i] + t*t*(3-2*t)*delta + t*(1-t)*((1-t)*tangents[i] - t*tangents[i+1]))
    return np.concatenate([*rows, grid[-1:]])


def occlusion(grid, sheet):
    # Treat each broad quad as a little occluding disc. This bakes the shadow
    # between overlapping folds once, independent of the customer's yarn colors.
    centers = (grid[:-1, :-1] + grid[1:, :-1] + grid[:-1, 1:] + grid[1:, 1:]) / 4
    areas = np.cross(grid[1:, 1:] - grid[:-1, :-1], grid[1:, :-1] - grid[:-1, 1:]) / 2
    points = sheet.reshape(-1, 3)
    normals = (sheet - sheet.mean(axis=2, keepdims=True)).reshape(-1, 3) / 1.5
    shade = np.empty(len(points))
    for start in range(0, len(points), 128):
        batch = slice(start, start + 128)
        rays = centers.reshape(-1, 3) - points[batch, None]
        distance2 = np.einsum('ijk,ijk->ij', rays, rays)
        facing = np.maximum(0, np.einsum('ijk,ik->ij', rays, normals[batch]))
        size = np.abs(np.einsum('ijk,jk->ij', rays, areas.reshape(-1, 3)))
        shadow = facing * size / (np.pi * (distance2 + 48)**2) / (1 + distance2 / 10000)
        shade[batch] = .12 + .88 * np.exp(-2.2 * shadow.sum(axis=1))
    return shade.reshape(sheet.shape[:-1])


def coordinates(mid):
    # Measure each weft across the folds to compensate for uneven spline spacing.
    span = np.linalg.norm(np.diff(mid, axis=1), axis=-1)
    u = np.pad(span.cumsum(axis=1), ((0, 0), (1, 0)))
    u /= u[:, -1:]
    # Extra yarn gathers inside the turned lip and under the shoulder.
    row = np.arange(len(mid))[:, None] / STEPS
    lip = np.exp(-((row - 16.5) / 4.2)**4)
    shoulder = np.exp(-((row - 32) / 2.7)**2)
    u += (1.65 * lip + 1.15 * shoulder) * u * (1 - u)**3
    # Fit repeats to each fold. The lettering takes one full artwork on the
    # exposed drop. The reverse and the neck carry the unlettered weave.
    step = np.linalg.norm(np.diff(mid, axis=0), axis=-1)
    arc = np.pad(step.cumsum(axis=0), ((1, 0), (0, 0)))
    split = SHOULDER * STEPS
    v = np.empty_like(u)
    knots = [(0, 4), (6, 3), (11, 2.46), (20, 1.91), (SHOULDER, 1)]
    for (start, high), (end, low) in zip(knots, knots[1:]):
        a, b = start * STEPS, end * STEPS
        distance = (arc[a:b] - arc[a]) / (arc[b] - arc[a])
        v[a:b] = high + (low - high) * distance.mean(axis=1, keepdims=True)
    remaining = arc[-1] - arc[split:]
    drop = remaining / remaining[0]
    # The shoulder is oblique, but the weft settles toward horizontal below
    # the fold. Correct for shear so the lettering follows the hanging yarn.
    height = mid[split:, :, 1] - mid[-1, :, 1]
    shear = (height - height.mean(axis=1, keepdims=True)) / remaining[0].mean()
    v[split:] = drop + .85 * np.sin(np.pi * drop)**2 * shear
    return u, v


def on_form(grid):
    # Open the flattened wrap around the neck and bring both ends over the
    # chest. Offsets are in mm, indexed by the cross sections in scarf.sculta.
    mid = grid.mean(axis=2)
    x, y, z = mid.transpose(2, 0, 1)
    z += np.array([
        121, 122, 137, 133, 114, 102, 96,                  # short drop
        96, 101, 94, 75, 68, 68,                           # inner wrap
        78, 88, 95, 99, 99, 97, 95, 78,                  # cowl
        38, 4, -14, -14, -14, -14, -12,                 # back
        -9, 4, 24, 51, 74,                               # shoulder
        86, 94, 96, 97, 93, 91, 92, 93                   # long drop
    ])[:, None]
    # Curve the drops inwards around the sides of the torso.
    z[:7] -= 34 * (x[:7] / 138)**2
    z[:4] += np.array([24, 23, 16, 9])[:, None] * np.linspace(0, 1, COLUMNS)**6
    z[32:] -= 19 * (x[32:] / 138)**2
    x[3:7] += np.array([6, 15, 12, 4])[:, None]
    x[19:23] -= np.array([4, 12, 10, 5])[:, None]
    x[28:34] += np.array([6, 14, 21, 22, 14, 5])[:, None]
    # Settle the loose loop onto the shoulders. Fold the inner layer lower
    # than the back collar, then draw in the fabric over the sternum.
    collar = np.clip((y-140)/100, 0, 1)
    x[12:15] += np.array([4, 1, -2])[:, None]
    x *= 1 - .20*collar
    z -= np.maximum(0, z-85) * (.21 + .32*collar) * np.clip((y+105)/200, 0, 1)
    z += np.maximum(0, -z-46) * .48*collar
    y[5:16] -= np.array([6, 13, 22, 22, 19, 14, 10, 7, 5, 3, 1])[:, None] * collar[5:16]
    y[20:32] -= 22 * np.sin(np.linspace(0, np.pi, 12))[:, None]**0.5 * np.clip((y[20:32]-162)/35, 0, 1)
    # Rebuild both skins at the original thickness after bending the sheet.
    normal = np.cross(*np.gradient(mid, axis=(0, 1)))
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    if np.sum(normal * (grid[:, :, 1] - grid[:, :, 0])) < 0:
        normal *= -1
    return mid[:, :, None] + normal[:, :, None] * np.array([-1.5, 1.5])[:, None]


def bake(grid, target):
    sheet = refine(grid)
    u, v = coordinates(sheet.mean(axis=2))
    shade = occlusion(grid.mean(axis=2), sheet)
    sheet[..., 1] += 8
    # Signed positions in 1/8192 viewer units, two 16-bit UVs and a shade per face.
    packed = np.empty((*u.shape, 9), dtype='<i2')
    packed[..., :6] = np.rint(sheet.reshape(*u.shape, 6) * (8192 / 316))
    packed[..., 6] = np.rint(u * 16384)
    packed[..., 7] = np.rint(v * 4096)
    packed[..., 8] = np.rint(shade[..., 0]*255) + 256*np.rint(shade[..., 1]*255) - 32768
    target.write_bytes(struct.pack('<3H', *u.shape, SHOULDER * STEPS) + packed.tobytes())


if __name__ == "__main__":
    grid = sculta_sheet()
    bake(grid, TARGET)
    bake(on_form(grid), TARGET.with_name("scarf-worn.mesh"))
