---
name: prepare-persona-art
description: Generate or separate neutral character artwork into registered, transparent layers for Rig Studio. Use for an original persona, a costume, or a pose-matched replacement part.
---

# Prepare persona artwork

Find the studio root three directories above this skill. The image cutter, recipe example and folder conventions are described in [the studio guide](../../../README.md#cut-artwork). Use a new directory under the studio's ignored `private/` for personal references, drafts and comparison renders.

1. Identify the requested movement before generating art. For a small head tilt one head layer can suffice. A blink needs independent lids or eye artwork, an opening mouth needs an interior, and a waving arm needs shoulder, elbow and wrist overlap. Mark left and right from the character's perspective.
2. Establish one approved neutral master. For Aiko, that is the 1125×2048 front rest pose. [Generate persona art](../generate-persona-art/SKILL.md) measures the canvas, palette, eye landmarks, and lighting into `private/art-canon/` and keeps that master for later variants. Keep an unobstructed version of the face, torso, and limbs wherever clothing or hair can move.
3. Generate through that lock. `artlock.py prompt` writes the registered edit, including the pixel bounds. `artlock.py place` overlays the result on the master and rejects a plate that moves a held region. Cut only after the report says `ok`.
4. Use the master with a grayscale keep-mask or polygon for visible pieces. Supply a full-canvas repaired layer via `image` wherever motion reveals hidden pixels. Paint a continuous patch through the joint and rotate the neighboring limb to its intended extreme to measure whether the overlap covers it. Extracting a silhouette cannot reconstruct an occluded surface.
5. Put parent pivots before children in the cut recipe. Give left/right parts distinct IDs and list the compositing order from back to front. Save grayscale masks at master resolution. Zoom in on light and dark backgrounds to find matte fringes, transparent pinholes and a duplicated outline at joints.
6. Run the cutter into a fresh folder. Open that folder in the studio, select Rest pose and compare against the neutral master. Keep the recipe, repaired plates, masks and editable source together so another artist can reproduce the same offsets. Hand the resulting `rig.json` and PNGs to the rigging workflow.

For a new persona, use its own neutral design and choose its controls from its intended motions. The bundled Pip example works independently of the optional purchased reference.
