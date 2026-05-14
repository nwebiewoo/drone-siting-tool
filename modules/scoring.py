from __future__ import annotations

import heapq
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import ndimage

from .annotation import ATTRIBUTE_LAYERS, BASE_KEY_TO_CODE, base_label, building_mask
from .parameters import normalized_weights


@dataclass
class SuitabilityResult:
    hard_constraint_mask: np.ndarray
    final_score: np.ndarray
    score_maps: dict[str, np.ndarray]
    distance_maps: dict[str, np.ndarray]
    candidate_table: pd.DataFrame


def _distance_to(mask: np.ndarray, cell_size: float) -> np.ndarray:
    if not mask.any():
        return np.full(mask.shape, np.inf, dtype=np.float32)
    return ndimage.distance_transform_edt(~mask).astype(np.float32) * float(cell_size)


def _circular_kernel(radius_cells: int) -> np.ndarray:
    radius_cells = max(1, int(radius_cells))
    y, x = np.ogrid[-radius_cells : radius_cells + 1, -radius_cells : radius_cells + 1]
    kernel = (x * x + y * y) <= radius_cells * radius_cells
    return kernel.astype(np.float32)


def _local_ratio(mask: np.ndarray, radius_m: float, cell_size: float) -> np.ndarray:
    radius_cells = max(1, int(round(radius_m / cell_size)))
    kernel = _circular_kernel(radius_cells)
    total = kernel.sum()
    return ndimage.convolve(mask.astype(np.float32), kernel, mode="constant", cval=0.0) / total


def _score_from_distance(distance: np.ndarray, bounds: list[float]) -> np.ndarray:
    score = np.ones(distance.shape, dtype=np.float32)
    score[distance <= bounds[3]] = 2
    score[distance <= bounds[2]] = 3
    score[distance <= bounds[1]] = 4
    score[distance <= bounds[0]] = 5
    return score


def _multi_source_dijkstra(
    base_layer: np.ndarray,
    sources: np.ndarray,
    cell_size: float,
    allow_vehicle_road: bool,
) -> np.ndarray:
    h, w = base_layer.shape
    passable, cost = _passable_and_cost(base_layer, allow_vehicle_road)

    source_mask = sources & passable
    if not source_mask.any() and sources.any():
        source_mask = ndimage.binary_dilation(sources, iterations=2) & passable
    dist = np.full((h, w), np.inf, dtype=np.float64)
    if not source_mask.any():
        return dist

    return _dijkstra_from_sources(passable, cost, source_mask, cell_size)


def _passable_and_cost(base_layer: np.ndarray, allow_vehicle_road: bool) -> tuple[np.ndarray, np.ndarray]:
    h, w = base_layer.shape
    walkable_code = BASE_KEY_TO_CODE["walkable_area"]
    permeable_building_code = BASE_KEY_TO_CODE["permeable_building"]
    road_walkable_code = BASE_KEY_TO_CODE["vehicle_road_walkable"]
    discouraged_code = BASE_KEY_TO_CODE["not_recommended"]
    green_code = BASE_KEY_TO_CODE["green_area_unwalkable"]

    passable = (
        (base_layer == walkable_code)
        | (base_layer == permeable_building_code)
        | (base_layer == discouraged_code)
        | (base_layer == green_code)
    )
    if allow_vehicle_road:
        passable |= base_layer == road_walkable_code

    cost = np.full((h, w), np.inf, dtype=np.float32)
    cost[base_layer == walkable_code] = 1.0
    cost[base_layer == permeable_building_code] = 1.2
    cost[base_layer == discouraged_code] = 1.4
    cost[base_layer == green_code] = 3.0
    if allow_vehicle_road:
        cost[base_layer == road_walkable_code] = 2.5
    return passable, cost


def _dijkstra_from_sources(
    passable: np.ndarray,
    cost: np.ndarray,
    source_mask: np.ndarray,
    cell_size: float,
) -> np.ndarray:
    h, w = passable.shape
    dist = np.full((h, w), np.inf, dtype=np.float64)
    heap: list[tuple[float, int, int]] = []
    for row, col in zip(*np.nonzero(source_mask)):
        dist[row, col] = 0.0
        heapq.heappush(heap, (0.0, int(row), int(col)))

    neighbors = [(-1, 0), (1, 0), (0, -1), (0, 1)]
    while heap:
        current_dist, row, col = heapq.heappop(heap)
        if current_dist > float(dist[row, col]) + 1e-6:
            continue
        for dr, dc in neighbors:
            nr, nc = row + dr, col + dc
            if nr < 0 or nr >= h or nc < 0 or nc >= w or not passable[nr, nc]:
                continue
            step = float(cell_size) * (float(cost[row, col]) + float(cost[nr, nc])) / 2.0
            next_dist = current_dist + step
            if next_dist + 1e-6 < float(dist[nr, nc]):
                dist[nr, nc] = next_dist
                heapq.heappush(heap, (next_dist, nr, nc))
    return dist


