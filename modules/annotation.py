from __future__ import annotations

import base64
import io
from typing import Any

import numpy as np
from PIL import Image, ImageDraw


BASE_CATEGORIES: dict[str, dict[str, Any]] = {
    "unknown": {
        "code": 0,
        "label": "未标注",
        "color": "#D9D9D9",
        "passable": False,
        "candidate": False,
    },
    "walkable_area": {
        "code": 1,
        "label": "可步行区域",
        "color": "#42B883",
        "passable": True,
        "candidate": True,
    },
    "building": {
        "code": 2,
        "label": "建筑",
        "color": "#424242",
        "passable": False,
        "candidate": False,
    },
    "permeable_building": {
        "code": 3,
        "label": "可穿行建筑",
        "color": "#9E9E9E",
        "passable": True,
        "candidate": False,
    },
    "vehicle_road_walkable": {
        "code": 4,
        "label": "可步行车行道路",
        "color": "#455A64",
        "passable": True,
        "candidate": False,
    },
    "vehicle_road_unwalkable": {
        "code": 5,
        "label": "不可步行车行道路",
        "color": "#212121",
        "passable": False,
        "candidate": False,
    },
    "green_area_unwalkable": {
        "code": 6,
        "label": "不可步行绿地",
        "color": "#8BC34A",
        "passable": False,
        "candidate": False,
    },
    "not_recommended": {
        "code": 7,
        "label": "不建议使用区域",
        "color": "#F4A261",
        "passable": True,
        "candidate": True,
    },
}

ATTRIBUTE_LAYERS: dict[str, dict[str, str]] = {
    "residential_entrance": {"label": "住宅出入口", "color": "#00BCD4"},
    "window_sensitive": {"label": "窗面/敏感区", "color": "#FF1744"},
    "tree_canopy": {"label": "树木/树冠", "color": "#1B5E20"},
    "no_fly_or_high_risk": {"label": "禁飞/高风险区", "color": "#000000"},
    "integration_redevelopment": {"label": "可整合改造的建筑或设施", "color": "#9C27B0"},
}

BASE_CODE_TO_KEY = {v["code"]: k for k, v in BASE_CATEGORIES.items()}
BASE_KEY_TO_CODE = {k: v["code"] for k, v in BASE_CATEGORIES.items()}
DEFAULT_BASE_COLORS = {key: meta["color"] for key, meta in BASE_CATEGORIES.items()}
DEFAULT_ATTRIBUTE_COLORS = {key: meta["color"] for key, meta in ATTRIBUTE_LAYERS.items()}

OLD_BASE_CODE_MAP = {
    0: BASE_KEY_TO_CODE["walkable_area"],
    1: BASE_KEY_TO_CODE["walkable_area"],
    2: BASE_KEY_TO_CODE["walkable_area"],
    3: BASE_KEY_TO_CODE["building"],
    4: BASE_KEY_TO_CODE["vehicle_road_walkable"],
    5: BASE_KEY_TO_CODE["green_area_unwalkable"],
    6: BASE_KEY_TO_CODE["not_recommended"],
    7: BASE_KEY_TO_CODE["not_recommended"],
}
OLD_ATTR_MAP = {
    "residential_entrance": "residential_entrance",
    "window_sensitive": "window_sensitive",
    "public_facility": "integration_redevelopment",
    "renovation_possible": "integration_redevelopment",
    "tree_canopy": "tree_canopy",
    "no_fly_or_high_risk": "no_fly_or_high_risk",
}


def create_empty_base(height: int, width: int) -> np.ndarray:
    return np.full((height, width), BASE_KEY_TO_CODE["walkable_area"], dtype=np.uint8)


def create_empty_attributes(height: int, width: int) -> dict[str, np.ndarray]:
    return {key: np.zeros((height, width), dtype=bool) for key in ATTRIBUTE_LAYERS}


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))


def base_label(code: int) -> str:
    key = BASE_CODE_TO_KEY.get(int(code), "walkable_area")
    return BASE_CATEGORIES[key]["label"]


def default_color_config() -> dict[str, dict[str, str]]:
    return {
        "base": dict(DEFAULT_BASE_COLORS),
        "attribute": dict(DEFAULT_ATTRIBUTE_COLORS),
    }


def normalize_color_config(config: dict[str, Any] | None) -> dict[str, dict[str, str]]:
    colors = default_color_config()
    if not config:
        return colors
    for group, allowed in [("base", BASE_CATEGORIES), ("attribute", ATTRIBUTE_LAYERS)]:
        source = config.get(group, {})
        if not isinstance(source, dict):
            continue
        for key, value in source.items():
            if key in allowed and isinstance(value, str) and value.startswith("#"):
                colors[group][key] = value
    return colors


