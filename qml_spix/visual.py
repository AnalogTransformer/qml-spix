"""Optional visual regression testing module.

Uses Pillow for pixel-based comparison (normalized mean squared error).
No scikit-image dependency - keeps the package lightweight.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from qml_spix.client import SpixClient

try:
    from PIL import Image
except ImportError:
    Image = None  # type: ignore[assignment, misc]

try:
    import numpy as np
except ImportError:
    np = None  # type: ignore[assignment]


def _require_visual_deps() -> None:
    missing = []
    if Image is None:
        missing.append("Pillow")
    if np is None:
        missing.append("numpy")
    if missing:
        raise ImportError(
            f"{', '.join(missing)} required for visual regression. "
            "Install with: pip install 'qml-spix[visual]'"
        )


def capture(
    client: SpixClient,
    path: str,
    name: str,
    baselines_dir: str = "baselines",
) -> Path:
    """Take a screenshot and save it as a baseline.

    Args:
        client: Connected SpixClient.
        path: QML item path (empty string for full window).
        name: Baseline name (used as filename stem).
        baselines_dir: Directory for baseline images.

    Returns:
        Path to the saved baseline image.
    """
    _require_visual_deps()
    base_dir = Path(baselines_dir)
    base_dir.mkdir(parents=True, exist_ok=True)
    out_path = base_dir / f"{name}.png"
    client.screenshot(path, str(out_path))
    return out_path


def compare(
    client: SpixClient,
    path: str,
    name: str,
    threshold: float = 0.95,
    baselines_dir: str = "baselines",
) -> float:
    """Compare current screenshot against baseline.

    Uses normalized mean squared error for pixel comparison.

    Args:
        client: Connected SpixClient.
        path: QML item path.
        name: Baseline name.
        threshold: Similarity threshold (0.0-1.0) - not enforced, just returned.
        baselines_dir: Directory containing baselines.

    Returns:
        Similarity score 0.0 (completely different) to 1.0 (identical).
    """
    _require_visual_deps()
    baseline_path = Path(baselines_dir) / f"{name}.png"
    if not baseline_path.exists():
        raise FileNotFoundError(f"Baseline not found: {baseline_path}")

    # Take current screenshot to temp location
    current_path = Path(baselines_dir) / f"{name}_current.png"
    client.screenshot(path, str(current_path))

    similarity = compare_images(str(baseline_path), str(current_path))

    # Clean up current screenshot
    current_path.unlink(missing_ok=True)

    return similarity


def compare_images(path_a: str, path_b: str) -> float:
    """Compare two image files and return similarity 0.0-1.0.

    Uses normalized MSE: 1.0 - (MSE / max_possible_MSE).
    """
    _require_visual_deps()
    img_a = Image.open(path_a).convert("RGB")
    img_b = Image.open(path_b).convert("RGB")

    if img_a.size != img_b.size:
        # Resize to match (use smaller)
        min_size = (min(img_a.width, img_b.width), min(img_a.height, img_b.height))
        img_a = img_a.resize(min_size)
        img_b = img_b.resize(min_size)

    arr_a = np.asarray(img_a, dtype=np.float64)
    arr_b = np.asarray(img_b, dtype=np.float64)

    mse = np.mean((arr_a - arr_b) ** 2)
    max_mse = 255.0 ** 2  # Maximum possible MSE for 8-bit images

    return float(1.0 - (mse / max_mse))


def update_baseline(
    name: str,
    baselines_dir: str = "baselines",
) -> Path:
    """Promote the current screenshot to baseline.

    Copies {name}_current.png over {name}.png.
    """
    base_dir = Path(baselines_dir)
    current = base_dir / f"{name}_current.png"
    baseline = base_dir / f"{name}.png"

    if not current.exists():
        raise FileNotFoundError(f"No current screenshot: {current}")

    shutil.copy2(str(current), str(baseline))
    current.unlink()
    return baseline


def diff_image(
    name: str,
    baselines_dir: str = "baselines",
) -> Path:
    """Generate a diff image highlighting changed pixels in red.

    Args:
        name: Baseline name.
        baselines_dir: Directory containing baselines.

    Returns:
        Path to the generated diff image.
    """
    _require_visual_deps()
    base_dir = Path(baselines_dir)
    baseline = base_dir / f"{name}.png"
    current = base_dir / f"{name}_current.png"
    diff_path = base_dir / f"{name}_diff.png"

    if not baseline.exists():
        raise FileNotFoundError(f"Baseline not found: {baseline}")
    if not current.exists():
        raise FileNotFoundError(f"Current screenshot not found: {current}")

    img_a = Image.open(str(baseline)).convert("RGB")
    img_b = Image.open(str(current)).convert("RGB")

    if img_a.size != img_b.size:
        min_size = (min(img_a.width, img_b.width), min(img_a.height, img_b.height))
        img_a = img_a.resize(min_size)
        img_b = img_b.resize(min_size)

    arr_a = np.asarray(img_a, dtype=np.float64)
    arr_b = np.asarray(img_b, dtype=np.float64)

    # Compute per-pixel difference magnitude
    diff = np.sqrt(np.sum((arr_a - arr_b) ** 2, axis=2))
    threshold = 10.0  # Pixel difference threshold

    # Create output: original with red overlay on changed pixels
    result = np.array(img_b)
    mask = diff > threshold
    result[mask] = [255, 0, 0]  # Red overlay

    diff_img = Image.fromarray(result)
    diff_img.save(str(diff_path))
    return diff_path
