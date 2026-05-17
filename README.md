# Drone Delivery Facility Siting Evaluation Tool

**中文说明见下方。**

A desktop application for grid-based siting evaluation of drone delivery receiving facilities in mature residential communities.

The application supports raster-based spatial annotation, parameterized suitability scoring, candidate-zone clustering, and map export. It is intended for early-stage planning analysis where fixed receiving facilities such as pickup cabinets, service nodes, or integrated delivery points need to be compared within a community-scale environment.

## Overview

- Import a reference base map and define a regular grid.
- Annotate mutually exclusive base space types and overlapping attribute layers.
- Edit with single-cell, brush, rectangle, polygon, rotated rectangle, and move-selection tools.
- Configure evaluation parameters and weighting scenarios.
- Calculate five suitability indicators and a weighted final score.
- Cluster high-scoring cells into candidate zones.
- Export base maps, attribute maps, heatmaps, candidate-zone maps, and summary charts.

## Suitability Indicators

- `Accessibility`
- `Low Disturbance`
- `Physical Feasibility`
- `Facility Integration`
- `Low Renovation Cost`

The final score is calculated as:

```text
Final Score =
w1 * Accessibility
+ w2 * Low Disturbance
+ w3 * Physical Feasibility
+ w4 * Facility Integration
+ w5 * Low Renovation Cost
```

## Key Spatial Layers

### Base Space Types

| Type | Role |
|---|---|
| Walkable area | Primary candidate surface |
| Building | Excluded by default |
| Permeable building | Participates in the walking network |
| Walkable vehicle road | Passable, but not a facility location |
| Non-walkable vehicle road | Excluded |
| Non-walkable green space | Convertible with renovation penalty |
| Not-recommended area | Low-priority candidate surface |

### Attribute Layers

| Attribute | Role |
|---|---|
| Residential entrance | Origin set for walking accessibility |
| Window / sensitive facade | Used for exclusion and disturbance scoring |
| Tree canopy | Adds renovation penalty |
| No-fly / high-risk area | Excluded |
| Integrable or redevelopable facility | Candidate-supporting and integration-supporting surface |

When a building cell is marked as an integrable or redevelopable facility, it is evaluated as a converted walkable/open surface. Window-sensitive cells and residential entrances inside that redevelopable building area are removed from disturbance and accessibility calculations.

## Installation

Python 3.10 or later is recommended.

```bash
pip install -r requirements_gui.txt
python app_gui.py
```

## Repository Structure

```text
app_gui.py                 Main desktop GUI application
modules/
  annotation.py            Layer definitions, color handling, serialization
  grid.py                  Grid and background image utilities
  parameters.py            Default parameters and weighting scenarios
  scoring.py               Suitability calculation engine
  visualization.py         Heatmap and export rendering
docs/
  METHODOLOGY.md           Methodology and scoring logic
requirements_gui.txt       Runtime dependencies
LICENSE                    MIT License
```

## Default Parameters

| Parameter | Default |
|---|---:|
| Ideal walking distance | 50 m |
| Maximum acceptable walking distance | 100 m |
| Entrance service radius | 200 m |
| Window exclusion distance | 5 m |
| Window penalty distance | 30 m |
| Facility integration distance | 60 m |
| Feasibility radius | 5 m |
| Candidate buffer radius | 3 m |
| Candidate-zone threshold | 4.4 |

## Documentation

- [Methodology](docs/METHODOLOGY.md)

## License

Released under the MIT License.

---

# 无人机配送设施选址评估工具

一个面向成熟居住社区无人机配送接收设施选址分析的桌面应用。

该应用支持基于规则栅格的空间标注、参数化适宜性评分、候选区聚类和图件导出，适用于社区尺度内固定接收设施的前期空间比较分析，例如取餐柜、服务节点或可整合的接收设施。

## 功能概览

- 导入底图并定义规则栅格。
- 标注互斥的基底空间类型和可叠加的属性图层。
- 支持单格、笔刷、矩形、多边形、旋转矩形和选区移动。
- 配置评价参数和权重情景。
- 计算五类适宜性指标及加权总分。
- 将高分栅格聚类为候选区。
- 导出基底图、属性图、热力图、候选区图和统计图。

## 适宜性指标

- `取餐便利性`
- `低扰民性`
- `空间可实施性`
- `协同整合性`
- `低改造成本`

总适宜性公式为：

```text
总适宜性 =
w1 * 取餐便利性
+ w2 * 低扰民性
+ w3 * 空间可实施性
+ w4 * 协同整合性
+ w5 * 低改造成本
```

## 主要空间图层

### 基底空间类型

| 类型 | 作用 |
|---|---|
| 可步行区域 | 主要候选面 |
| 建筑 | 默认排除 |
| 可穿行建筑 | 参与步行网络 |
| 可步行车行道路 | 可通行，但不作为设施点 |
| 不可步行车行道路 | 排除 |
| 不可步行绿地 | 可改造参与，但有改造惩罚 |
| 不建议使用区域 | 低优先级候选面 |

### 属性图层

| 属性 | 作用 |
|---|---|
| 住宅出入口 | 步行可达性起点 |
| 窗面/敏感区 | 用于排除与扰民性评分 |
| 树木/树冠 | 增加改造惩罚 |
| 禁飞/高风险区 | 排除 |
| 可整合改造的建筑或设施 | 支持进入候选并提高整合性 |

当建筑格被标注为“可整合改造的建筑或设施”时，它在评价中按改造后的可步行/开放空间处理。位于该范围内的窗面/敏感区和住宅出入口不会参与低扰民性和取餐便利性计算。

## 安装与运行

建议使用 Python 3.10 或更高版本。

```bash
pip install -r requirements_gui.txt
python app_gui.py
```

## 仓库结构

```text
app_gui.py                 桌面 GUI 主程序
modules/
  annotation.py            图层定义、颜色处理、项目序列化
  grid.py                  栅格和底图辅助函数
  parameters.py            默认参数和权重情景
  scoring.py               适宜性计算核心
  visualization.py         热力图和导出图渲染
docs/
  METHODOLOGY.md           方法与评分逻辑说明
requirements_gui.txt       运行依赖
LICENSE                    MIT 许可证
```

## 默认参数

| 参数 | 默认值 |
|---|---:|
| 理想步行距离 | 50 m |
| 最大可接受步行距离 | 100 m |
| 出入口参与计算半径 | 200 m |
| 窗面硬排除距离 | 5 m |
| 窗面惩罚距离 | 30 m |
| 设施整合距离 | 60 m |
| 可实施性半径 | 5 m |
| 候选缓冲半径 | 3 m |
| 候选区阈值 | 4.4 |

## 文档

- [方法说明](docs/METHODOLOGY.md)

## 许可证

本项目采用 MIT License。