def apply_color_config(config: dict[str, dict[str, str]]) -> None:
    colors = normalize_color_config(config)
    for key, color in colors["base"].items():
        BASE_CATEGORIES[key]["color"] = color
    for key, color in colors["attribute"].items():
        ATTRIBUTE_LAYERS[key]["color"] = color


def building_mask(base_layer: np.ndarray) -> np.ndarray:
    return (base_layer == BASE_KEY_TO_CODE["building"]) | (
        base_layer == BASE_KEY_TO_CODE["permeable_building"]
    )


def non_building_mask(base_layer: np.ndarray) -> np.ndarray:
    return ~building_mask(base_layer)


def constrained_attribute_mask(base_layer: np.ndarray, attr_key: str, mask: np.ndarray) -> np.ndarray:
    if attr_key in {"residential_entrance", "window_sensitive"}:
        return mask & building_mask(base_layer)
    if attr_key in {"tree_canopy", "no_fly_or_high_risk"}:
        return mask & non_building_mask(base_layer)
    return mask


def rle_encode(array: np.ndarray) -> dict[str, Any]:
    flat = array.ravel()
    if flat.size == 0:
        return {"shape": list(array.shape), "values": [], "lengths": []}
    changes = np.flatnonzero(flat[1:] != flat[:-1]) + 1
    starts = np.concatenate(([0], changes))
    ends = np.concatenate((changes, [flat.size]))
    values = flat[starts]
    if array.dtype == bool:
        values = values.astype(bool)
    return {
        "shape": list(array.shape),
        "values": values.tolist(),
        "lengths": (ends - starts).astype(int).tolist(),
    }


def rle_decode(payload: dict[str, Any], dtype: Any) -> np.ndarray:
    values = np.asarray(payload["values"], dtype=dtype)
    lengths = np.asarray(payload["lengths"], dtype=np.int64)
    shape = tuple(payload["shape"])
    if values.size == 0:
        return np.zeros(shape, dtype=dtype)
    return np.repeat(values, lengths).reshape(shape).astype(dtype, copy=False)


def image_to_base64_png(image: Image.Image | None) -> str | None:
    if image is None:
        return None
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def base64_png_to_image(value: str | None) -> Image.Image | None:
    if not value:
        return None
    return Image.open(io.BytesIO(base64.b64decode(value))).convert("RGBA")


def serialize_project(
    grid_width: int,
    grid_height: int,
    cell_size: float,
    base_layer: np.ndarray,
    attribute_layers: dict[str, np.ndarray],
    background_image: Image.Image | None = None,
    background_transform: dict[str, float] | None = None,
    include_background: bool = True,
    background_opacity: float = 0.70,
    color_config: dict[str, dict[str, str]] | None = None,
    parameters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "version": 2,
        "grid": {
            "width": int(grid_width),
            "height": int(grid_height),
            "cell_size": float(cell_size),
        },
        "base_layer": rle_encode(base_layer),
        "attribute_layers": {
            key: rle_encode(attribute_layers.get(key, np.zeros_like(base_layer, dtype=bool)))
            for key in ATTRIBUTE_LAYERS
        },
        "background_transform": background_transform
        or {"scale": 1.0, "rotation": 0.0, "offset_col": 0.0, "offset_row": 0.0},
        "background_opacity": float(background_opacity),
        "color_config": normalize_color_config(color_config),
        "parameters": parameters,
        "background_image_png_base64": image_to_base64_png(background_image) if include_background else None,
    }


def deserialize_project(payload: dict[str, Any]) -> dict[str, Any]:
    grid = payload["grid"]
    base_layer = rle_decode(payload["base_layer"], np.uint8)
    if payload.get("version", 1) < 2:
        migrated = np.full_like(base_layer, BASE_KEY_TO_CODE["walkable_area"])
        for old_code, new_code in OLD_BASE_CODE_MAP.items():
            migrated[base_layer == old_code] = new_code
        base_layer = migrated

    attribute_layers = {key: np.zeros_like(base_layer, dtype=bool) for key in ATTRIBUTE_LAYERS}
    for old_key, value in payload.get("attribute_layers", {}).items():
        new_key = OLD_ATTR_MAP.get(old_key, old_key)
        if new_key in ATTRIBUTE_LAYERS:
            attribute_layers[new_key] |= rle_decode(value, bool)

    return {
        "grid_width": int(grid["width"]),
        "grid_height": int(grid["height"]),
        "cell_size": float(grid["cell_size"]),
        "base_layer": base_layer,
        "attribute_layers": attribute_layers,
        "background_image": base64_png_to_image(payload.get("background_image_png_base64")),
        "background_transform": payload.get(
            "background_transform",
            {"scale": 1.0, "rotation": 0.0, "offset_col": 0.0, "offset_row": 0.0},
        ),
        "background_opacity": float(payload.get("background_opacity", 0.70)),
        "color_config": normalize_color_config(payload.get("color_config")),
        "parameters": payload.get("parameters"),
    }


