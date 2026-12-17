"""Preserve the illustrated casual outfit when packing the private motion study.

The seated garment provides a continuous deformation field across the hips.
Its topology and material differ from the original three illustrated panels.
Use the field only to compute bind-space corrections on those original panels.
"""

import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

PANELS = ("Joggers / seat", "Joggers / leg.L", "Joggers / leg.R")
TRIM = tuple(
    name + side
    for side in (".L", ".R")
    for name in ("Thigh / welt", "Thigh / zip ring", "Zip pull")
)


def smoothstep(t):
    x = np.clip(t, 0, 1)
    return x * x * (3 - 2 * x)


def fit_joggers(rest, lookup, frames, vertices, unbind, encode):
    """Write the two sparse corrections expected by the native and standalone viewers."""
    cage = rest[:, :3].astype(float)
    poses = [vertices(lookup["Joggers / seated", slot]) for slot in (1, 2)]
    if len(frames) != 2 or any(len(pose) != len(cage) for pose in poses):
        raise ValueError("Re-export the two seated poses and their matching rest cage")
    tree = cKDTree(cage)
    for name in PANELS + TRIM:
        mesh = lookup[name, 0]
        mesh.pop("standing", None)
        v = vertices(mesh)
        # Blend out above the thigh and before the waistband. This keeps
        # the authored knee, cuff folds and elastic attached to their bones.
        ids = np.flatnonzero((v[:, 2] > 0.77) & (v[:, 2] < 1.13))
        points = v[ids, :3].astype(float)
        z = points[:, 2]
        influence = smoothstep((z - 0.77) / 0.135) * smoothstep((1.13 - z) / 0.063)
        distances, indices = tree.query(points, 112)
        weights = np.exp(-3 * (distances / distances[:, -1:]) ** 2)
        weights /= weights.sum(axis=1, keepdims=True)
        neighborhood = cage[indices] - points[:, None, :]
        center = np.einsum("nk,nki->ni", weights, neighborhood)
        weighted = ((neighborhood - center[:, None, :]) * weights[:, :, None]).transpose(0, 2, 1)
        corrections = []
        for frame, pose in zip(frames, poses, strict=True):
            # Weighted Kabsch rotation per vertex. A free affine fit can stretch
            # the closed ends of the leg panels when the legs cross.
            target = pose[indices, :3]
            u, _, vh = np.linalg.svd(weighted @ target)
            u[:, :, -1] *= np.sign(np.linalg.det(u @ vh))[:, None]
            rotation = u @ vh
            position = np.einsum("nk,nki->ni", weights, target) - np.einsum(
                "ni,nij->nj", center, rotation
            )
            normal = np.einsum("ni,nij->nj", v[ids, 3:6], rotation)
            delta = unbind(v[ids], np.column_stack((position, normal)), frame) - v[ids, :6]
            delta *= influence[:, None]
            if not np.isfinite(delta).all():
                raise ValueError(f"Invalid correction for {name}")
            corrections.append(encode(delta))
        mesh["fit"] = [ids.tolist(), *corrections]

    # The drawcord is anchored to the hips. Lift its loose ends over the
    # seated lap and keep both metal tips on the same curve as the cord.
    for (name, slot), mesh in lookup.items():
        if slot or not name.startswith("Drawcord /"):
            continue
        v = vertices(mesh)
        depth = smoothstep((1.118 - v[:, 2]) / 0.05)
        ids = np.flatnonzero(depth > 0)
        corrections = []
        for lift in (0.026, 0.008):
            delta = np.zeros((len(ids), 6))
            delta[:, 1] = -lift * depth[ids]
            delta[:, 2] = 0.006 * depth[ids]
            corrections.append(encode(delta))
        mesh["fit"] = [ids.tolist(), *corrections]


def verify_assets(source, packed):
    """Compare every original bind mesh and its rendering inputs before publishing."""
    if source["bones"] != packed["bones"] or source["keys"] != packed["keys"]:
        raise ValueError("The study uses a different skeleton or expression order")
    originals = [m for m in source["meshes"] if not m.get("only")]
    by_name = {}
    for mesh in packed["meshes"]:
        if mesh.get("seatedBrief") or mesh.get("bare") is True:
            continue
        name = mesh["name"]
        if name == "Joggers / seated" or name in by_name:
            raise ValueError(f"Unexpected replacement or duplicate {name}")
        by_name[name] = mesh
    for original in originals:
        name = original["name"]
        mesh = by_name.get(name)
        if mesh is None:
            raise ValueError(f"Lost original mesh {name}")
        for key in original.keys() - {"sitting", "standing"}:
            if original[key] != mesh.get(key):
                raise ValueError(f"Unexpected change in {name} field {key}")
    for name in PANELS + TRIM:
        mesh = by_name[name]
        if mesh.get("garment") != 1 or mesh.get("standing") or len(mesh.get("fit", ())) != 3:
            raise ValueError(f"Missing live casual binding for {name}")
    illustrated = [m for m in originals if m.get("art")]
    print(f"Verified {len(originals)} original meshes and {len(illustrated)} illustrated panels")


if __name__ == "__main__":
    private = Path(__file__).resolve().parents[1] / "private"
    verify_assets(
        *(
            json.loads((private / study / "preview.json").read_bytes())
            for study in ("aiko-trim", "aiko-flow")
        )
    )
