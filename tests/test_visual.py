"""Tests for visual regression module - pure image comparison."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from qml_spix.visual import compare_images, diff_image


@pytest.fixture
def img_dir(tmp_path):
    return tmp_path


def _create_solid_image(path: Path, color: tuple, size: tuple = (100, 100)):
    """Create a solid-color PNG image."""
    img = Image.new("RGB", size, color)
    img.save(str(path))
    return path


class TestCompareImages:
    """Pixel-based image comparison."""

    def test_identical_images_return_1(self, img_dir):
        a = _create_solid_image(img_dir / "a.png", (128, 0, 0))
        b = _create_solid_image(img_dir / "b.png", (128, 0, 0))
        score = compare_images(str(a), str(b))
        assert score == pytest.approx(1.0)

    def test_different_images_return_less_than_1(self, img_dir):
        a = _create_solid_image(img_dir / "a.png", (255, 0, 0))
        b = _create_solid_image(img_dir / "b.png", (0, 0, 255))
        score = compare_images(str(a), str(b))
        assert score < 1.0
        assert score > 0.0

    def test_black_vs_white(self, img_dir):
        a = _create_solid_image(img_dir / "a.png", (0, 0, 0))
        b = _create_solid_image(img_dir / "b.png", (255, 255, 255))
        score = compare_images(str(a), str(b))
        assert score == pytest.approx(0.0, abs=0.01)

    def test_partially_different(self, img_dir):
        """Half the image changed - score should be around 0.5-0.7."""
        img_a = Image.new("RGB", (100, 100), (0, 0, 0))
        img_b = Image.new("RGB", (100, 100), (0, 0, 0))
        # Paint top half white in b
        for y in range(50):
            for x in range(100):
                img_b.putpixel((x, y), (255, 255, 255))
        a_path = img_dir / "a.png"
        b_path = img_dir / "b.png"
        img_a.save(str(a_path))
        img_b.save(str(b_path))
        score = compare_images(str(a_path), str(b_path))
        assert 0.3 < score < 0.8


class TestDiffImage:
    """Diff image generation."""

    def test_diff_creates_file(self, img_dir):
        _create_solid_image(img_dir / "test.png", (0, 0, 0))
        _create_solid_image(img_dir / "test_current.png", (255, 0, 0))
        result = diff_image("test", baselines_dir=str(img_dir))
        assert result.exists()
        assert result.stat().st_size > 0

    def test_diff_highlights_changes(self, img_dir):
        _create_solid_image(img_dir / "test.png", (0, 0, 0))
        _create_solid_image(img_dir / "test_current.png", (255, 0, 0))
        result = diff_image("test", baselines_dir=str(img_dir))
        diff_img = Image.open(str(result))
        arr = np.asarray(diff_img)
        # Changed pixels should be red (255, 0, 0)
        assert arr[50, 50, 0] == 255  # Red channel
        assert arr[50, 50, 1] == 0    # Green channel
        assert arr[50, 50, 2] == 0    # Blue channel