def changed_cells_from_canvas(
    canvas_image_data: np.ndarray,
    background_image: Image.Image,
    grid_height: int,
    grid_width: int,
    threshold: int = 25,
) -> np.ndarray:
    canvas_rgb = np.asarray(canvas_image_data[..., :3], dtype=np.int16)
    background_rgb = np.asarray(background_image.convert("RGB"), dtype=np.int16)
    diff = np.abs(canvas_rgb - background_rgb).sum(axis=2)
    changed = diff > threshold
    if not changed.any():
        return np.zeros((grid_height, grid_width), dtype=bool)

    y_pixels, x_pixels = np.nonzero(changed)
    canvas_h, canvas_w = changed.shape
    rows = np.clip((y_pixels * grid_height // canvas_h), 0, grid_height - 1)
    cols = np.clip((x_pixels * grid_width // canvas_w), 0, grid_width - 1)
    cells = np.zeros((grid_height, grid_width), dtype=bool)
    cells[rows, cols] = True
    return cells


def apply_paint_to_layer(
    base_layer: np.ndarray,
    attribute_layers: dict[str, np.ndarray],
    changed_cells: np.ndarray,
    target_type: str,
    target_key: str,
    erase: bool,
) -> None:
    if target_type == "base":
        if erase:
            base_layer[changed_cells] = BASE_KEY_TO_CODE["walkable_area"]
        else:
            base_layer[changed_cells] = BASE_KEY_TO_CODE[target_key]
    else:
        constrained = constrained_attribute_mask(base_layer, target_key, changed_cells)
        attribute_layers[target_key][constrained] = not erase


def circle_cells(grid_height: int, grid_width: int, center_row: int, center_col: int, radius: float) -> np.ndarray:
    rows, cols = np.indices((grid_height, grid_width), dtype=np.float32)
    return (rows - float(center_row)) ** 2 + (cols - float(center_col)) ** 2 <= float(radius) ** 2


def rotated_rectangle_cells(
    grid_height: int,
    grid_width: int,
    center_row: float,
    center_col: float,
    rect_height: float,
    rect_width: float,
    angle_degrees: float,
) -> np.ndarray:
    rows, cols = np.indices((grid_height, grid_width), dtype=np.float32)
    y = rows + 0.5 - float(center_row)
    x = cols + 0.5 - float(center_col)
    angle = np.deg2rad(float(angle_degrees))
    cos_a = np.cos(angle)
    sin_a = np.sin(angle)
    local_x = x * cos_a + y * sin_a
    local_y = -x * sin_a + y * cos_a
    return (np.abs(local_x) <= float(rect_width) / 2.0) & (np.abs(local_y) <= float(rect_height) / 2.0)


def polygon_cells(
    grid_height: int,
    grid_width: int,
    vertices: list[tuple[float, float]],
) -> np.ndarray:
    if len(vertices) < 3:
        return np.zeros((grid_height, grid_width), dtype=bool)
    image = Image.new("L", (grid_width, grid_height), 0)
    points = [(float(col), float(row)) for row, col in vertices]
    ImageDraw.Draw(image).polygon(points, fill=1)
    return np.asarray(image, dtype=bool)


def parse_polygon_vertices(text: str) -> list[tuple[float, float]]:
    vertices: list[tuple[float, float]] = []
    normalized = text.replace("\n", ";").replace("；", ";")
    for item in normalized.split(";"):
        item = item.strip()
        if not item:
            continue
        parts = item.replace("，", ",").split(",")
        if len(parts) != 2:
            raise ValueError("每个顶点需要写成 行,列，例如 100,120")
        row = float(parts[0].strip())
        col = float(parts[1].strip())
        vertices.append((row, col))
    if len(vertices) < 3:
        raise ValueError("多边形至少需要 3 个顶点")
    return vertices


def clear_layer(
    base_layer: np.ndarray,
    attribute_layers: dict[str, np.ndarray],
    target_type: str,
    target_key: str,
) -> None:
    if target_type == "base":
        base_layer[base_layer == BASE_KEY_TO_CODE[target_key]] = BASE_KEY_TO_CODE["walkable_area"]
    else:
        attribute_layers[target_key][:] = False