def _entrance_points(entrance_mask: np.ndarray, passable: np.ndarray) -> list[tuple[int, int]]:
    labeled, count = ndimage.label(entrance_mask)
    points: list[tuple[int, int]] = []
    for label in range(1, count + 1):
        rows, cols = np.nonzero(labeled == label)
        if rows.size == 0:
            continue
        row = int(round(float(rows.mean())))
        col = int(round(float(cols.mean())))
        if 0 <= row < passable.shape[0] and 0 <= col < passable.shape[1] and passable[row, col]:
            points.append((row, col))
            continue
        best = None
        best_dist = 10**9
        r0 = max(0, row - 5)
        r1 = min(passable.shape[0] - 1, row + 5)
        c0 = max(0, col - 5)
        c1 = min(passable.shape[1] - 1, col + 5)
        rr, cc = np.nonzero(passable[r0 : r1 + 1, c0 : c1 + 1])
        for local_r, local_c in zip(rr, cc):
            pr = int(local_r + r0)
            pc = int(local_c + c0)
            dist = abs(pr - row) + abs(pc - col)
            if dist < best_dist:
                best_dist = dist
                best = (pr, pc)
        if best is not None:
            points.append(best)
    return points


def _aggregate_entrance_distance(
    base_layer: np.ndarray,
    entrances: np.ndarray,
    cell_size: float,
    allow_vehicle_road: bool,
    service_radius: float,
) -> tuple[np.ndarray, np.ndarray]:
    nearest = _multi_source_dijkstra(base_layer, entrances, cell_size, allow_vehicle_road)
    passable, cost = _passable_and_cost(base_layer, allow_vehicle_road)
    points = _entrance_points(entrances, passable)
    if not points:
        return nearest, np.zeros(base_layer.shape, dtype=np.float32)

    # Keep the full all-entrance calculation bounded for very dense hand-marked entrance layers.
    if len(points) > 80:
        points = points[:80]

    total = np.zeros(base_layer.shape, dtype=np.float64)
    covered = np.zeros(base_layer.shape, dtype=np.float32)
    for row, col in points:
        source = np.zeros(base_layer.shape, dtype=bool)
        source[row, col] = True
        dist = _dijkstra_from_sources(passable, cost, source, cell_size)
        within = dist <= service_radius
        total[within] += dist[within]
        covered[within] += 1.0

    aggregate = np.full(base_layer.shape, np.inf, dtype=np.float32)
    has_local_entrance = covered > 0
    aggregate[has_local_entrance] = (total[has_local_entrance] / covered[has_local_entrance]).astype(np.float32)
    aggregate[~has_local_entrance] = nearest[~has_local_entrance]
    return aggregate, has_local_entrance.astype(np.float32)


def _accessibility_score(
    distance: np.ndarray,
    params: dict[str, Any],
    coverage_ratio: np.ndarray | None = None,
) -> np.ndarray:
    ideal = float(params["ideal_walking_distance"])
    max_distance = float(params["max_walking_distance"])
    span = max(max_distance - ideal, 1.0)
    bounds = [ideal, ideal + span / 3.0, ideal + 2.0 * span / 3.0, max_distance]
    score = _score_from_distance(distance, bounds)
    if coverage_ratio is not None:
        score -= (1.0 - np.clip(coverage_ratio, 0, 1)) * 1.5
    return np.clip(score, 1, 5).astype(np.float32)


def _disturbance_score(window_distance: np.ndarray, building_ratio: np.ndarray, params: dict[str, Any]) -> np.ndarray:
    exclusion = float(params["window_exclusion_distance"])
    penalty = float(params["window_penalty_distance"])
    span = max(penalty - exclusion, 1.0)
    score = 1.0 + 4.0 * np.clip((window_distance - exclusion) / span, 0.0, 1.0)
    score[window_distance >= penalty] = 5
    score -= np.clip(building_ratio * 1.2, 0, 1.2)
    return np.clip(score, 1, 5).astype(np.float32)


