from __future__ import annotations

from copy import deepcopy


DEFAULT_PARAMS: dict[str, float | bool | str] = {
    "ideal_walking_distance": 50.0,
    "max_walking_distance": 100.0,
    "entrance_service_radius": 200.0,
    "window_exclusion_distance": 5.0,
    "window_penalty_distance": 30.0,
    "facility_integration_distance": 60.0,
    "feasibility_radius": 5.0,
    "candidate_buffer_radius": 3.0,
    "minimum_buffer_ratio": 0.25,
    "greenery_penalty": 0.5,
    "parking_penalty": 1.0,
    "tree_penalty": 0.5,
    "allow_vehicle_road_for_walking": True,
    "accessibility_aggregation": "nearest",
    "accessibility_weight": 0.25,
    "low_disturbance_weight": 0.25,
    "physical_feasibility_weight": 0.22,
    "facility_integration_weight": 0.16,
    "low_renovation_cost_weight": 0.12,
}


SCENARIOS: dict[str, dict[str, float]] = {
    "均衡情景": {
        "accessibility_weight": 0.25,
        "low_disturbance_weight": 0.25,
        "physical_feasibility_weight": 0.22,
        "facility_integration_weight": 0.16,
        "low_renovation_cost_weight": 0.12,
    },
    "便利优先情景": {
        "accessibility_weight": 0.35,
        "low_disturbance_weight": 0.20,
        "physical_feasibility_weight": 0.20,
        "facility_integration_weight": 0.15,
        "low_renovation_cost_weight": 0.10,
    },
    "安静优先情景": {
        "accessibility_weight": 0.18,
        "low_disturbance_weight": 0.35,
        "physical_feasibility_weight": 0.22,
        "facility_integration_weight": 0.15,
        "low_renovation_cost_weight": 0.10,
    },
}


PARAM_LABELS: dict[str, str] = {
    "ideal_walking_distance": "理想步行距离（米）",
    "max_walking_distance": "最大可接受步行距离（米）",
    "entrance_service_radius": "出入口参与计算半径（米）",
    "window_exclusion_distance": "窗面硬排除距离（米）",
    "window_penalty_distance": "窗面扰民惩罚距离（米）",
    "facility_integration_distance": "公共设施整合距离（米）",
    "feasibility_radius": "空间可实施性评估半径（米）",
    "candidate_buffer_radius": "候选点开敞缓冲半径（米）",
    "minimum_buffer_ratio": "最低开敞缓冲比例",
    "greenery_penalty": "绿化相关惩罚",
    "parking_penalty": "停车空间改造惩罚",
    "tree_penalty": "树冠惩罚",
    "allow_vehicle_road_for_walking": "步行网络允许借用车行道",
    "accessibility_aggregation": "出入口距离聚合方式",
    "accessibility_weight": "取餐便利性权重",
    "low_disturbance_weight": "低扰民性权重",
    "physical_feasibility_weight": "空间可实施性权重",
    "facility_integration_weight": "协同整合性权重",
    "low_renovation_cost_weight": "低改造成本权重",
}


def default_parameters() -> dict[str, float | bool | str]:
    return deepcopy(DEFAULT_PARAMS)


def apply_scenario(params: dict[str, float | bool | str], scenario_name: str) -> dict[str, float | bool | str]:
    updated = deepcopy(params)
    updated.update(SCENARIOS[scenario_name])
    return updated


def normalized_weights(params: dict[str, float | bool | str]) -> dict[str, float]:
    keys = [
        "accessibility_weight",
        "low_disturbance_weight",
        "physical_feasibility_weight",
        "facility_integration_weight",
        "low_renovation_cost_weight",
    ]
    values = {key: float(params[key]) for key in keys}
    total = sum(values.values())
    if total <= 0:
        return {key: 1.0 / len(keys) for key in keys}
    return {key: value / total for key, value in values.items()}
