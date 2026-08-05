"""Smoke tests for the Pillow board renderer."""

import pytest

PIL = pytest.importorskip("PIL")

from enigmic import renderer  # noqa: E402
from enigmic.constraints import CaseGeometry  # noqa: E402
from enigmic.renderer import clear_background_cache, render_board_png  # noqa: E402

from .helpers import DEFAULT_SOLUTION, make_test_case, unique_clues  # noqa: E402

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


@pytest.fixture()
def case():
    return make_test_case(clues=unique_clues(), walls=[((1, 1), (1, 2))])


@pytest.fixture()
def geo(case):
    return CaseGeometry.from_case(case)


class TestRenderBoard:
    def test_empty_board_renders_png(self, case, geo):
        data = render_board_png(case, geo)
        assert data.startswith(PNG_MAGIC)
        assert len(data) > 1000

    def test_full_board_renders_png(self, case, geo):
        data = render_board_png(
            case,
            geo,
            placements=DEFAULT_SOLUTION,
            global_exclusions={(1, 1)},
            character_exclusions={(2, 2)},
            selected_symbol="A",
        )
        assert data.startswith(PNG_MAGIC)

    def test_dynamic_layer_changes_output(self, case, geo):
        empty = render_board_png(case, geo)
        placed = render_board_png(case, geo, placements=DEFAULT_SOLUTION)
        assert empty != placed

    def test_background_cache_reused(self, case, geo):
        clear_background_cache()
        render_board_png(case, geo)
        assert len(renderer._background_cache) == 1
        render_board_png(case, geo, placements=DEFAULT_SOLUTION)
        assert len(renderer._background_cache) == 1
        clear_background_cache(case.id)
        assert len(renderer._background_cache) == 0

    def test_dimensions_reasonable(self, case, geo):
        import io

        from PIL import Image

        data = render_board_png(case, geo)
        image = Image.open(io.BytesIO(data))
        assert 300 <= image.width <= 1500
        assert image.height >= image.width * 0.5


class TestHostileCaseData:
    def test_degenerate_feature_names_do_not_crash(self, case, geo):
        from dataclasses import replace

        # Empty underscore-separated parts previously raised IndexError while
        # building the legend initials, killing every board render.
        hostile = replace(
            case, cell_features={(2, 2): ("salt__stain", "stain_", "_x")}
        )
        data = render_board_png(hostile, CaseGeometry.from_case(hostile))
        assert data.startswith(PNG_MAGIC)

    def test_many_features_do_not_explode_the_image(self, case, geo):
        import io
        from dataclasses import replace

        from PIL import Image

        # The legend grew one line per distinct feature with no cap, so a
        # case could balloon the rendered image to hundreds of megabytes.
        hostile = replace(
            case,
            cell_features={(2, 2): tuple(f"feature_{i}" for i in range(2000))},
        )
        data = render_board_png(hostile, CaseGeometry.from_case(hostile))
        image = Image.open(io.BytesIO(data))
        assert image.height < 2000, f"legend grew the board to {image.height}px"


class TestFontFallback:
    def test_render_without_system_fonts(self, case, geo, monkeypatch):
        # Force every truetype lookup to fail so the default font path runs.
        monkeypatch.setattr(renderer, "_FONT_CANDIDATES", ("/nonexistent/font.ttf",))
        renderer._font_cache.clear()
        clear_background_cache()
        try:
            data = render_board_png(case, geo)
            assert data.startswith(PNG_MAGIC)
        finally:
            renderer._font_cache.clear()
            clear_background_cache()
