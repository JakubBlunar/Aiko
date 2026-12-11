"""Registration and acceptance checks for generated persona artwork."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

STUDIO = Path(__file__).resolve().parents[1]


def load_artlock():
    spec = importlib.util.spec_from_file_location("artlock", STUDIO / "artlock.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


artlock = load_artlock()


def figure(size=(40, 80), color=(20, 20, 20, 255), shirt=(30, 30, 160, 255)):
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rectangle((12, 4, 28, 22), fill=color)
    draw.rectangle((16, 22, 24, 28), fill=color)
    draw.rectangle((10, 28, 30, 70), fill=shirt)
    draw.rectangle((14, 70, 26, 76), fill=color)
    return image


def shirt_mask(shape=(80, 40)):
    edit = np.zeros(shape, dtype=bool)
    edit[28:70, 10:30] = True
    return edit


def test_face_box_contains_the_measured_eyes():
    left, top, right, bottom = artlock.face_box(1125, 2048)
    for x, y in artlock.EYES:
        assert left <= x <= right
        assert top <= y <= bottom
    assert top > 180
    assert bottom < artlock.COLLAR_Y


def test_a_merged_tail_stops_at_the_separate_fluff():
    runs = [[(10, 40), (100, 140)], [(8, 130)]]
    tail = artlock.tail_mask_from_runs(runs, 2, 160, 0, 100, 150)
    assert tail[1, 8:41].all()
    assert not tail[1, 100:131].any()


def test_a_separate_tail_run_is_held_and_the_leg_is_not():
    runs = [[], [], [], [(12, 40), (90, 130)]]
    tail = artlock.tail_mask_from_runs(runs, 4, 160, 2, 88, 140)
    assert tail[3, 12:41].all()
    assert not tail[3, 90:131].any()


def test_a_gap_between_the_legs_stays_inside_the_body_span():
    runs = [[], [(10, 20), (40, 50)]]
    assert artlock.span_across_center(runs, 1, 30) == (10, 50)


def test_neck_is_the_narrow_row():
    image = Image.new("RGBA", (40, 80), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rectangle((8, 2, 32, 16), fill=(255, 255, 255, 255))
    draw.rectangle((16, 16, 24, 22), fill=(255, 255, 255, 255))
    draw.rectangle((6, 22, 34, 78), fill=(255, 255, 255, 255))
    assert 16 <= artlock.measure_neck(image) <= 22


def test_replace_keeps_pixels_outside_the_edit():
    master = figure()
    generated = figure(shirt=(20, 180, 140, 255))
    composite, layer, report = artlock.place(
        master, generated, shirt_mask(), mode="replace", extend=2,
        require_change=True, check_style=False)
    assert report["ok"], report["failures"]
    out = np.asarray(composite)
    assert out[10, 20, :3].tolist() == [20, 20, 20]
    assert out[40, 20, 1] > 100
    layer_arr = np.asarray(layer)
    assert layer_arr[10, 20, 3] == 0
    assert layer_arr[40, 20, 3] == 255


def test_check_flags_a_moved_lock_pixel():
    master = figure()
    candidate = master.copy()
    ImageDraw.Draw(candidate).rectangle((16, 6, 24, 14), fill=(255, 0, 0, 255))
    report = artlock.check_plate(
        master, candidate, shirt_mask(), mode="replace", extend=2,
        require_change=False, check_style=False)
    assert not report["ok"]
    assert any("Locked" in item for item in report["failures"])


def test_add_keeps_the_body_and_accepts_a_mark_on_empty_canvas():
    master = figure()
    generated = figure()
    draw = ImageDraw.Draw(generated)
    draw.rectangle((0, 0, 6, 6), fill=(200, 40, 40, 255))
    draw.rectangle((12, 4, 28, 22), fill=(0, 255, 0, 255))
    edit = np.zeros((80, 40), dtype=bool)
    edit[0:8, 0:8] = True
    composite, layer, report = artlock.place(
        master, generated, edit, mode="add", extend=0, require_change=True, check_style=False)
    assert report["ok"], report["failures"]
    out = np.asarray(composite)
    assert out[10, 20, :3].tolist() == [20, 20, 20]
    assert out[2, 2, 0] > 150
    assert np.asarray(layer)[10, 20, 3] == 0


def test_pixels_outside_the_extend_band_fail():
    master = figure()
    candidate = master.copy()
    draw = ImageDraw.Draw(candidate)
    draw.rectangle((10, 28, 29, 69), fill=(10, 140, 140, 255))
    draw.rectangle((0, 40, 4, 52), fill=(255, 0, 0, 255))
    report = artlock.check_plate(
        master, candidate, shirt_mask(), mode="replace", extend=1,
        require_change=True, check_style=False)
    assert not report["ok"]
    assert any("outside" in item for item in report["failures"])


def test_clearing_the_torso_fails():
    master = figure()
    candidate = master.copy()
    ImageDraw.Draw(candidate).rectangle((12, 32, 28, 64), fill=(0, 0, 0, 0))
    report = artlock.check_plate(
        master, candidate, shirt_mask(), mode="replace", extend=2,
        require_change=True, check_style=False)
    assert not report["ok"]
    assert any("erased" in item for item in report["failures"])


def test_noise_fails_the_style_gate():
    master = Image.new("RGBA", (60, 60), (0, 0, 0, 0))
    ImageDraw.Draw(master).rectangle((5, 5, 54, 54), fill=(40, 50, 180, 255))
    rng = np.random.default_rng(0)
    noisy = np.array(master)
    edit = np.zeros((60, 60), dtype=bool)
    edit[8:52, 8:52] = True
    noisy[edit, :3] = rng.integers(0, 255, size=(*edit[edit].shape, 3), dtype=np.uint8)
    noisy[edit, 3] = 255
    report = artlock.check_plate(
        master, Image.fromarray(noisy, "RGBA"), edit, mode="replace", extend=0,
        require_change=True, check_style=True)
    assert not report["ok"]
    assert any("Shading" in item for item in report["failures"])


def test_register_recovers_a_scaled_copy_on_a_flat_background():
    master = figure()
    scaled = master.resize((80, 160), Image.Resampling.NEAREST)
    canvas = Image.new("RGB", (100, 180), (255, 255, 255))
    canvas.paste(scaled, (10, 8), scaled)
    _composite, _layer, report = artlock.place(
        master, canvas, shirt_mask(), mode="replace", extend=2,
        require_change=False, check_style=False)
    assert report["alignment"]["alignIou"] > 0.9, report["alignment"]
    assert report["ok"], report["failures"]
    assert np.asarray(_composite)[10, 20, :3].tolist() == [20, 20, 20]


def _fixture(tmp_path):
    master = figure()
    master_path = tmp_path / "master.png"
    master.save(master_path)
    canon = tmp_path / "canon"
    (canon / "masks").mkdir(parents=True)
    artlock._save_mask(canon / "masks" / "clothes.png", shirt_mask())
    meta = {
        "canvas": [40, 80],
        "bounds": [10, 4, 30, 76],
        "neutral": str(master_path),
        "neckY": 24,
        "eyes": {"expected": [[16, 12], [24, 12]]},
        "lighting": "Soft light falls evenly from the front.",
        "headColors": [{"rgb": [20, 20, 20], "share": 1}],
        "promptRules": artlock.prompt_rules(),
        "masks": ["clothes"],
    }
    (canon / "canon.json").write_text(json.dumps(meta), encoding="utf-8", newline="\n")
    job = {"id": "teal", "kind": "outfit", "region": "clothes", "brief": "teal shirt",
           "requireChange": True, "checkStyle": False, "extend": 2}
    job_path = tmp_path / "job.json"
    job_path.write_text(json.dumps(job), encoding="utf-8", newline="\n")
    return canon, job_path


def test_cli_places_a_recolor_and_rejects_a_moved_face(tmp_path):
    canon, job = _fixture(tmp_path)
    generated = tmp_path / "generated.png"
    figure(shirt=(20, 180, 140, 255)).save(generated)
    out = tmp_path / "out"
    tool = str(STUDIO / "artlock.py")
    placed = subprocess.run(
        [sys.executable, tool, "place", "--canon", str(canon), "--job", str(job),
         "--generated", str(generated), "--out", str(out)],
        capture_output=True, text=True)
    assert placed.returncode == 0, placed.stderr + placed.stdout
    prompt = subprocess.run(
        [sys.executable, tool, "prompt", "--canon", str(canon), "--job", str(job)],
        capture_output=True, text=True)
    assert prompt.returncode == 0, prompt.stderr
    assert "teal shirt" in prompt.stdout
    assert "9:16" in prompt.stdout
    with Image.open(out / "composite.png") as plate:
        bad = plate.copy()
    ImageDraw.Draw(bad).rectangle((16, 6, 24, 14), fill=(255, 0, 0, 255))
    bad_path = tmp_path / "bad.png"
    bad.save(bad_path)
    checked = subprocess.run(
        [sys.executable, tool, "check", "--canon", str(canon), "--job", str(job),
         "--candidate", str(bad_path)],
        capture_output=True, text=True)
    assert checked.returncode == 1
    assert "Locked" in checked.stdout
