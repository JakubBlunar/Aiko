"""Register generated artwork onto Aiko's neutral plate and reject proportion drift.

The neutral front view is 1125 by 2048. A generated image may arrive at another
size. This tool scales and shifts it until the head matches, then copies pixels
only inside the requested region. Hair, face, neck, hands, shoes and tail stay
on the master unless the job explicitly includes them.

Build the canon once from the exported neutral PNG. ``prompt`` prints the brief
to give the image generator. ``place`` writes a registered composite, a
transparent layer, and a report. ``check`` scores a plate that was edited again
after placement.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage

# Measured on the 1125×2048 rest pose. Character left is +x (screen right).
STUDY_W, STUDY_H = 1125, 2048
EYES = ((518, 276), (605, 276))
COLLAR_Y = 468
NECK_Y = 364
SHOES_Y = 1760
TAIL_FROM_Y = 1390
HANDS = {
    "hand.right": (150, 880, 360, 1065),
    "hand.left": (770, 880, 960, 1065),
}
ACCESSORIES = {
    "accessory.head": (420, 10, 780, 180),
    "accessory.face": (490, 250, 640, 320),
    "accessory.mouth": (530, 310, 610, 390),
    "accessory.hand.left": (740, 840, 980, 1100),
    "accessory.hand.right": (150, 840, 400, 1100),
}

LOCK_CHANGED_MAX = 0.008
EDIT_COVERAGE_MIN = 0.02
CORE_CLEARED_MAX = 0.05
STRAY_FRACTION_MAX = 0.02
STRAY_MIN_PIXELS = 24
ALIGN_IOU_MIN = 0.80
GRADIENT_RATIO = (0.25, 4.0)
STYLE_MIN_PIXELS = 80
ALPHA_ON = 16

DEFAULT_REGION = {"outfit": "clothes", "emotion": "face"}
DEFAULT_EXTEND = {"outfit": 48, "emotion": 6, "accessory": 0, "repair": 4}
DEFAULT_MODE = {"outfit": "replace", "emotion": "replace", "accessory": "add", "repair": "replace"}


class ArtlockError(ValueError):
    """The plate or the job cannot be registered."""


def alpha_of(image):
    rgba = np.asarray(image.convert("RGBA"))
    return rgba, rgba[:, :, 3]


def bbox_of(mask):
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def scale_box(box, width, height):
    left, top, right, bottom = box
    sx, sy = width / STUDY_W, height / STUDY_H
    return (round(left * sx), round(top * sy), round(right * sx), round(bottom * sy))


def face_box(width, height):
    xs = [eye[0] for eye in EYES]
    ys = [eye[1] for eye in EYES]
    return scale_box((min(xs) - 40, min(ys) - 56, max(xs) + 40, max(ys) + 124), width, height)


def row_runs(alpha):
    opaque = alpha > ALPHA_ON
    runs = []
    for row in opaque:
        padded = np.pad(row, (1, 1))
        edges = np.diff(padded.astype(np.int8))
        starts = np.flatnonzero(edges == 1)
        ends = np.flatnonzero(edges == -1) - 1
        runs.append(list(zip(starts.tolist(), ends.tolist(), strict=True)))
    return runs


def center_run(runs, y, center_x):
    hit = [run for run in runs[y] if run[0] <= center_x <= run[1]]
    return hit[0] if hit else None


def tail_mask_from_runs(runs, height, width, tail_from, corridor_left, corridor_right):
    """Mark a tail that leaves the legs, stopping where it merges into the pant."""
    separate_left = []
    separate_right = []
    for y in range(tail_from, min(height, len(runs))):
        for start, end in runs[y]:
            if end < corridor_left - 8:
                separate_left.append(end)
            elif start > corridor_right + 8:
                separate_right.append(start)
    left_limit = max(separate_left) if separate_left else corridor_left - 16
    right_limit = min(separate_right) if separate_right else corridor_right + 16
    tail = np.zeros((height, width), dtype=bool)
    for y in range(tail_from, min(height, len(runs))):
        for start, end in runs[y]:
            if end < corridor_left - 8 or start > corridor_right + 8:
                tail[y, start:end + 1] = True
            elif start < corridor_left - 60:
                tail[y, start:min(end, left_limit) + 1] = True
            elif end > corridor_right + 60:
                tail[y, max(start, right_limit):end + 1] = True
    return tail


def span_across_center(runs, y, center_x):
    """The body width at this row, bridging the gap between the two legs."""
    row = runs[y]
    if not row:
        return None
    containing = center_run(runs, y, center_x)
    if containing:
        return containing
    left = [run for run in row if run[1] < center_x]
    right = [run for run in row if run[0] > center_x]
    if left and right:
        nearest_left = max(left, key=lambda run: run[1])
        nearest_right = min(right, key=lambda run: run[0])
        return (nearest_left[0], nearest_right[1])
    return min(row, key=lambda run: min(abs(run[0] - center_x), abs(run[1] - center_x)))


def measure_neck(image):
    """Y of the narrowest center run in the neck band of a front-view figure."""
    _rgba, alpha = alpha_of(image)
    opaque = alpha > ALPHA_ON
    bounds = bbox_of(opaque)
    if bounds is None:
        raise ArtlockError("The plate has no opaque pixels.")
    left, top, right, bottom = bounds
    center_x = (left + right) // 2
    span = bottom - top + 1
    runs = row_runs(alpha)
    y0 = top + int(span * 0.14)
    y1 = min(bottom, top + int(span * 0.24))
    best_y, best_w = None, None
    for y in range(y0, y1 + 1):
        run = center_run(runs, y, center_x)
        if run is None:
            continue
        width = run[1] - run[0] + 1
        if best_w is None or width < best_w:
            best_y, best_w = y, width
    if best_y is None:
        raise ArtlockError("Could not find a neck in the upper quarter of the figure.")
    return best_y


def measure_eyes(image, box):
    rgba, _alpha = alpha_of(image)
    left, top, right, bottom = box
    view = rgba[top:bottom + 1, left:right + 1]
    red = ((view[:, :, 3] > 220) & (view[:, :, 0] > 160) & (view[:, :, 1] < 90)
           & (view[:, :, 2] < 110) & (view[:, :, 0] > view[:, :, 1] + 70))
    ys, xs = np.where(red)
    if len(xs) < 40:
        return None
    xs = xs + left
    order = np.argsort(xs)
    xs, ys = xs[order], ys[order] + top
    gap = np.flatnonzero(np.diff(xs) > 12)
    if len(gap) != 1:
        return None
    split = int(gap[0]) + 1
    clusters = ((xs[:split], ys[:split]), (xs[split:], ys[split:]))
    if min(len(part[0]) for part in clusters) < 20:
        return None
    return tuple((int(part[0].mean()), int(part[1].mean())) for part in clusters)


def _rect(mask, box):
    left, top, right, bottom = box
    left = max(0, left)
    top = max(0, top)
    right = min(mask.shape[1] - 1, right)
    bottom = min(mask.shape[0] - 1, bottom)
    if left <= right and top <= bottom:
        mask[top:bottom + 1, left:right + 1] = True


def build_regions(image):
    """Silhouette regions for the Aiko rest pose. Masks are boolean arrays."""
    _rgba, alpha = alpha_of(image)
    height, width = alpha.shape
    opaque = alpha > ALPHA_ON
    bounds = bbox_of(opaque)
    if bounds is None:
        raise ArtlockError("The plate has no opaque pixels.")
    left, top, right, bottom = bounds
    center_x = (left + right) // 2
    neck_y = measure_neck(image)
    expected = round(NECK_Y * height / STUDY_H)
    if abs(neck_y - expected) > 40:
        raise ArtlockError(
            f"Neck at y={neck_y} is away from the rest-pose study (near {expected}). "
            "Export the front rest pose and build the canon from that plate.")
    collar = round(COLLAR_Y * height / STUDY_H)
    shoes_y = round(SHOES_Y * height / STUDY_H)
    tail_from = round(TAIL_FROM_Y * height / STUDY_H)
    runs = row_runs(alpha)
    calf_band = range(round(0.80 * (bottom - top)) + top, round(0.90 * (bottom - top)) + top)
    edges = [span_across_center(runs, y, center_x) for y in calf_band]
    edges = [run for run in edges if run]
    if not edges:
        raise ArtlockError("Could not measure the leg corridor.")
    corridor_l = int(np.median([run[0] for run in edges]))
    corridor_r = int(np.median([run[1] for run in edges]))
    tail = tail_mask_from_runs(runs, height, width, tail_from, corridor_l, corridor_r)
    tail &= opaque
    hands = np.zeros_like(opaque)
    named = {}
    for name, box in HANDS.items():
        part = np.zeros_like(opaque)
        _rect(part, scale_box(box, width, height))
        part &= opaque
        named[name] = part
        hands |= part
    face = np.zeros_like(opaque)
    _rect(face, face_box(width, height))
    head = opaque.copy()
    head[collar:, :] = False
    clothes = opaque.copy()
    clothes[:collar, :] = False
    clothes[shoes_y:, :] = False
    clothes &= ~hands
    clothes &= ~tail
    shoes = opaque.copy()
    shoes[:shoes_y, :] = False
    shoes &= ~tail
    regions = {"head": head, "face": face, "clothes": clothes, "hands": hands,
               "shoes": shoes, "tail": tail, **named}
    for name, box in ACCESSORIES.items():
        mask = np.zeros_like(opaque)
        _rect(mask, scale_box(box, width, height))
        regions[name] = mask
    meta = {
        "canvas": [width, height],
        "bounds": [left, top, right, bottom],
        "centerX": center_x,
        "neckY": neck_y,
        "collarY": collar,
        "eyes": {"expected": [list(eye) for eye in EYES]},
        "lighting": _lighting(image, opaque),
        "headColors": _head_colors(image, head),
    }
    found = measure_eyes(image, face_box(width, height))
    if found:
        meta["eyes"]["measured"] = [list(eye) for eye in found]
    return regions, meta


def _lighting(image, opaque):
    rgba, _alpha = alpha_of(image)
    sample = opaque[:, :]
    # Coarse grid so a full plate stays cheap.
    sample = sample.copy()
    sample[::2, :] = False
    sample[:, ::2] = False
    rgb = rgba[:, :, :3].astype(np.float32)
    mid = rgba.shape[1] // 2
    left = sample.copy()
    left[:, mid:] = False
    right = sample.copy()
    right[:, :mid] = False

    def lum(mask):
        picked = rgb[mask]
        if len(picked) == 0:
            return 0.0
        return float(picked.mean())

    left_l, right_l = lum(left), lum(right)
    if abs(left_l - right_l) < 8:
        return "Soft light falls evenly from the front."
    side = "screen-left" if left_l > right_l else "screen-right"
    return f"Soft light is stronger on the {side}."


def _head_colors(image, head, limit=5):
    rgba, _alpha = alpha_of(image)
    pixels = rgba[head & (rgba[:, :, 3] > 200)][:, :3]
    if len(pixels) == 0:
        return []
    step = max(1, len(pixels) // 4000)
    sample = pixels[::step]
    buckets = {}
    for red, green, blue in sample:
        key = (int(red) // 32 * 32, int(green) // 32 * 32, int(blue) // 32 * 32)
        buckets[key] = buckets.get(key, 0) + 1
    ranked = sorted(buckets, key=buckets.get, reverse=True)[:limit]
    total = sum(buckets.values())
    return [{"rgb": list(color), "share": round(buckets[color] / total, 3)} for color in ranked]


def _save_mask(path, mask):
    Image.fromarray(mask.astype(np.uint8) * 255, "L").save(path)


def write_preview(master, regions, path):
    arr = np.array(master.convert("RGBA"))
    order = ("head", "clothes", "shoes", "hands", "tail", "face")
    colors = {"head": (40, 180, 220), "clothes": (40, 90, 220), "shoes": (180, 180, 40),
              "hands": (40, 180, 80), "tail": (230, 140, 40), "face": (220, 50, 80)}
    for name in order:
        mask = regions[name]
        for channel, value in enumerate(colors[name]):
            arr[mask, channel] = (arr[mask, channel].astype(np.uint16) * 45 // 100
                                  + int(value) * 55 // 100)
    preview = Image.fromarray(arr, "RGBA")
    preview.thumbnail((640, 1160), Image.Resampling.BOX)
    preview.save(path)


def build_canon(neutral, out):
    image = ImageOps.exif_transpose(Image.open(neutral)).convert("RGBA")
    regions, meta = build_regions(image)
    out.mkdir(parents=True, exist_ok=True)
    mask_dir = out / "masks"
    mask_dir.mkdir(exist_ok=True)
    for name, mask in regions.items():
        _save_mask(mask_dir / f"{name}.png", mask)
    write_preview(image, regions, out / "regions.png")
    style = style_stats(np.asarray(image), regions["clothes"])
    meta.update({
        "neutral": str(neutral.resolve()),
        "style": style,
        "masks": sorted(regions),
        "promptRules": prompt_rules(),
    })
    text = json.dumps(meta, indent=2) + "\n"
    (out / "canon.json").write_text(text, encoding="utf-8", newline="\n")
    return meta


def prompt_rules():
    return (
        "Cel-shaded anime illustration with soft gradients and a thin dark contour. "
        "Cool white hair, red eyes, pale skin, white cat ears with pink insides, "
        "and a fluffy white tail. Flat single-color background."
    )


def load_canon(directory):
    path = directory / "canon.json"
    if not path.is_file():
        raise ArtlockError(f"No canon at {path}. Run the canon command on the neutral plate.")
    meta = json.loads(path.read_text(encoding="utf-8"))
    masks = {}
    for name in meta["masks"]:
        with Image.open(directory / "masks" / f"{name}.png") as file:
            masks[name] = np.asarray(file.convert("L")) > 127
    return meta, masks


def load_job(path):
    path = Path(path)
    if not path.is_file():
        raise ArtlockError(f"Job not found: {path}")
    job = json.loads(path.read_text(encoding="utf-8"))
    kind = job.get("kind")
    if kind not in DEFAULT_MODE:
        raise ArtlockError("kind must be outfit, emotion, accessory, or repair.")
    if not str(job.get("brief", "")).strip():
        raise ArtlockError("The job needs a brief describing the change.")
    job.setdefault("mode", DEFAULT_MODE[kind])
    if job["mode"] not in ("replace", "add"):
        raise ArtlockError("mode must be replace or add.")
    job.setdefault("extend", DEFAULT_EXTEND[kind])
    if kind == "repair":
        if "mask" not in job:
            raise ArtlockError("A repair job needs a mask path.")
    elif "region" not in job:
        if kind not in DEFAULT_REGION:
            raise ArtlockError("An accessory job needs a region: " + ", ".join(ACCESSORIES))
        job["region"] = DEFAULT_REGION[kind]
    job.setdefault("include", [])
    job.setdefault("requireChange", True)
    job.setdefault("checkStyle", True)
    return job


def edit_mask(masks, job, master_shape):
    if job["kind"] == "repair":
        return _load_user_mask(job, master_shape)
    names = [job["region"], *job["include"]]
    missing = [name for name in names if name not in masks]
    if missing:
        raise ArtlockError(f"Unknown region {missing[0]}. Known: {', '.join(sorted(masks))}")
    edit = np.zeros(master_shape, dtype=bool)
    for name in names:
        edit |= masks[name]
    if not edit.any():
        raise ArtlockError("The edit mask is empty.")
    return edit


def _load_user_mask(job, shape):
    path = Path(job["mask"])
    if not path.is_file():
        raise ArtlockError(f"Repair mask not found: {path}")
    with Image.open(path) as file:
        mask = np.asarray(file.convert("L")) > 127
    if mask.shape != shape:
        raise ArtlockError("The repair mask must match the master canvas.")
    if not mask.any():
        raise ArtlockError("The repair mask is empty.")
    return mask


def lock_mask(alpha, edit, mode):
    opaque = alpha > ALPHA_ON
    if mode == "add":
        return opaque
    return opaque & ~edit


def iou(left, right):
    union = np.logical_or(left, right).sum()
    if union == 0:
        return 0.0
    return float(np.logical_and(left, right).sum()) / float(union)


def keyed(image):
    """Return an RGBA image whose background is transparent."""
    rgba = ImageOps.exif_transpose(image).convert("RGBA")
    arr = np.asarray(rgba).astype(np.int16)
    if arr[:, :, 3].min() < 250:
        return rgba
    corners = np.stack([arr[0, 0, :3], arr[0, -1, :3], arr[-1, 0, :3], arr[-1, -1, :3]])
    background = np.median(corners, axis=0)
    if np.max(np.abs(corners - background)) > 18:
        return rgba
    distance = np.abs(arr[:, :, :3] - background).max(axis=2)
    arr[:, :, 3] = np.where(distance > 28, 255, 0)
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


def _paste_bool(src, shape, ox, oy):
    canvas = np.zeros(shape, dtype=bool)
    src_h, src_w = src.shape
    dst_h, dst_w = shape
    x0, y0 = max(0, ox), max(0, oy)
    x1, y1 = min(dst_w, ox + src_w), min(dst_h, oy + src_h)
    if x0 >= x1 or y0 >= y1:
        return canvas
    canvas[y0:y1, x0:x1] = src[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
    return canvas


def _resize_bool(mask, size):
    image = Image.fromarray(mask.astype(np.uint8) * 255, "L")
    image = image.resize(size, Image.Resampling.BOX)
    return np.asarray(image) > 127


def register(generated, master, align):
    """Uniform-scale the generation so its silhouette matches the head lock."""
    gen = keyed(generated)
    gen_arr = np.asarray(gen)
    gen_fg = gen_arr[:, :, 3] > ALPHA_ON
    master_fg = np.asarray(master)[:, :, 3] > ALPHA_ON
    if gen.size == master.size and iou(gen_fg, master_fg) >= 0.90:
        score = iou(gen_fg & align, align) if align.any() else iou(gen_fg, master_fg)
        return gen, {"alignIou": round(score, 4), "scale": 1, "origin": [0, 0], "searched": False}
    gen_box, master_box = bbox_of(gen_fg), bbox_of(master_fg)
    if gen_box is None or master_box is None:
        raise ArtlockError("The generated image has no foreground.")
    gen_h = gen_box[3] - gen_box[1] + 1
    master_h = master_box[3] - master_box[1] + 1
    scale0 = master_h / gen_h
    ox0 = ((master_box[0] + master_box[2]) / 2) - ((gen_box[0] + gen_box[2]) / 2) * scale0
    oy0 = master_box[1] - gen_box[1] * scale0
    work_h = 360
    work_w = max(1, round(master.width * work_h / master.height))
    factor = work_h / master.height
    align_small = _resize_bool(align, (work_w, work_h)) if align.any() else None
    best = None
    scales = [scale0 * step for step in (0.94, 0.97, 1, 1.03, 1.06)]
    shifts = range(-30, 31, 3)

    def consider(scale, ox, oy, fine):
        nonlocal best
        resized_w = max(1, round(gen.width * scale * factor))
        resized_h = max(1, round(gen.height * scale * factor))
        small = _resize_bool(gen_fg, (resized_w, resized_h))
        pasted = _paste_bool(small, (work_h, work_w), round(ox * factor), round(oy * factor))
        score = iou(pasted & align_small, align_small) if align_small is not None else iou(
            pasted, _resize_bool(master_fg, (work_w, work_h)))
        if best is None or score > best[0]:
            best = (score, scale, ox, oy, fine)

    for scale in scales:
        for dx in shifts:
            for dy in shifts:
                consider(scale, ox0 + dx, oy0 + dy, False)
    _score, scale, ox, oy, _fine = best
    for scale_step in (0.99, 1, 1.01):
        for dx in range(-3, 4):
            for dy in range(-3, 4):
                consider(scale * scale_step, ox + dx, oy + dy, True)
    _score, scale, ox, oy, _fine = best
    resized = gen.resize((max(1, round(gen.width * scale)), max(1, round(gen.height * scale))),
                         Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", master.size, (0, 0, 0, 0))
    canvas.paste(resized, (round(ox), round(oy)), resized)
    aligned_fg = np.asarray(canvas)[:, :, 3] > ALPHA_ON
    score = iou(aligned_fg & align, align) if align.any() else iou(aligned_fg, master_fg)
    return canvas, {"alignIou": round(score, 4), "scale": round(scale, 4),
                    "origin": [round(ox), round(oy)], "searched": True}


def style_stats(rgba, mask):
    opaque = (rgba[:, :, 3] > ALPHA_ON) & mask
    if int(opaque.sum()) < STYLE_MIN_PIXELS:
        return None
    rgb = rgba[:, :, :3].astype(np.int16)
    right = opaque[:, 1:] & opaque[:, :-1]
    down = opaque[1:, :] & opaque[:-1, :]
    dx = np.abs(rgb[:, 1:] - rgb[:, :-1]).mean(axis=2)
    dy = np.abs(rgb[1:, :] - rgb[:-1, :]).mean(axis=2)
    samples = np.concatenate([dx[right], dy[down]])
    if samples.size == 0:
        return None
    return {"flatness": round(float((samples < 8).mean()), 4),
            "gradient": round(float(samples.mean()), 3)}


def dilate(mask, radius):
    if radius <= 0:
        return mask
    structure = np.ones((radius * 2 + 1, radius * 2 + 1), dtype=bool)
    return ndimage.binary_dilation(mask, structure=structure)


def erode(mask, radius):
    if radius <= 0:
        return mask
    structure = np.ones((radius * 2 + 1, radius * 2 + 1), dtype=bool)
    return ndimage.binary_erosion(mask, structure=structure)


def check_plate(master, candidate, edit, *, mode, extend, require_change, check_style=True):
    master_arr = np.asarray(master.convert("RGBA"))
    candidate_arr = np.asarray(candidate.convert("RGBA"))
    failures = []
    if candidate_arr.shape != master_arr.shape:
        return {"ok": False, "failures": ["The candidate canvas does not match the master."]}
    delta = np.abs(master_arr.astype(np.int16) - candidate_arr.astype(np.int16)).max(axis=2)
    alpha = master_arr[:, :, 3]
    lock = lock_mask(alpha, edit, mode)
    lock_count = int(lock.sum())
    changed = int(((delta > 12) & lock).sum())
    lock_changed = changed / lock_count if lock_count else 0.0
    if lock_changed > LOCK_CHANGED_MAX:
        failures.append(
            f"Locked pixels changed ({lock_changed:.3f}; limit {LOCK_CHANGED_MAX}). "
            "The face, hair, or another held region moved.")
    opaque = alpha > ALPHA_ON
    if mode == "add":
        base = edit & ~opaque
        wrote = base & (candidate_arr[:, :, 3] > ALPHA_ON) & (delta > 12)
        coverage = float(wrote.sum()) / float(edit.sum()) if edit.any() else 0.0
    else:
        base = edit & opaque
        wrote = base & (delta > 12)
        coverage = float(wrote.sum()) / float(base.sum()) if base.any() else 0.0
    if require_change and coverage < EDIT_COVERAGE_MIN:
        failures.append(
            f"The edit barely changed the region ({coverage:.3f}; need {EDIT_COVERAGE_MIN}). "
            "Regenerate with the change inside the region, or widen include/extend.")
    core = erode(base, 2) if mode == "replace" else np.zeros_like(edit)
    if int(core.sum()) >= 30:
        cleared = core & (candidate_arr[:, :, 3] <= ALPHA_ON)
        fraction = float(cleared.sum()) / float(core.sum())
        if fraction > CORE_CLEARED_MAX:
            failures.append(
                f"The edit erased the body under the region ({fraction:.3f}). "
                "Keep the garment covering the torso, or start from the fitting pose.")
    else:
        fraction = 0.0
    allowed = dilate(edit, int(extend))
    new_opaque = (candidate_arr[:, :, 3] > ALPHA_ON) & ~opaque
    stray = new_opaque & ~allowed
    stray_count = int(stray.sum())
    stray_fraction = stray_count / max(int(new_opaque.sum()), 1)
    if stray_count >= STRAY_MIN_PIXELS and stray_fraction > STRAY_FRACTION_MAX:
        failures.append(
            f"{stray_count} new pixels sit outside the edit band. "
            "Raise extend only if the garment is meant to be larger.")
    before = style_stats(master_arr, edit)
    after = style_stats(candidate_arr, edit if mode == "replace" else wrote)
    style = {"before": before, "after": after}
    if check_style and after:
        baseline = before["gradient"] if before else 0.0
        # A flat master region has almost no gradient, so a ratio is meaningless there.
        # Compare ratios on shaded cloth and reject speckle against a flat patch outright.
        if baseline < 1:
            if after["gradient"] > 12:
                failures.append(
                    "Shading in the edit is much harsher than the master "
                    f"(gradient {after['gradient']}). Keep the soft cel shading.")
        else:
            ratio = after["gradient"] / baseline
            style["gradientRatio"] = round(ratio, 3)
            low, high = GRADIENT_RATIO
            if ratio < low or ratio > high:
                failures.append(
                    f"Shading in the edit does not match the master (gradient ratio {ratio:.2f}). "
                    "Keep the soft cel shading.")
    return {
        "ok": not failures,
        "failures": failures,
        "lockChanged": round(lock_changed, 4),
        "editCoverage": round(coverage, 4),
        "coreCleared": round(fraction, 4),
        "strayPixels": stray_count,
        "style": style,
    }


def stamp(master, aligned, edit, *, mode, extend):
    master_arr = np.array(master.convert("RGBA"))
    aligned_arr = np.asarray(aligned.convert("RGBA"))
    opaque = master_arr[:, :, 3] > ALPHA_ON
    gen_on = aligned_arr[:, :, 3] > ALPHA_ON
    if mode == "add":
        write = edit & ~opaque & gen_on
    else:
        write = (edit & gen_on) | (dilate(edit, int(extend)) & ~opaque & gen_on)
    composite = master_arr.copy()
    composite[write] = aligned_arr[write]
    layer = np.zeros_like(master_arr)
    layer[write] = aligned_arr[write]
    return (Image.fromarray(composite, "RGBA"), Image.fromarray(layer, "RGBA"))


def place(master, generated, edit, *, mode, extend, require_change, check_style=True):
    _rgba, alpha = alpha_of(master)
    # Fit using every pixel the job is not allowed to change, so a new garment
    # cannot pull the head or the hands off the master.
    aligned, alignment = register(generated, master, lock_mask(alpha, edit, "replace"))
    composite, layer = stamp(master, aligned, edit, mode=mode, extend=extend)
    report = check_plate(master, composite, edit, mode=mode, extend=extend,
                         require_change=require_change, check_style=check_style)
    report["alignment"] = alignment
    if alignment["alignIou"] < ALIGN_IOU_MIN:
        report["ok"] = False
        report["failures"].insert(
            0, f"Registration missed the head (IoU {alignment['alignIou']}; need {ALIGN_IOU_MIN}). "
            "Regenerate the full figure in the reference pose and framing.")
    return composite, layer, report


def generation_prompt(meta, masks, job):
    width, height = meta["canvas"]
    eyes = meta["eyes"].get("measured") or meta["eyes"]["expected"]
    spacing = abs(eyes[1][0] - eyes[0][0])
    eye_y = round((eyes[0][1] + eyes[1][1]) / 2)
    colors = ", ".join(str(tuple(item["rgb"])) for item in meta.get("headColors", []))
    region = job.get("region")
    bounds = None
    if job["kind"] != "repair" and region in masks:
        bounds = bbox_of(masks[region])
    box = "the repair mask" if bounds is None else (
        f"x {bounds[0]}–{bounds[2]}, y {bounds[1]}–{bounds[3]}")
    held = "Keep the face, hair, ears, neck, hands, shoes, and tail."
    outline = "Keep the same face outline and the same eye spacing."
    kind_line = {
        "outfit": f"Replace the clothing inside {box}. {held}",
        "emotion": f"Change the expression inside {box}. {outline}",
        "accessory": f"Add the accessory inside {box}. Leave every existing pixel unchanged.",
        "repair": f"Repaint only {box}. Match the surrounding color and shading.",
    }[job["kind"]]
    if job.get("include"):
        kind_line += " Also edit " + ", ".join(job["include"]) + "."
    top, bottom = meta["bounds"][1], meta["bounds"][3]
    return (
        "Using the reference image, draw Aiko full-figure in the same front view "
        f"and the same framing. Canvas {width} by {height}. "
        f"The figure occupies y {top} to y {bottom}. "
        f"The eyes are {spacing} pixels apart at y {eye_y}. "
        f"{meta['lighting']} {meta['promptRules']} "
        f"Measured head colors RGB: {colors}. "
        f"{kind_line} Change requested: {job['brief'].strip()} "
        "Draw the unchanged parts as well, so the figure can be aligned. "
        "The checker keeps the reference outside the edit."
    )


def _write_report(path, report):
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")


def _master_from(meta):
    path = Path(meta["neutral"])
    if not path.is_file():
        raise ArtlockError(f"Neutral plate is missing: {path}")
    return ImageOps.exif_transpose(Image.open(path)).convert("RGBA")


def command_canon(args):
    meta = build_canon(args.neutral, args.out)
    print(f"Canon {meta['canvas'][0]}×{meta['canvas'][1]} neck y={meta['neckY']} → {args.out}")


def command_prompt(args):
    meta, masks = load_canon(args.canon)
    job = load_job(args.job)
    if job["kind"] != "repair":
        edit_mask(masks, job, tuple(meta["canvas"][::-1]))
    text = generation_prompt(meta, masks, job)
    if args.json:
        print(json.dumps({"reference": meta["neutral"], "aspect_ratio": "9:16", "prompt": text},
                         indent=2))
    else:
        print(f"reference: {meta['neutral']}")
        print("aspect_ratio: 9:16")
        print("prompt:")
        print(text)


def _resolve_mask(job_path, mask):
    path = Path(mask)
    if not path.is_file():
        path = Path(job_path).resolve().parent / mask
    if not path.is_file():
        raise ArtlockError(f"Repair mask not found: {mask}")
    return path


def _job_edit(args, masks, shape):
    job = load_job(args.job)
    if job["kind"] == "repair":
        job["mask"] = str(_resolve_mask(args.job, job["mask"]))
    edit = edit_mask(masks, job, shape)
    return job, edit


def command_place(args):
    meta, masks = load_canon(args.canon)
    master = _master_from(meta)
    job, edit = _job_edit(args, masks, np.asarray(master).shape[:2])
    with Image.open(args.generated) as generated:
        composite, layer, report = place(
            master, generated, edit, mode=job["mode"], extend=int(job["extend"]),
            require_change=bool(job["requireChange"]), check_style=bool(job["checkStyle"]))
    args.out.mkdir(parents=True, exist_ok=True)
    composite.save(args.out / "composite.png")
    layer.save(args.out / "layer.png")
    report["job"] = job.get("id", Path(args.job).stem)
    report["mode"] = job["mode"]
    report["region"] = job.get("region")
    _write_report(args.out / "report.json", report)
    print(json.dumps({"ok": report["ok"], "failures": report["failures"]}, indent=2))
    if not report["ok"]:
        return 1
    return 0


def command_check(args):
    meta, masks = load_canon(args.canon)
    master = _master_from(meta)
    job, edit = _job_edit(args, masks, np.asarray(master).shape[:2])
    with Image.open(args.candidate) as candidate:
        candidate = ImageOps.exif_transpose(candidate).convert("RGBA")
    report = check_plate(master, candidate, edit, mode=job["mode"], extend=int(job["extend"]),
                         require_change=bool(job["requireChange"]),
                         check_style=bool(job["checkStyle"]))
    if args.report:
        _write_report(args.report, report)
    print(json.dumps({"ok": report["ok"], "failures": report["failures"]}, indent=2))
    return 0 if report["ok"] else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    canon = commands.add_parser("canon", help="Measure the neutral plate and write region masks")
    canon.add_argument("--neutral", type=Path, required=True)
    canon.add_argument("--out", type=Path, required=True)
    canon.set_defaults(func=command_canon)
    prompt = commands.add_parser("prompt", help="Print the generation brief for a job")
    prompt.add_argument("--canon", type=Path, required=True)
    prompt.add_argument("--job", type=Path, required=True)
    prompt.add_argument("--json", action="store_true")
    prompt.set_defaults(func=command_prompt)
    for name, help_text in (("place", "Register a generated image onto the master"),
                            ("check", "Score a plate against the master")):
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument("--canon", type=Path, required=True)
        sub.add_argument("--job", type=Path, required=True)
        if name == "place":
            sub.add_argument("--generated", type=Path, required=True)
            sub.add_argument("--out", type=Path, required=True)
            sub.set_defaults(func=command_place)
        else:
            sub.add_argument("--candidate", type=Path, required=True)
            sub.add_argument("--report", type=Path)
            sub.set_defaults(func=command_check)
    args = parser.parse_args(argv)
    try:
        code = args.func(args)
    except ArtlockError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return code or 0


if __name__ == "__main__":
    sys.exit(main())