def _ratio_score(ratio: np.ndarray) -> np.ndarray:
    score = np.ones(ratio.shape, dtype=np.float32)
    score[ratio >= 0.25] = 2
    score[ratio >= 0.40] = 3
    score[ratio >= 0.60] = 4
    score[ratio >= 0.75] = 5
    return score


def _facility_score(distance: np.ndarray, params: dict[str, Any]) -> np.ndarray:
    max_distance = max(float(params["facility_integration_distance"]), 1.0)
    score = 1.0 + 4.0 * np.clip((max_distance - distance) / max_distance, 0.0, 1.0)
    score[~np.isfinite(distance)] = 1
    return np.clip(score, 1, 5).astype(np.float32)


def _renovation_score(
    base_layer: np.ndarray,
    attrs: dict[str, np.ndarray],
    params: dict[str, Any],
) -> np.ndarray:
    score = np.ones(base_layer.shape, dtype=np.float32)
    score[base_layer == BASE_KEY_TO_CODE["walkable_area"]] = 5
    score[base_layer == BASE_KEY_TO_CODE["not_recommended"]] = 4 - float(params["parking_penalty"])
    score[base_layer == BASE_KEY_TO_CODE["green_area_unwalkable"]] = 3 - float(params["greenery_penalty"])
    score[base_layer == BASE_KEY_TO_CODE["vehicle_road_walkable"]] = 2
    score[base_layer == BASE_KEY_TO_CODE["vehicle_road_unwalkable"]] = 1
    score[base_layer == BASE_KEY_TO_CODE["building"]] = 1
    score[base_layer == BASE_KEY_TO_CODE["permeable_building"]] = 1
    reusable_building = attrs["integration_redevelopment"] & (
        (base_layer == BASE_KEY_TO_CODE["building"])
        | (base_layer == BASE_KEY_TO_CODE["permeable_building"])
    )
    score[reusable_building] = 4.2
    score[attrs["integration_redevelopment"]] += 0.4
    score[attrs["tree_canopy"]] -= float(params["tree_penalty"])
    score[attrs["no_fly_or_high_risk"]] = 1
    return np.clip(score, 1, 5).astype(np.float32)


def _build_candidate_table(
    final_score: np.ndarray,
    score_maps: dict[str, np.ndarray],
    base_layer: np.ndarray,
    attrs: dict[str, np.ndarray],
    cell_size: float,
    top_n: int,
) -> pd.DataFrame:
    valid = np.isfinite(final_score)
    rows, cols = np.nonzero(valid)
    if rows.size == 0:
        return pd.DataFrame()

    scores = final_score[rows, cols]
    order = np.argsort(scores)[::-1][:top_n]
    records = []
    for rank, idx in enumerate(order, start=1):
        row = int(rows[idx])
        col = int(cols[idx])
        base_code = int(base_layer[row, col])
        needs_renovation = bool(
            base_code in {BASE_KEY_TO_CODE["not_recommended"], BASE_KEY_TO_CODE["green_area_unwalkable"]}
            or attrs["integration_redevelopment"][row, col]
            or attrs["tree_canopy"][row, col]
        )
        accessibility = float(score_maps["accessibility"][row, col])
        disturbance = float(score_maps["low_disturbance"][row, col])
        integration = float(score_maps["facility_integration"][row, col])
        final = float(final_score[row, col])
        if final >= 4.5 and disturbance >= 4 and accessibility >= 4:
            remark = "最优候选"
        elif disturbance <= 3:
            remark = "较靠近窗面，需复核"
        elif needs_renovation:
            remark = "表现较好但需要整合改造"
        elif integration >= 4:
            remark = "便于整合现有设施"
        elif disturbance >= 4 and accessibility <= 3:
            remark = "低扰民但取用距离较远"
        else:
            remark = "较优候选"
        records.append(
            {
                "排序": rank,
                "行": row,
                "列": col,
                "X坐标_米": round((col + 0.5) * cell_size, 2),
                "Y坐标_米": round((row + 0.5) * cell_size, 2),
                "总分": round(final, 3),
                "取餐便利性": round(accessibility, 2),
                "低扰民性": round(disturbance, 2),
                "空间可实施性": round(float(score_maps["physical_feasibility"][row, col]), 2),
                "协同整合性": round(integration, 2),
                "低改造成本": round(float(score_maps["low_renovation_cost"][row, col]), 2),
                "基底类型": base_label(base_code),
                "是否需要改造": "是" if needs_renovation else "否",
                "备注标签": remark,
            }
        )
    return pd.DataFrame(records)


