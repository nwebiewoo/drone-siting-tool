# Drone Delivery Facility Siting Evaluation Tool

**中文说明见下方。**

This repository contains a lightweight desktop prototype for evaluating potential locations of drone delivery receiving facilities in mature residential communities. It is designed for course-level research, early-stage spatial analysis, and methodological demonstration.

The tool uses a rule-based raster grid rather than a full GIS workflow. Users can import a base map, annotate spatial layers on a regular grid, adjust evaluation parameters, calculate suitability scores, and export heatmaps and candidate zones.

## Features

- Import a reference base map for manual annotation.
- Define grid size and cell resolution, such as 1 m/cell or 0.5 m/cell.
- Annotate mutually exclusive base space types.
- Annotate overlapping attribute layers.
- Edit with single-cell painting, circular brush, rectangle, polygon, rotated rectangle, and selection move tools.
- Pan and zoom the annotation canvas.
- Save and load project files.
- Calculate five suitability indicators:
  - Accessibility
  - Low disturbance
  - Physical feasibility
  - Facility integration
  - Low renovation cost
- Generate total suitability and single-indicator heatmaps.
- Cluster high-scoring cells into candidate zones.
- Export base maps, attribute maps, heatmaps, candidate-zone maps, and candidate-zone summary charts.

## Intended Use

The tool is intended for preliminary siting evaluation of:

- drone delivery pickup cabinets;
- fixed receiving points;
- community pickup locations;
- small receiving facilities integrated with gatehouses, parcel stations, or service rooms.

It is not intended for:

- regulatory airspace approval;
- engineering-level drone route simulation;
- precise acoustic simulation;
- legally binding facility placement decisions.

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

## Spatial Layers

### Base Space Types

Each grid cell can have only one base type.

| Type | Role in Evaluation |
|---|---|
| Walkable area | Main candidate surface |
| Building | Excluded by default |
| Permeable building | Can participate in the walking network |
| Walkable vehicle road | Can participate in walking network, not a facility location |
| Non-walkable vehicle road | Excluded |
| Non-walkable green space | Can be considered as convertible space with renovation cost |
| Not-recommended area | Low-priority candidate surface |

### Attribute Layers

Attribute layers can overlap.

| Attribute | Role in Evaluation |
|---|---|
| Residential entrance | Origins for walking accessibility calculation |
| Window / sensitive facade | Used for exclusion and disturbance scoring |
| Tree canopy | Adds renovation penalty |
| No-fly / high-risk area | Excluded |
| Integrable or redevelopable facility | Can become a candidate surface and improves integration |

When a building cell is marked as an integrable or redevelopable facility, it is treated as a converted walkable/open surface during evaluation. Window-sensitive cells and residential entrances located inside that redevelopable building area are ignored in the accessibility and disturbance calculations.

## Scoring Method

The evaluation has two steps.

1. **Hard constraints** remove clearly unsuitable cells, such as high-risk areas, vehicle-road carriageways, cells too close to sensitive windows, and cells without sufficient local buffer space.
2. **Soft scoring** assigns each remaining cell a score from 1 to 5 under five indicators.

The final score is calculated as:

```text
Final Score =
w1 * Accessibility
+ w2 * Low Disturbance
+ w3 * Physical Feasibility
+ w4 * Facility Integration
+ w5 * Low Renovation Cost
```

Default balanced weights:

| Indicator | Weight |
|---|---:|
| Accessibility | 0.25 |
| Low disturbance | 0.25 |
| Physical feasibility | 0.22 |
| Facility integration | 0.16 |
| Low renovation cost | 0.12 |

See [docs/METHODOLOGY.md](docs/METHODOLOGY.md) for more details.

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

## License

This project is released under the MIT License.

---

# 无人机配送设施选址评估工具

本仓库是一个面向成熟居住社区无人机配送接收设施选址评估的轻量级桌面原型工具。它适用于课程论文、早期空间分析和方法展示。

工具采用基于规则的栅格评价方法，而不是完整 GIS 流程。用户可以导入底图，在规则栅格上手动标注空间图层，调整评价参数，计算适宜性得分，并导出热力图和候选区。

## 主要功能

- 导入底图作为标注参考。
- 设置栅格规模和单元格分辨率，例如 1 米/格或 0.5 米/格。
- 标注互斥的基底空间类型。
- 标注可叠加的属性图层。
- 支持单格、圆形笔刷、矩形、多边形、旋转矩形和选区移动。
- 支持画布平移和缩放。
- 支持项目保存和读取。
- 计算五类适宜性指标：
  - 取餐便利性
  - 低扰民性
  - 空间可实施性
  - 协同整合性
  - 低改造成本
- 生成总适宜性热力图和单项适宜性热力图。
- 将高分栅格聚类为候选区。
- 导出基底图、属性图、热力图、候选区图和候选区分项统计图。

## 适用范围

本工具用于初步评价以下设施的潜在位置：

- 无人机配送柜；
- 固定接收点；
- 社区取餐点；
- 与门岗、快递驿站、社区服务空间整合的小型接收设施。

本工具不用于：

- 真实空域审批；
- 工程级无人机航线仿真；
- 精确噪声传播模拟；
- 具有法律效力的设施落位决策。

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

## 空间图层

### 基底空间类型

每个栅格只能属于一种基底空间类型。

| 类型 | 评价中的作用 |
|---|---|
| 可步行区域 | 主要候选面 |
| 建筑 | 默认排除 |
| 可穿行建筑 | 可参与步行网络 |
| 可步行车行道路 | 可参与步行网络，但不作为设施点 |
| 不可步行车行道路 | 排除 |
| 不可步行绿地 | 可作为可改造空间参与评价，但具有改造成本 |
| 不建议使用区域 | 低优先级候选面 |

### 属性图层

属性图层可以叠加。

| 属性 | 评价中的作用 |
|---|---|
| 住宅出入口 | 用于计算步行可达性 |
| 窗面/敏感区 | 用于硬约束排除和扰民性评分 |
| 树木/树冠 | 增加改造成本惩罚 |
| 禁飞/高风险区 | 排除 |
| 可整合改造的建筑或设施 | 可进入候选计算，并提高协同整合性 |

当建筑格被标注为“可整合改造的建筑或设施”时，它在评价中会按改造后的可步行/开放空间处理。位于这片可改造建筑范围内的窗面/敏感区和住宅出入口不会参与取餐便利性和低扰民性计算。

## 评分方法

评价过程分为两步。

1. **硬约束筛选**：排除明显不适宜的栅格，例如高风险区域、车行道路中部、距离敏感窗面过近的区域，以及缺乏局部缓冲空间的区域。
2. **软评分**：对剩余栅格在五个指标下分别给出 1-5 分。

最终得分计算公式为：

```text
总适宜性 =
w1 * 取餐便利性
+ w2 * 低扰民性
+ w3 * 空间可实施性
+ w4 * 协同整合性
+ w5 * 低改造成本
```

默认均衡权重：

| 指标 | 权重 |
|---|---:|
| 取餐便利性 | 0.25 |
| 低扰民性 | 0.25 |
| 空间可实施性 | 0.22 |
| 协同整合性 | 0.16 |
| 低改造成本 | 0.12 |

更多算法说明见 [docs/METHODOLOGY.md](docs/METHODOLOGY.md)。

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

## 许可证

本项目采用 MIT License。
