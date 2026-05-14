from __future__ import annotations

from PIL import Image


def fit_display_size(grid_width: int, grid_height: int, max_side: int = 640, min_side: int = 260) -> tuple[int, int]:
    if grid_width <= 0 or grid_height <= 0:
        return max_side, max_side
    scale = min(max_side / grid_width, max_side / grid_height)
    display_w = int(round(grid_width * scale))
    display_h = int(round(grid_height * scale))
    if max(display_w, display_h) < min_side:
        upscale = min_side / max(display_w, display_h)
        display_w = int(round(display_w * upscale))
        display_h = int(round(display_h * upscale))
    return display_w, display_h


def default_background_transform() -> dict[str, float]:
    return {
        "scale": 1.0,
        "rotation": 0.0,
        "offset_col": 0.0,
        "offset_row": 0.0,
    }


def normalize_background_transform(transform: dict | None) -> dict[str, float]:
    normalized = default_background_transform()
    if transform:
        for key in normalized:
            if key in transform:
                normalized[key] = float(transform[key])
    return normalized


def prepare_background(
    image: Image.Image | None,
    width: int,
    height: int,
    opacity: float,
    transform: dict | None = None,
    grid_width: int | None = None,
    grid_height: int | None = None,
) -> Image.Image:
    canvas = Image.new("RGBA", (width, height), (250, 250, 250, 255))
    if image is None:
        return canvas

    transform = normalize_background_transform(transform)
    source = image.convert("RGBA")
    source_w, source_h = source.size
    if source_w <= 0 or source_h <= 0:
        return canvas

    fit_scale = min(width / source_w, height / source_h)
    final_scale = max(0.01, fit_scale * transform["scale"])
    resized_w = max(1, int(round(source_w * final_scale)))
    resized_h = max(1, int(round(source_h * final_scale)))
    transformed = source.resize((resized_w, resized_h), Image.Resampling.BILINEAR)
    if abs(transform["rotation"]) > 0.001:
        transformed = transformed.rotate(
            transform["rotation"],
            expand=True,
            resample=Image.Resampling.BICUBIC,
            fillcolor=(255, 255, 255, 0),
        )
    alpha = transformed.getchannel("A").point(lambda value: int(value * opacity))
    transformed.putalpha(alpha)

    col_scale = width / float(grid_width or width)
    row_scale = height / float(grid_height or height)
    offset_x = transform["offset_col"] * col_scale
    offset_y = transform["offset_row"] * row_scale
    paste_x = int(round((width - transformed.width) / 2.0 + offset_x))
    paste_y = int(round((height - transformed.height) / 2.0 + offset_y))
    canvas.paste(transformed, (paste_x, paste_y), transformed)
    return canvas
