---
name: generate-persona-art
description: Generate registered Aiko outfit, accessory, emotion, and repair artwork that keeps her proportions and the neutral plate's cel style. Use when creating or changing persona art, costumes, expressions, accessories, or when checking a generated plate against the master in Rig Studio.
---

# Generate persona art

Find Rig Studio three directories above this skill. Measurement and acceptance live in `artlock.py`, described in [the studio guide](../../../README.md#generate-registered-art). Drafts stay in the ignored `private/` directory. Cutting and wardrobe fitting stay in [Prepare persona art](../prepare-persona-art/SKILL.md) and [Wardrobe authoring](../../../wardrobe.md).

Pose an existing control before painting. Grin, blush, tears, star eyes, spiral eyes, the angry shadow, the question mark, the sweat drop, the lollipop, eyeglasses, head sunglasses, pajamas, and crossed arms are already parameters. A wave, nod, bow, or foot tap is a clip. Generate art only for a new garment, a new overlay, or pixels a pose reveals.

## Build the lock

From the repository root, if `tools/rig-studio/private/art-canon/canon.json` is missing or the neutral plate changed:

```powershell
.venv\Scripts\python.exe tools/rig-studio/artlock.py canon --neutral tools/rig-studio/private/alexia-neutral.png --out tools/rig-studio/private/art-canon
```

Open `regions.png`. Cyan is the locked head, red is the expression box, blue is clothing, green is the hands, yellow is the shoes, orange is the tail. The neutral plate is the 1125×2048 front rest pose. Rebuild after a fresh export of that pose.

## Write a job

Save the job beside the attempt, under `private/art-jobs/<id>/job.json`.

| kind | Default region | What may change |
| --- | --- | --- |
| `outfit` | `clothes` | Garment pixels. Hands, shoes, head, and tail stay. `"include": ["hands"]` or `"shoes"` opts in. `"extend"` is how far a new hem may grow, in pixels (default 48). |
| `emotion` | `face` | Expression inside the face box. Eye spacing and the outline outside the box stay. |
| `accessory` | set `region` | `accessory.head`, `accessory.face`, `accessory.mouth`, `accessory.hand.left`, `accessory.hand.right`. Default mode `add` keeps every existing pixel. Use `"mode": "replace"` when the object has to cover skin, as glasses do. |
| `repair` | a mask file | `"mask"` is a full-canvas white-keeps image next to the job. Use this for pixels a bend uncovers. |

```json
{
  "id": "teal-dress",
  "kind": "outfit",
  "brief": "Replace the black streetwear with a teal knee-length dress and short sleeves. Keep the fingerless gloves, white shoes, face, hair, ears, and tail.",
  "extend": 48
}
```

An outfit that shows skin the clothed plate does not contain has to start from a wardrobe fitting-pose export. Point the canon at that export for that attempt, then return the canon to the clothed neutral afterward.

## Generate, then accept

Run `artlock.py prompt --canon <canon> --job <job>`. Give the image generator that prompt, the neutral plate as the reference image, and aspect ratio `9:16`. Draw the whole figure. The tool throws away everything outside the region, and it can align the figure only when the head and the held parts are still in the frame.

```powershell
.venv\Scripts\python.exe tools/rig-studio/artlock.py place --canon tools/rig-studio/private/art-canon --job tools/rig-studio/private/art-jobs/teal-dress/job.json --generated tools/rig-studio/private/art-jobs/teal-dress/generated.png --out tools/rig-studio/private/art-jobs/teal-dress
```

Read `report.json`. `ok` has to be true before cutting or authoring a costume. `alignment.alignIou` below 0.80 means the pose or the framing drifted; regenerate. Locked-pixel failures mean the face or another held part moved. Stray pixels mean the new silhouette is larger than `extend`. A shading failure means the render left the soft cel look. `composite.png` is the registered plate. `layer.png` is the transparent delta on the master canvas.

To calibrate the generator, place a copy of the reference with `"requireChange": false`. The head pixel values and the eye spacing in the report's source canon should hold.

## Hand off

- Outfit: treat the passing composite as the design reference. Author the garment in its own costume file, in the fitting body's UV layout. `layer.png` is a canvas-space delta, so it is the wrong file to drop in as a UV texture.
- Emotion or accessory: cut `layer.png` as a full-canvas piece parented to the head or the hand. The pivot is the joint already measured for that part.
- Repair: pass `layer.png` to the cutter as the part's `image`, with the mask that limited the job.

Then follow the artwork skill for the cut and the rigging skill for the control. Record the job, the canon neck Y, and the report next to the attempt.