def calculate_suitability(
    base_layer: np.ndarray,
    attribute_layers: dict[str, np.ndarray],
    params: dict[str, Any],
    cell_size: float,
    top_n: int = 10,
) -> SuitabilityResult:
    attrs = {key: attribute_layers.get(key, np.zeros_like(base_layer, dtype=bool)) for key in ATTRIBUTE_LAYERS}
    walkable_code = BASE_KEY_TO_CODE["walkable_area"]
    discouraged_code = BASE_KEY_TO_CODE["not_recommended"]
    building_code = BASE_KEY_TO_CODE["building"]
    permeable_building_code = BASE_KEY_TO_CODE["permeable_building"]
    green_code = BASE_KEY_TO_CODE["green_area_unwalkable"]
    road_walkable_code = BASE_KEY_TO_CODE["vehicle_road_walkable"]
    road_unwalkable_code = BASE_KEY_TO_CODE["vehicle_road_unwalkable"]

    candidate_base = (
        (base_layer == walkable_code)
        | (base_layer == discouraged_code)
        | (base_layer == green_code)
    )
    reusable_building = attrs["integration_redevelopment"] & (
        (base_layer == building_code) | (base_layer == permeable_building_code)
    )
    effective_window_sensitive = attrs["window_sensitive"] & ~reusable_building
    effective_entrances = attrs["residential_entrance"] & ~reusable_building
    effective_buildings = building_mask(base_layer) & ~reusable_building
    candidate_base |= reusable_building
    excluded_base = (
        ((base_layer == building_code) & ~reusable_building)
        | ((base_layer == permeable_building_code) & ~reusable_building)
        | (base_layer == road_walkable_code)
        | (base_layer == road_unwalkable_code)
    )
    window_distance = _distance_to(effective_window_sensitive, cell_size)
    facility_distance = _distance_to(attrs["integration_redevelopment"], cell_size)
    network_base = base_layer.copy()
    network_base[reusable_building] = walkable_code
    accessibility_distance, entrance_coverage_ratio = _aggregate_entrance_distance(
        network_base,
        effective_entrances,
        cell_size,
        bool(params.get("allow_vehicle_road_for_walking", True)),
        float(params.get("entrance_service_radius", 200.0)),
    )

    buffer_available = candidate_base
    buffer_ratio = _local_ratio(buffer_available, float(params["candidate_buffer_radius"]), cell_size)
    building_ratio = _local_ratio(effective_buildings, float(params["window_penalty_distance"]), cell_size)
    feasibility_ratio = _local_ratio(buffer_available, float(params["feasibility_radius"]), cell_size)

    hard = (
        candidate_base
        & ~excluded_base
        & ~attrs["no_fly_or_high_risk"]
        & (window_distance >= float(params["window_exclusion_distance"]))
        & (buffer_ratio >= float(params["minimum_buffer_ratio"]))
    )

    score_maps = {
        "accessibility": _accessibility_score(accessibility_distance, params, entrance_coverage_ratio),
        "low_disturbance": _disturbance_score(window_distance, building_ratio, params),
        "physical_feasibility": _ratio_score(feasibility_ratio),
        "facility_integration": _facility_score(facility_distance, params),
        "low_renovation_cost": _renovation_score(base_layer, attrs, params),
    }
    weights = normalized_weights(params)
    final = (
        weights["accessibility_weight"] * score_maps["accessibility"]
        + weights["low_disturbance_weight"] * score_maps["low_disturbance"]
        + weights["physical_feasibility_weight"] * score_maps["physical_feasibility"]
        + weights["facility_integration_weight"] * score_maps["facility_integration"]
        + weights["low_renovation_cost_weight"] * score_maps["low_renovation_cost"]
    ).astype(np.float32)
    final[~hard] = np.nan
    for value in score_maps.values():
        value[~hard] = np.nan

    candidate_table = _build_candidate_table(final, score_maps, base_layer, attrs, cell_size, top_n)
    return SuitabilityResult(
        hard_constraint_mask=hard,
        final_score=final,
        score_maps=score_maps,
        distance_maps={
            "window_distance": window_distance,
            "facility_distance": facility_distance,
            "accessibility_distance": accessibility_distance,
            "entrance_coverage_ratio": entrance_coverage_ratio,
            "buffer_ratio": buffer_ratio,
            "feasibility_ratio": feasibility_ratio,
        },
        candidate_table=candidate_table,
    )
