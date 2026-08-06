"""Object pictograms: keyword matching, painter registry, and rendering."""

import json
from pathlib import Path

import pytest

PIL = pytest.importorskip("PIL")

from PIL import Image, ImageDraw  # noqa: E402

from enigmic.icons import (  # noqa: E402
    ICON_PAINTERS,
    _KEYWORD_KINDS,
    draw_object_icon,
    icon_kind,
)

CASES_DIR = Path(__file__).resolve().parents[1] / "data" / "cases"


def bundled_objects():
    for path in sorted(CASES_DIR.glob("*.json")):
        data = json.loads(path.read_text())
        for obj in data.get("objects", []):
            yield path.name, obj["id"], obj["name"]


class TestIconKind:
    def test_every_bundled_object_has_an_icon(self):
        missing = [
            (case, obj_id)
            for case, obj_id, name in bundled_objects()
            if icon_kind(obj_id, name) is None
        ]
        assert not missing, f"objects still falling back to the chip: {missing}"

    def test_unknown_object_falls_back_to_none(self):
        assert icon_kind("mystery_gadget", "mystery gadget") is None

    def test_matching_is_case_insensitive(self):
        assert icon_kind("X", "Grand PIANO") == "piano"

    def test_specific_beats_generic(self):
        # "crated painting" contains both "crate" and "painting"; the painting
        # must win or the art gets boxed up.
        assert icon_kind("crated_painting", "crated painting") == "painting"

    def test_every_keyword_kind_has_a_painter(self):
        unpainted = {kind for _, kind in _KEYWORD_KINDS} - set(ICON_PAINTERS)
        assert not unpainted


class TestDrawObjectIcon:
    @pytest.mark.parametrize("kind", sorted(ICON_PAINTERS))
    @pytest.mark.parametrize("side", [64, 20])
    def test_painter_draws_and_leaves_a_mark(self, kind, side):
        image = Image.new("RGB", (side, side), (255, 255, 255))
        draw = ImageDraw.Draw(image)
        draw_object_icon(draw, (0, 0, side - 1, side - 1), kind, color=(0, 0, 0))
        # A painter that silently draws nothing would ship invisible objects.
        assert image.getcolors() is None or len(image.getcolors()) > 1

    def test_unknown_kind_raises(self):
        image = Image.new("RGB", (32, 32))
        draw = ImageDraw.Draw(image)
        with pytest.raises(KeyError):
            draw_object_icon(draw, (0, 0, 31, 31), "flux_capacitor", color=(0, 0, 0))
