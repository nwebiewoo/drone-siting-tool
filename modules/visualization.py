from __future__ import annotations

import io

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image, ImageDraw

from .annotation import ATTRIBUTE_LAYERS, BASE_CATEGORIES, BASE_CODE_TO_KEY, hex_to_rgb
from .grid import prepare_background


SCORE_LABELS = {
    "final": "总适宜性",
    "accessibility": "取餐便利性",
    "low_disturbance": "低扰民性",
    "physical_feasibility": "空间可实施性",
    "facility_integration": "协同整合性",
    "low_renovation_cost": "低改造成本",
}

ACADEMIC_SCORE_COLORS = ["#D73027", "#FC8D59", "#FEE08B", "#91CF60", "#1A9850"]
ACADEMIC_SCORE_CMAP = LinearSegmentedColormap.from_list("academic_score", ACADEMIC_SCORE_COLORS, N=256)


def configure_matplotlib_chinese_font() -> None:
    candidates = [
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/simsun.ttc",
    ]
    for path in candidates:
        try:
            font_manager.fontManager.addfont(path)
            prop = font_manager.FontProperties(fname=path)
            plt.rcParams["font.sans-serif"] = [prop.get_name()]
            plt.rcParams["axes.unicode_minus"] = False
            return
        except Exception:
            continue


def _resize_array_nearest(array: np.ndarray, width: int, height: int) -> np.ndarray:
    image = Image.fromarray(array)
    return np.asarray(image.resize((width, height), Image.Resampling.NEAREST))


def render_grid_background(
    base_layer: np.ndarray,
    attribute_layers: dict[str, np.ndarray],
    background_image: Image.Image | None,
    display_width: int,
    display_height: int,
    background_opacity: float,
    background_transform: dict | None = None,
    show_base: bool = True,
    shown_attributes: list[str] | None = None,
    show_grid: bool = True,
) -> Image.Image:
    image = prepare_background(
        background_image,
        display_width,
        display_height,
        background_opacity,
        transform=background_transform,
        grid_width=base_layer.shape[1],
        grid_height=base_layer.shape[0],
    )
    overlay = Image.new("RGBA", (display_width, display_height), (0, 0, 0, 0))

    if show_base:
        rgba = np.zeros((*base_layer.shape, 4), dtype=np.uint8)
        for key, meta in BASE_CATEGORIES.items():
            if key == "unknown":
                continue
            mask = base_layer == meta["code"]
            rgba[mask, :3] = hex_to_rgb(meta["color"])
            rgba[mask, 3] = 95
        base_img = Image.fromarray(rgba, "RGBA").resize((display_width, display_height), Image.Resampling.NEAREST)
        overlay.alpha_composite(base_img)

    for attr_key in shown_attributes or []:
        if attr_key not in ATTRIBUTE_LAYERS:
            continue
        mask = attribute_layers[attr_key]
        rgba = np.zeros((*mask.shape, 4), dtype=np.uint8)
        rgba[mask, :3] = hex_to_rgb(ATTRIBUTE_LAYERS[attr_key]["color"])
        rgba[mask, 3] = 150
        attr_img = Image.fromarray(rgba, "RGBA").resize((display_width, display_height), Image.Resampling.NEAREST)
        overlay.alpha_composite(attr_img)

    image.alpha_composite(overlay)
    if show_grid:
        draw_grid(image, base_layer.shape[1], base_layer.shape[0])
    return image


def score_heatmap_image(
    score: np.ndarray,
    display_width: int,
    display_height: int,
    opacity: float = 0.55,
    cmap_name: str = "RdYlGn",
) -> Image.Image:
    cmap = ACADEMIC_SCORE_CMAP if cmap_name == "academic" else plt.get_cmap(cmap_name)
    display_score = np.nan_to_num(score.astype(np.float32), nan=1.0, posinf=1.0, neginf=1.0)
    normalized = np.clip((display_score - 1.0) / 4.0, 0.0, 1.0)
    rgba_float = cmap(normalized)
    rgba = (rgba_float * 255).astype(np.uint8)
    rgba[..., 3] = int(np.clip(opacity, 0.0, 1.0) * 255)
    return Image.fromarray(rgba, "RGBA").resize((display_width, display_height), Image.Resampling.NEAREST)


def composite_score_heatmap(
    image: Image.Image,
    score: np.ndarray | None,
    opacity: float = 0.55,
    cmap_name: str = "RdYlGn",
) -> Image.Image:
    if score is None:
        return image
    result = image.convert("RGBA")
    overlay = score_heatmap_image(score, result.width, result.height, opacity, cmap_name)
    result.alpha_composite(overlay)
    return result


def draw_grid(image: Image.Image, grid_width: int, grid_height: int) -> None:
    draw = ImageDraw.Draw(image)
    width, height = image.size
    if grid_width <= 0 or grid_height <= 0:
        return
    step_x = width / grid_width
    step_y = height / grid_height
    if step_x < 5 or step_y < 5:
        coarse = max(1, int(round(20 / max(min(step_x, step_y), 0.1))))
    else:
        coarse = 1
    for col in range(0, grid_width + 1, coarse):
        x = int(round(col * step_x))
        draw.line([(x, 0), (x, height)], fill=(0, 0, 0, 50), width=1)
    for row in range(0, grid_height + 1, coarse):
        y = int(round(row * step_y))
        draw.line([(0, y), (width, y)], fill=(0, 0, 0, 50), width=1)


def heatmap_figure(score: np.ndarray, title: str):
    configure_matplotlib_chinese_font()
    fig, ax = plt.subplots(figsize=(7, 6), dpi=130)
    display_score = np.nan_to_num(score.astype(np.float32), nan=1.0, posinf=1.0, neginf=1.0)
    image = ax.imshow(display_score, cmap=ACADEMIC_SCORE_CMAP, vmin=1, vmax=5, interpolation="nearest")
    ax.set_title(title)
    ax.set_xlabel("列")
    ax.set_ylabel("行")
    fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    return fig


def heatmap_png_bytes(score: np.ndarray, title: str) -> bytes:
    fig = heatmap_figure(score, title)
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", bbox_inches="tight")
    plt.close(fig)
    return buffer.getvalue()


def score_grid_to_csv(score: np.ndarray) -> str:
    rows, cols = np.indices(score.shape)
    data = np.column_stack([rows.ravel(), cols.ravel(), score.ravel()])
    lines = ["行,列,分数"]
    for row, col, value in data:
        text = "" if np.isnan(value) else f"{value:.6f}"
        lines.append(f"{int(row)},{int(col)},{text}")
    return "\n".join(lines)
