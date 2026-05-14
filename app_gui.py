from __future__ import annotations

import json
import heapq
import sys
import threading
from pathlib import Path
from tkinter import BOTH, END, HORIZONTAL, LEFT, RIGHT, VERTICAL, BooleanVar, DoubleVar, IntVar, StringVar, Tk, filedialog, messagebox
from tkinter import colorchooser, ttk
import tkinter as tk

import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageTk
from scipy import ndimage
from scipy.spatial import cKDTree

from modules.annotation import (
    ATTRIBUTE_LAYERS,
    BASE_CATEGORIES,
    BASE_KEY_TO_CODE,
    DEFAULT_ATTRIBUTE_COLORS,
    DEFAULT_BASE_COLORS,
    apply_color_config,
    apply_paint_to_layer,
    circle_cells,
    clear_layer,
    create_empty_attributes,
    create_empty_base,
    default_color_config,
    deserialize_project,
    hex_to_rgb,
    normalize_color_config,
    polygon_cells,
    rotated_rectangle_cells,
    serialize_project,
)
from modules.grid import default_background_transform, normalize_background_transform
from modules.parameters import PARAM_LABELS, SCENARIOS, apply_scenario, default_parameters
from modules.scoring import calculate_suitability
from modules.visualization import (
    ACADEMIC_SCORE_COLORS,
    SCORE_LABELS,
    composite_score_heatmap,
    configure_matplotlib_chinese_font,
    draw_grid,
    render_grid_background,
)


ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
EXPORT_DIR = ROOT / "exports"
DATA_DIR.mkdir(exist_ok=True)
EXPORT_DIR.mkdir(exist_ok=True)


class DroneSiteGui:
    def __init__(self, root: Tk) -> None:
        self.root = root
        self.root.title("成熟居住社区无人机配送设施选址评估工具")
        self.root.geometry("1280x820")

        self.grid_width = IntVar(value=120)
        self.grid_height = IntVar(value=120)
        self.cell_size = DoubleVar(value=1.0)
        self.zoom = DoubleVar(value=4.0)
        self.background_opacity = DoubleVar(value=0.70)
        self.background_image: Image.Image | None = None
        self.background_transform = default_background_transform()
        self.base_layer: np.ndarray | None = None
        self.attribute_layers: dict[str, np.ndarray] | None = None
        self.params = default_parameters()
        self.color_config = default_color_config()
        self.result = None
        self.score_key = StringVar(value="final")
        self.score_label = StringVar(value=SCORE_LABELS["final"])
        self.show_heatmap = BooleanVar(value=False)
        self.heatmap_opacity = DoubleVar(value=0.55)
        self.show_candidates = BooleanVar(value=False)
        self.show_candidate_zones = BooleanVar(value=True)
        self.candidate_zone_threshold = DoubleVar(value=4.4)
        self.show_selected_analysis = BooleanVar(value=False)
        self.selected_candidate = StringVar(value="")
        self.crop_exports = BooleanVar(value=True)
        self.scale_text = StringVar(value="")
        self.background_adjust_mode = BooleanVar(value=False)

        self.target_type = StringVar(value="base")
        self.base_category = StringVar(value="walkable_area")
        self.attr_category = StringVar(value="residential_entrance")
        self.paint_mode = StringVar(value="paint")
        self.tool = StringVar(value="cell")
        self.brush_radius = DoubleVar(value=3.0)
        self.show_base = BooleanVar(value=True)
        self.show_grid = BooleanVar(value=True)
        self.attr_visibility = {key: BooleanVar(value=True) for key in ATTRIBUTE_LAYERS}
        self.undo_stack: list[tuple[np.ndarray, dict[str, np.ndarray]]] = []
        self.redo_stack: list[tuple[np.ndarray, dict[str, np.ndarray]]] = []

        self._image_ref: ImageTk.PhotoImage | None = None
        self._start_cell: tuple[int, int] | None = None
        self._preview_id: int | None = None
        self._middle_dragging = False
        self._bg_drag_mode: str | None = None
        self._bg_drag_start: tuple[float, float] | None = None
        self._bg_transform_start: dict[str, float] | None = None
        self._bg_bbox_start: tuple[float, float, float, float] | None = None
        self._polygon_points: list[tuple[int, int]] = []
        self._polygon_items: list[int] = []
        self._result_rows: list[dict] = []
        self._circle_drag_active = False
        self._candidate_options: dict[str, int] = {}
        self.candidate_zones: list[dict] = []
        self._move_selection: tuple[int, int, int, int] | None = None
        self._move_mode: str | None = None
        self._move_start_cell: tuple[int, int] | None = None
        self._move_delta: tuple[int, int] = (0, 0)

        self._build_ui()
        self.new_project()

    @property
    def active_key(self) -> str:
        return self.base_category.get() if self.target_type.get() == "base" else self.attr_category.get()

    @property
    def erase(self) -> bool:
        return self.paint_mode.get() == "erase"

    def _build_ui(self) -> None:
        main = ttk.PanedWindow(self.root, orient=HORIZONTAL)
        main.pack(fill=BOTH, expand=True)

        left = ttk.Frame(main, width=360)
        right = ttk.Frame(main)
        main.add(left, weight=0)
        main.add(right, weight=1)

        quick = ttk.LabelFrame(left, text="常用操作")
        quick.pack(fill="x", padx=8, pady=(8, 0))
        ttk.Button(quick, text="保存项目", command=self.save_project).pack(side=LEFT, expand=True, fill="x", padx=4, pady=6)
        ttk.Button(quick, text="读取项目", command=self.load_project).pack(side=LEFT, expand=True, fill="x", padx=4, pady=6)
        quick2 = ttk.Frame(left)
        quick2.pack(fill="x", padx=8, pady=(4, 0))
        ttk.Button(quick2, text="撤回", command=self.undo).pack(side=LEFT, expand=True, fill="x", padx=4)
        ttk.Button(quick2, text="重做", command=self.redo).pack(side=LEFT, expand=True, fill="x", padx=4)

        self.notebook = ttk.Notebook(left)
        self.notebook.pack(fill=BOTH, expand=True, padx=8, pady=8)
        self._build_project_tab()
        self._build_annotation_tab()
        self._build_background_tab()
        self._build_parameter_tab()
        self._build_calculation_tab()

        toolbar = ttk.Frame(right)
        toolbar.pack(fill="x", padx=6, pady=(6, 0))
        ttk.Button(toolbar, text="放大", command=lambda: self.change_zoom(1.25)).pack(side=LEFT, padx=2)
        ttk.Button(toolbar, text="缩小", command=lambda: self.change_zoom(0.80)).pack(side=LEFT, padx=2)
        ttk.Button(toolbar, text="适合窗口", command=self.fit_zoom).pack(side=LEFT, padx=2)
        ttk.Button(toolbar, text="刷新显示", command=self.redraw).pack(side=LEFT, padx=2)
        ttk.Button(toolbar, text="撤回", command=self.undo).pack(side=LEFT, padx=(16, 2))
        ttk.Button(toolbar, text="重做", command=self.redo).pack(side=LEFT, padx=2)
        ttk.Label(toolbar, text="缩放").pack(side=LEFT, padx=(16, 2))
        ttk.Spinbox(toolbar, from_=1.0, to=30.0, increment=0.5, textvariable=self.zoom, width=6, command=self.redraw).pack(side=LEFT)
        ttk.Label(toolbar, text="像素/格").pack(side=LEFT, padx=4)

        canvas_frame = ttk.Frame(right)
        canvas_frame.pack(fill=BOTH, expand=True, padx=6, pady=6)
        self.canvas = tk.Canvas(canvas_frame, background="#f6f6f6", highlightthickness=1, highlightbackground="#cccccc")
        hbar = ttk.Scrollbar(canvas_frame, orient=HORIZONTAL, command=self.canvas.xview)
        vbar = ttk.Scrollbar(canvas_frame, orient=VERTICAL, command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=hbar.set, yscrollcommand=vbar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        vbar.grid(row=0, column=1, sticky="ns")
        hbar.grid(row=1, column=0, sticky="ew")
        canvas_frame.columnconfigure(0, weight=1)
        canvas_frame.rowconfigure(0, weight=1)

        self.status = StringVar(value="就绪")
        ttk.Label(right, textvariable=self.status, anchor="w").pack(fill="x", padx=6, pady=(0, 6))

        self.canvas.bind("<ButtonPress-1>", self.on_left_press)
        self.canvas.bind("<B1-Motion>", self.on_left_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_left_release)
        self.canvas.bind("<ButtonPress-3>", self.finish_polygon)
        self.canvas.bind("<MouseWheel>", self.on_mouse_wheel)
        self.canvas.bind("<ButtonPress-2>", self.on_middle_press)
        self.canvas.bind("<B2-Motion>", self.on_middle_drag)
        self.canvas.bind("<ButtonRelease-2>", self.on_middle_release)
        self.root.bind_all("<Escape>", self.cancel_polygon_event)
        self.root.bind_all("<Control-z>", lambda _: self.undo())
        self.root.bind_all("<Control-y>", lambda _: self.redo())
        self.root.bind_all("<Control-Z>", lambda _: self.undo())
        self.root.bind_all("<Control-Y>", lambda _: self.redo())

    def _build_project_tab(self) -> None:
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="项目")
        self._row_spin(tab, "栅格列数", self.grid_width, 10, 1200, 10)
        self._row_spin(tab, "栅格行数", self.grid_height, 10, 1200, 10)
        self._row_spin(tab, "单元格尺寸（米/格）", self.cell_size, 0.1, 20.0, 0.5)
        ttk.Button(tab, text="新建/重置栅格项目", command=self.new_project).pack(fill="x", padx=8, pady=6)
        ttk.Button(tab, text="上传底图", command=self.load_background).pack(fill="x", padx=8, pady=3)
        ttk.Separator(tab).pack(fill="x", padx=8, pady=8)
        ttk.Label(tab, textvariable=self.scale_text, wraplength=310).pack(fill="x", padx=8, pady=4)
        transform = ttk.LabelFrame(tab, text="底图调整")
        transform.pack(fill="x", padx=8, pady=6)
        ttk.Checkbutton(transform, text="开启底图调整模式", variable=self.background_adjust_mode, command=self.redraw).pack(anchor="w", padx=8, pady=4)
        ttk.Label(transform, text="开启后：拖动底图可平移，滚轮可缩放，拖拽四角可等比缩放。", wraplength=310).pack(fill="x", padx=8, pady=3)
        self.bg_scale = DoubleVar(value=1.0)
        self.bg_rotation = DoubleVar(value=0.0)
        self.bg_offset_col = DoubleVar(value=0.0)
        self.bg_offset_row = DoubleVar(value=0.0)
        self._row_spin(transform, "底图缩放", self.bg_scale, 0.1, 5.0, 0.05, self.update_background_transform)
        self._row_spin(transform, "旋转角度", self.bg_rotation, -180, 180, 1, self.update_background_transform)
        self._row_spin(transform, "横向平移（格）", self.bg_offset_col, -1200, 1200, 1, self.update_background_transform)
        self._row_spin(transform, "纵向平移（格）", self.bg_offset_row, -1200, 1200, 1, self.update_background_transform)
        self._row_spin(transform, "底图透明度", self.background_opacity, 0.0, 1.0, 0.05, self.redraw)
        ttk.Button(transform, text="应用底图变换", command=self.update_background_transform).pack(fill="x", padx=8, pady=4)
        ttk.Button(transform, text="重置底图变换", command=self.reset_background_transform).pack(fill="x", padx=8, pady=4)
        ttk.Label(tab, text="提示：底图只是参考层，标注数据始终写入栅格。", wraplength=310).pack(fill="x", padx=8, pady=4)

    def _build_annotation_tab(self) -> None:
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="标注")

        base_box = ttk.LabelFrame(tab, text="基底空间类型")
        base_box.pack(fill="x", padx=8, pady=6)
        base_labels = {meta["label"]: key for key, meta in BASE_CATEGORIES.items() if key != "unknown"}
        ttk.Label(base_box, text="先绘制互斥的空间基底。默认全图为可步行区域。", wraplength=310).pack(fill="x", padx=8, pady=3)
        self.base_combo = ttk.Combobox(base_box, values=list(base_labels.keys()), state="readonly")
        self.base_combo.current(0)
        self.base_combo.pack(fill="x", padx=8, pady=4)
        self.base_combo.bind(
            "<<ComboboxSelected>>",
            lambda _: (self.target_type.set("base"), self.base_category.set(base_labels[self.base_combo.get()])),
        )
        ttk.Button(base_box, text="切换到基底绘制", command=lambda: self.target_type.set("base")).pack(fill="x", padx=8, pady=4)

        attr_box = ttk.LabelFrame(tab, text="属性叠加图层")
        attr_box.pack(fill="x", padx=8, pady=6)
        attr_labels = {meta["label"]: key for key, meta in ATTRIBUTE_LAYERS.items()}
        self.attr_combo = ttk.Combobox(attr_box, values=list(attr_labels.keys()), state="readonly")
        self.attr_combo.current(0)
        self.attr_combo.pack(fill="x", padx=8, pady=4)
        self.attr_combo.bind(
            "<<ComboboxSelected>>",
            lambda _: (self.target_type.set("attribute"), self.attr_category.set(attr_labels[self.attr_combo.get()])),
        )
        ttk.Button(attr_box, text="切换到属性绘制", command=lambda: self.target_type.set("attribute")).pack(fill="x", padx=8, pady=4)
        visible_row = ttk.Frame(attr_box)
        visible_row.pack(fill="x", padx=8, pady=2)
        ttk.Button(visible_row, text="全部显示", command=self.show_all_attributes).pack(side=LEFT, expand=True, fill="x", padx=2)
        ttk.Button(visible_row, text="全部关闭", command=self.hide_all_attributes).pack(side=LEFT, expand=True, fill="x", padx=2)
        ttk.Label(attr_box, text="显示/隐藏属性图层", anchor="w").pack(fill="x", padx=8, pady=(4, 0))
        for key, meta in ATTRIBUTE_LAYERS.items():
            ttk.Checkbutton(attr_box, text=meta["label"], variable=self.attr_visibility[key], command=self.redraw).pack(anchor="w", padx=8, pady=1)

        mode = ttk.LabelFrame(tab, text="写入方式")
        mode.pack(fill="x", padx=8, pady=6)
        ttk.Radiobutton(mode, text="上色/设为当前类别", variable=self.paint_mode, value="paint").pack(anchor="w", padx=8, pady=2)
        ttk.Radiobutton(mode, text="擦除当前格/图层", variable=self.paint_mode, value="erase").pack(anchor="w", padx=8, pady=2)

        tools = ttk.LabelFrame(tab, text="栅格工具")
        tools.pack(fill="x", padx=8, pady=6)
        for text, value in [("单格点击", "cell"), ("圆形笔刷", "circle"), ("拖拽矩形", "rect"), ("多边形点选", "polygon"), ("移动选区", "move")]:
            ttk.Radiobutton(tools, text=text, variable=self.tool, value=value, command=self.cancel_polygon).pack(anchor="w", padx=8, pady=2)
        self._row_spin(tools, "圆形半径（格）", self.brush_radius, 1, 100, 1)
        ttk.Label(tools, text="多边形：左键逐点，右键完成并写入。", wraplength=310).pack(fill="x", padx=8, pady=4)
        ttk.Label(tools, text="移动选区：先拖拽框选，再从选区内拖动到新位置。", wraplength=310).pack(fill="x", padx=8, pady=2)

        precise = ttk.LabelFrame(tab, text="精确形状")
        precise.pack(fill="x", padx=8, pady=6)
        self.rect_center_row = DoubleVar(value=60)
        self.rect_center_col = DoubleVar(value=60)
        self.rect_h = DoubleVar(value=20)
        self.rect_w = DoubleVar(value=40)
        self.rect_angle = DoubleVar(value=0)
        self._row_spin(precise, "中心行", self.rect_center_row, 0, 1200, 1)
        self._row_spin(precise, "中心列", self.rect_center_col, 0, 1200, 1)
        self._row_spin(precise, "高度（格）", self.rect_h, 1, 1200, 1)
        self._row_spin(precise, "宽度（格）", self.rect_w, 1, 1200, 1)
        self._row_spin(precise, "角度（度）", self.rect_angle, -180, 180, 1)
        ttk.Button(precise, text="应用旋转矩形", command=self.apply_precise_rectangle).pack(fill="x", padx=8, pady=4)

        ttk.Button(tab, text="清空当前图层", command=self.clear_current_layer).pack(fill="x", padx=8, pady=4)

    def _build_background_tab(self) -> None:
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="图层")
        ttk.Checkbutton(tab, text="显示基底标注", variable=self.show_base, command=self.redraw).pack(anchor="w", padx=8, pady=3)
        ttk.Checkbutton(tab, text="显示栅格线", variable=self.show_grid, command=self.redraw).pack(anchor="w", padx=8, pady=3)
        attrs = ttk.LabelFrame(tab, text="显示属性图层")
        attrs.pack(fill="x", padx=8, pady=6)
        for key, meta in ATTRIBUTE_LAYERS.items():
            ttk.Checkbutton(attrs, text=meta["label"], variable=self.attr_visibility[key], command=self.redraw).pack(anchor="w", padx=8, pady=1)

        colors = ttk.LabelFrame(tab, text="图层颜色")
        colors.pack(fill=BOTH, expand=True, padx=8, pady=6)
        ttk.Button(colors, text="恢复默认配色", command=self.restore_default_colors).pack(fill="x", padx=8, pady=4)
        color_canvas = tk.Canvas(colors, height=260)
        color_inner = ttk.Frame(color_canvas)
        color_scroll = ttk.Scrollbar(colors, orient=VERTICAL, command=color_canvas.yview)
        color_canvas.configure(yscrollcommand=color_scroll.set)
        color_canvas.pack(side=LEFT, fill=BOTH, expand=True)
        color_scroll.pack(side=RIGHT, fill="y")
        color_canvas.create_window((0, 0), window=color_inner, anchor="nw")
        color_inner.bind("<Configure>", lambda _: color_canvas.configure(scrollregion=color_canvas.bbox("all")))
        ttk.Label(color_inner, text="基底空间类型").pack(anchor="w", padx=8, pady=(6, 2))
        self.color_buttons: dict[tuple[str, str], tk.Button] = {}
        for key, meta in BASE_CATEGORIES.items():
            if key == "unknown":
                continue
            self._color_row(color_inner, "base", key, meta["label"])
        ttk.Label(color_inner, text="属性叠加图层").pack(anchor="w", padx=8, pady=(10, 2))
        for key, meta in ATTRIBUTE_LAYERS.items():
            self._color_row(color_inner, "attribute", key, meta["label"])

    def _build_parameter_tab(self) -> None:
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="参数")
        scenario = ttk.LabelFrame(tab, text="权重情景")
        scenario.pack(fill="x", padx=8, pady=6)
        self.scenario_name = StringVar(value="均衡情景")
        ttk.Combobox(scenario, textvariable=self.scenario_name, values=list(SCENARIOS.keys()), state="readonly").pack(fill="x", padx=8, pady=4)
        ttk.Button(scenario, text="应用权重情景", command=self.apply_scenario_to_params).pack(fill="x", padx=8, pady=4)

        self.param_vars: dict[str, DoubleVar | BooleanVar] = {}
        params_frame = ttk.Frame(tab)
        params_frame.pack(fill=BOTH, expand=True)
        canvas = tk.Canvas(params_frame, height=430)
        inner = ttk.Frame(canvas)
        scrollbar = ttk.Scrollbar(params_frame, orient=VERTICAL, command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side=LEFT, fill=BOTH, expand=True)
        scrollbar.pack(side=RIGHT, fill="y")
        canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        for key, value in self.params.items():
            if isinstance(value, bool):
                var = BooleanVar(value=value)
                self.param_vars[key] = var
                ttk.Checkbutton(inner, text=PARAM_LABELS.get(key, key), variable=var).pack(anchor="w", padx=8, pady=3)
            elif isinstance(value, (int, float)):
                var = DoubleVar(value=float(value))
                self.param_vars[key] = var
                self._row_spin(inner, PARAM_LABELS.get(key, key), var, 0.0, 3000.0, 0.05)

        ttk.Button(tab, text="保存参数", command=self.save_params_from_ui).pack(fill="x", padx=8, pady=6)

    def _build_calculation_tab(self) -> None:
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="计算导出")
        self.top_n = IntVar(value=10)
        self._row_spin(tab, "候选点数量", self.top_n, 5, 100, 1)
        ttk.Button(tab, text="运行适宜性计算", command=self.run_calculation).pack(fill="x", padx=8, pady=6)

        result_layers = ttk.LabelFrame(tab, text="结果图层显示")
        result_layers.pack(fill="x", padx=8, pady=6)
        self.score_combo = ttk.Combobox(
            result_layers,
            textvariable=self.score_label,
            values=[SCORE_LABELS[key] for key in SCORE_LABELS],
            state="readonly",
        )
        self.score_combo.pack(fill="x", padx=8, pady=4)
        self.score_combo.bind("<<ComboboxSelected>>", lambda _: self.update_score_layer())
        ttk.Checkbutton(result_layers, text="显示适宜性热力图", variable=self.show_heatmap, command=self.redraw).pack(anchor="w", padx=8, pady=2)
        self._row_spin(result_layers, "热力图透明度", self.heatmap_opacity, 0.1, 0.9, 0.05, self.redraw)
        ttk.Checkbutton(result_layers, text="显示候选区", variable=self.show_candidate_zones, command=self.redraw).pack(anchor="w", padx=8, pady=2)
        zone_spin = self._row_spin(result_layers, "候选区最低总分(可输入)", self.candidate_zone_threshold, 1.0, 5.0, 0.05, self.rebuild_candidate_zones)
        zone_spin.bind("<Return>", lambda _: self.rebuild_candidate_zones())
        zone_spin.bind("<FocusOut>", lambda _: self.rebuild_candidate_zones())
        ttk.Button(result_layers, text="更新候选区", command=self.rebuild_candidate_zones).pack(fill="x", padx=8, pady=3)
        ttk.Checkbutton(result_layers, text="显示候选点", variable=self.show_candidates, command=self.redraw).pack(anchor="w", padx=8, pady=2)
        ttk.Checkbutton(result_layers, text="显示选中候选点分析", variable=self.show_selected_analysis, command=self.redraw).pack(anchor="w", padx=8, pady=2)
        self.candidate_combo = ttk.Combobox(result_layers, textvariable=self.selected_candidate, values=[], state="readonly")
        self.candidate_combo.pack(fill="x", padx=8, pady=4)
        self.candidate_combo.bind("<<ComboboxSelected>>", lambda _: self.redraw())

        export_box = ttk.LabelFrame(tab, text="单独导出")
        export_box.pack(fill="x", padx=8, pady=6)
        ttk.Checkbutton(export_box, text="导出时自动裁剪未绘制区域", variable=self.crop_exports).pack(anchor="w", padx=8, pady=2)
        ttk.Button(export_box, text="导出当前热力图 PNG", command=self.export_heatmap).pack(fill="x", padx=8, pady=2)
        ttk.Button(export_box, text="导出候选点图 PNG", command=self.export_candidate_map).pack(fill="x", padx=8, pady=2)
        ttk.Button(export_box, text="导出候选区图 PNG", command=self.export_candidate_zone_map).pack(fill="x", padx=8, pady=2)
        ttk.Button(export_box, text="导出选中点分析图 PNG", command=self.export_selected_analysis_map).pack(fill="x", padx=8, pady=2)
        ttk.Button(export_box, text="一键导出全部适宜性图", command=self.export_all_maps).pack(fill="x", padx=8, pady=6)
        ttk.Separator(tab).pack(fill="x", padx=8, pady=8)
        self.result_text = tk.Text(tab, height=24, wrap="none")
        self.result_text.pack(fill=BOTH, expand=True, padx=8, pady=6)

    def _row_spin(self, parent, label: str, var, from_, to, inc, command=None) -> None:
        row = ttk.Frame(parent)
        row.pack(fill="x", padx=8, pady=3)
        ttk.Label(row, text=label, width=18).pack(side=LEFT)
        spin = ttk.Spinbox(row, textvariable=var, from_=from_, to=to, increment=inc, width=12, command=command)
        spin.pack(side=RIGHT)
        return spin

    def _color_row(self, parent, group: str, key: str, label: str) -> None:
        row = ttk.Frame(parent)
        row.pack(fill="x", padx=8, pady=2)
        ttk.Label(row, text=label, width=20).pack(side=LEFT)
        color = self.color_config[group][key]
        btn = tk.Button(row, text=color, width=9, background=color, command=lambda: self.choose_color(group, key))
        btn.pack(side=RIGHT)
        self.color_buttons[(group, key)] = btn

    def choose_color(self, group: str, key: str) -> None:
        current = self.color_config[group][key]
        chosen = colorchooser.askcolor(color=current, title="选择图层颜色")
        if chosen and chosen[1]:
            self.color_config[group][key] = chosen[1]
            self.apply_colors_to_runtime()
            self.update_color_buttons()
            self.redraw()

    def update_color_buttons(self) -> None:
        for (group, key), button in self.color_buttons.items():
            color = self.color_config[group][key]
            button.configure(text=color, background=color)

    def apply_colors_to_runtime(self) -> None:
        self.color_config = normalize_color_config(self.color_config)
        apply_color_config(self.color_config)

    def restore_default_colors(self) -> None:
        self.color_config = default_color_config()
        self.apply_colors_to_runtime()
        self.update_color_buttons()
        self.redraw()

    def show_all_attributes(self) -> None:
        for var in self.attr_visibility.values():
            var.set(True)
        self.redraw()

    def hide_all_attributes(self) -> None:
        for var in self.attr_visibility.values():
            var.set(False)
        self.redraw()

    def new_project(self) -> None:
        width = int(self.grid_width.get())
        height = int(self.grid_height.get())
        self.base_layer = create_empty_base(height, width)
        self.attribute_layers = create_empty_attributes(height, width)
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.result = None
        self.rect_center_row.set(height / 2)
        self.rect_center_col.set(width / 2)
        self.cancel_polygon()
        self.redraw()
        self.status.set(f"已新建 {width} × {height} 栅格项目。")

    def load_background(self) -> None:
        path = filedialog.askopenfilename(title="选择底图", filetypes=[("图片文件", "*.png *.jpg *.jpeg *.webp"), ("所有文件", "*.*")])
        if not path:
            return
        self.background_image = Image.open(path).convert("RGBA")
        self.redraw()
        self.status.set(f"已加载底图：{path}")

    def save_project(self) -> None:
        if not self.ensure_project():
            return
        path = filedialog.asksaveasfilename(
            title="保存项目",
            defaultextension=".json",
            initialdir=DATA_DIR,
            filetypes=[("JSON 文件", "*.json")],
        )
        if not path:
            return
        self.save_params_from_ui(show_message=False)
        payload = serialize_project(
            self.grid_width.get(),
            self.grid_height.get(),
            self.cell_size.get(),
            self.base_layer,
            self.attribute_layers,
            self.background_image,
            self.background_transform,
            include_background=True,
            background_opacity=self.background_opacity.get(),
            color_config=self.color_config,
            parameters=self.params,
        )
        Path(path).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        self.status.set(f"项目已保存：{path}")

    def load_project(self) -> None:
        path = filedialog.askopenfilename(title="加载项目", filetypes=[("JSON 文件", "*.json")])
        if not path:
            return
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        project = deserialize_project(payload)
        self.grid_width.set(project["grid_width"])
        self.grid_height.set(project["grid_height"])
        self.cell_size.set(project["cell_size"])
        self.base_layer = project["base_layer"]
        self.attribute_layers = project["attribute_layers"]
        self.background_image = project["background_image"]
        self.background_transform = normalize_background_transform(project.get("background_transform"))
        self.background_opacity.set(float(project.get("background_opacity", 0.70)))
        self.color_config = normalize_color_config(project.get("color_config"))
        self.apply_colors_to_runtime()
        self.update_color_buttons()
        if project.get("parameters"):
            self.params.update(project["parameters"])
            self.sync_param_vars()
        self.sync_background_vars()
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.result = None
        self.cancel_polygon()
        self.redraw()
        self.status.set(f"项目已加载：{path}")

    def snapshot_layers(self) -> tuple[np.ndarray, dict[str, np.ndarray]]:
        return (
            self.base_layer.copy(),
            {key: value.copy() for key, value in self.attribute_layers.items()},
        )

    def push_undo(self) -> None:
        if not self.ensure_project():
            return
        self.undo_stack.append(self.snapshot_layers())
        if len(self.undo_stack) > 60:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def restore_snapshot(self, snapshot: tuple[np.ndarray, dict[str, np.ndarray]]) -> None:
        self.base_layer = snapshot[0].copy()
        self.attribute_layers = create_empty_attributes(self.base_layer.shape[0], self.base_layer.shape[1])
        for key, value in snapshot[1].items():
            if key in self.attribute_layers:
                self.attribute_layers[key] = value.copy()
        self.result = None
        self.redraw()

    def undo(self) -> None:
        if not self.undo_stack or not self.ensure_project():
            self.status.set("没有可撤回的操作。")
            return
        self.redo_stack.append(self.snapshot_layers())
        self.restore_snapshot(self.undo_stack.pop())
        self.status.set("已撤回上一步操作。")

    def redo(self) -> None:
        if not self.redo_stack or not self.ensure_project():
            self.status.set("没有可重做的操作。")
            return
        self.undo_stack.append(self.snapshot_layers())
        self.restore_snapshot(self.redo_stack.pop())
        self.status.set("已重做上一步操作。")

    def update_background_transform(self) -> None:
        self.background_transform = {
            "scale": self.bg_scale.get(),
            "rotation": self.bg_rotation.get(),
            "offset_col": self.bg_offset_col.get(),
            "offset_row": self.bg_offset_row.get(),
        }
        self.redraw()

    def sync_background_vars(self) -> None:
        transform = normalize_background_transform(self.background_transform)
        self.bg_scale.set(transform["scale"])
        self.bg_rotation.set(transform["rotation"])
        self.bg_offset_col.set(transform["offset_col"])
        self.bg_offset_row.set(transform["offset_row"])

    def reset_background_transform(self) -> None:
        self.background_transform = default_background_transform()
        self.sync_background_vars()
        self.redraw()

    def redraw(self) -> None:
        if self.base_layer is None or self.attribute_layers is None:
            return
        zoom = max(1.0, float(self.zoom.get()))
        width = max(1, int(round(self.grid_width.get() * zoom)))
        height = max(1, int(round(self.grid_height.get() * zoom)))
        image = self.render_canvas_image(width, height, include_results=True)
        self._image_ref = ImageTk.PhotoImage(image)
        self.canvas.delete("grid_image")
        self.canvas.create_image(0, 0, image=self._image_ref, anchor="nw", tags="grid_image")
        self.canvas.tag_lower("grid_image")
        self.canvas.configure(scrollregion=(0, 0, width, height))
        self.scale_text.set(
            f"当前比例：1 格 = {float(self.cell_size.get()):g} 米；"
            f"研究区约 {self.grid_width.get() * float(self.cell_size.get()):.1f} m × "
            f"{self.grid_height.get() * float(self.cell_size.get()):.1f} m。"
        )
        self.status.set(f"显示尺寸 {width} × {height} 像素，缩放 {zoom:.1f} 像素/格。")

    def selected_score_array(self) -> np.ndarray | None:
        if self.result is None:
            return None
        return self.score_array_for_key(self.score_key.get())

    def score_array_for_key(self, key: str) -> np.ndarray | None:
        if self.result is None:
            return None
        if key == "final":
            return self.result.final_score
        return self.result.score_maps.get(key)

    def update_score_layer(self) -> None:
        label = self.score_label.get()
        for key, value in SCORE_LABELS.items():
            if value == label:
                self.score_key.set(key)
                break
        self.redraw()

    def render_canvas_image(
        self,
        width: int,
        height: int,
        include_results: bool = True,
        force_heatmap: bool | None = None,
        force_candidate_zones: bool | None = None,
        force_candidates: bool | None = None,
        force_analysis: bool | None = None,
        include_grid: bool = True,
        include_decorations: bool = True,
        score_override: np.ndarray | None = None,
        heatmap_opacity_override: float | None = None,
    ) -> Image.Image:
        heatmap_active = include_results and self.result is not None and (self.show_heatmap.get() if force_heatmap is None else force_heatmap)
        shown_attrs = [] if heatmap_active else [key for key, var in self.attr_visibility.items() if var.get()]
        image = render_grid_background(
            self.base_layer,
            self.attribute_layers,
            None if heatmap_active else self.background_image,
            width,
            height,
            0.0 if heatmap_active else self.background_opacity.get(),
            background_transform=self.background_transform,
            show_base=False if heatmap_active else self.show_base.get(),
            shown_attributes=shown_attrs,
            show_grid=False,
        )
        if heatmap_active:
            image = composite_score_heatmap(
                image,
                score_override if score_override is not None else self.selected_score_array(),
                opacity=self.heatmap_opacity.get() if heatmap_opacity_override is None else heatmap_opacity_override,
                cmap_name="academic",
            )
        draw = ImageDraw.Draw(image, "RGBA")
        if include_results and self.result is not None:
            if self.show_candidate_zones.get() if force_candidate_zones is None else force_candidate_zones:
                image = self.apply_candidate_zone_overlay(image, width, height)
                draw = ImageDraw.Draw(image, "RGBA")
            if self.show_candidates.get() if force_candidates is None else force_candidates:
                self.draw_candidate_overlay(draw, width, height)
            if self.show_selected_analysis.get() if force_analysis is None else force_analysis:
                self.draw_selected_candidate_analysis(draw, width, height)
        if include_grid and self.show_grid.get():
            draw_grid(image, self.grid_width.get(), self.grid_height.get())
        if include_decorations:
            self.draw_scale_bar(draw, width, height)
            self.draw_legend(draw, width, height)
        if include_decorations and self.background_adjust_mode.get() and self.active_tab_text() == "项目":
            self.draw_background_transform_box(draw, width, height)
        if include_decorations:
            self.draw_move_selection_preview(draw, width, height)
        return image

    def ui_font(self, size: int = 14):
        for path in [
            "C:/Windows/Fonts/msyh.ttc",
            "C:/Windows/Fonts/simhei.ttf",
            "C:/Windows/Fonts/simsun.ttc",
        ]:
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
        return ImageFont.load_default()

    def draw_scale_bar(self, draw: ImageDraw.ImageDraw, width: int, height: int) -> None:
        cell_size = max(float(self.cell_size.get()), 0.001)
        px_per_meter = width / max(1, self.grid_width.get()) / cell_size
        target_px = max(80, min(180, width * 0.18))
        raw_m = target_px / max(px_per_meter, 0.001)
        choices = [1, 2, 5, 10, 20, 50, 100, 200, 500]
        scale_m = min(choices, key=lambda value: abs(value - raw_m))
        bar_w = max(20, scale_m * px_per_meter)
        x0 = 24
        y0 = height - 34
        font = self.ui_font(13)
        draw.rounded_rectangle((x0 - 10, y0 - 18, x0 + bar_w + 14, y0 + 22), radius=4, fill=(255, 255, 255, 210), outline=(80, 80, 80, 180))
        draw.line((x0, y0, x0 + bar_w, y0), fill=(20, 20, 20, 255), width=4)
        draw.line((x0, y0 - 6, x0, y0 + 6), fill=(20, 20, 20, 255), width=2)
        draw.line((x0 + bar_w, y0 - 6, x0 + bar_w, y0 + 6), fill=(20, 20, 20, 255), width=2)
        draw.text((x0, y0 - 18), f"{scale_m:g} 米", fill=(20, 20, 20, 255), font=font)

    def draw_legend(self, draw: ImageDraw.ImageDraw, width: int, height: int) -> None:
        font = self.ui_font(12)
        items: list[tuple[str, str]] = []
        if self.result is not None and self.show_heatmap.get():
            self.draw_suitability_legend(draw, width, height)
            return
        if self.show_base.get():
            selected_base = set(np.unique(self.base_layer).astype(int).tolist()) if self.base_layer is not None else set()
            for key, meta in BASE_CATEGORIES.items():
                if key != "unknown" and int(meta["code"]) in selected_base:
                    items.append((meta["label"], meta["color"]))
        for key, var in self.attr_visibility.items():
            if var.get() and self.attribute_layers is not None and self.attribute_layers[key].any():
                items.append((ATTRIBUTE_LAYERS[key]["label"], ATTRIBUTE_LAYERS[key]["color"]))
        if self.result is not None and self.show_heatmap.get():
            items.append((f"热力图：{SCORE_LABELS.get(self.score_key.get(), self.score_key.get())}", "#D9EF8B"))
        if self.result is not None and self.show_candidate_zones.get():
            items.append(("候选区", "#1C3870"))
        if self.result is not None and self.show_candidates.get():
            items.append(("候选点", "#FFEB3B"))
        if not items:
            return
        items = items[:14]
        box_w = 250
        box_h = 28 + len(items) * 22
        x0 = max(12, width - box_w - 18)
        y0 = 18
        draw.rounded_rectangle((x0, y0, x0 + box_w, y0 + box_h), radius=5, fill=(255, 255, 255, 218), outline=(80, 80, 80, 160))
        draw.text((x0 + 10, y0 + 6), "图例", fill=(20, 20, 20, 255), font=self.ui_font(14))
        y = y0 + 30
        for label, color in items:
            rgb = tuple(int(color.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
            draw.rectangle((x0 + 10, y + 3, x0 + 26, y + 17), fill=rgb + (210,), outline=(50, 50, 50, 180))
            draw.text((x0 + 34, y), label, fill=(20, 20, 20, 255), font=font)
            y += 22

    def draw_suitability_legend(self, draw: ImageDraw.ImageDraw, width: int, height: int) -> None:
        font = self.ui_font(12)
        title_font = self.ui_font(14)
        labels = [
            ("5 很适宜", ACADEMIC_SCORE_COLORS[4]),
            ("4 较适宜", ACADEMIC_SCORE_COLORS[3]),
            ("3 一般", ACADEMIC_SCORE_COLORS[2]),
            ("2 较不适宜", ACADEMIC_SCORE_COLORS[1]),
            ("1 不适宜/硬排除", ACADEMIC_SCORE_COLORS[0]),
        ]
        box_w = 250
        box_h = 38 + len(labels) * 24
        x0 = max(12, width - box_w - 18)
        y0 = 18
        draw.rounded_rectangle((x0, y0, x0 + box_w, y0 + box_h), radius=5, fill=(255, 255, 255, 224), outline=(80, 80, 80, 160))
        title = SCORE_LABELS.get(self.score_key.get(), self.score_key.get())
        draw.text((x0 + 10, y0 + 7), f"适宜性图例：{title}", fill=(20, 20, 20, 255), font=title_font)
        y = y0 + 34
        for label, color in labels:
            rgb = tuple(int(color.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
            draw.rectangle((x0 + 10, y + 3, x0 + 32, y + 19), fill=rgb + (230,), outline=(50, 50, 50, 160))
            draw.text((x0 + 42, y), label, fill=(20, 20, 20, 255), font=font)
            y += 24

    def background_bbox(self, width: int, height: int) -> tuple[float, float, float, float] | None:
        if self.background_image is None:
            return None
        source_w, source_h = self.background_image.size
        if source_w <= 0 or source_h <= 0:
            return None
        transform = normalize_background_transform(self.background_transform)
        fit_scale = min(width / source_w, height / source_h)
        final_scale = max(0.01, fit_scale * transform["scale"])
        img_w = source_w * final_scale
        img_h = source_h * final_scale
        angle = np.deg2rad(transform["rotation"])
        bbox_w = abs(img_w * np.cos(angle)) + abs(img_h * np.sin(angle))
        bbox_h = abs(img_w * np.sin(angle)) + abs(img_h * np.cos(angle))
        col_scale = width / max(1, self.grid_width.get())
        row_scale = height / max(1, self.grid_height.get())
        cx = width / 2 + transform["offset_col"] * col_scale
        cy = height / 2 + transform["offset_row"] * row_scale
        return (cx - bbox_w / 2, cy - bbox_h / 2, cx + bbox_w / 2, cy + bbox_h / 2)

    def draw_background_transform_box(self, draw: ImageDraw.ImageDraw, width: int, height: int) -> None:
        bbox = self.background_bbox(width, height)
        if bbox is None:
            return
        x0, y0, x1, y1 = bbox
        draw.rectangle((x0, y0, x1, y1), outline=(33, 150, 243, 255), width=3)
        for x, y in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]:
            draw.rectangle((x - 6, y - 6, x + 6, y + 6), fill=(255, 255, 255, 245), outline=(33, 150, 243, 255), width=2)
        draw.text((x0, max(0, y0 - 20)), "底图调整模式", fill=(20, 90, 160, 255), font=self.ui_font(13))

    def hit_background_handle(self, x: float, y: float, width: int, height: int) -> str | None:
        bbox = self.background_bbox(width, height)
        if bbox is None:
            return None
        x0, y0, x1, y1 = bbox
        for name, hx, hy in [("nw", x0, y0), ("ne", x1, y0), ("se", x1, y1), ("sw", x0, y1)]:
            if abs(x - hx) <= 12 and abs(y - hy) <= 12:
                return name
        if x0 <= x <= x1 and y0 <= y <= y1:
            return "move"
        return None

    def handle_background_press(self, event) -> bool:
        if not (self.background_adjust_mode.get() and self.active_tab_text() == "项目"):
            return False
        width = max(1, int(round(self.grid_width.get() * max(1.0, float(self.zoom.get())))))
        height = max(1, int(round(self.grid_height.get() * max(1.0, float(self.zoom.get())))))
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        hit = self.hit_background_handle(x, y, width, height)
        if hit is None:
            hit = "move"
        self._bg_drag_mode = "scale" if hit in {"nw", "ne", "se", "sw"} else "move"
        self._bg_drag_start = (x, y)
        self._bg_transform_start = dict(self.background_transform)
        self._bg_bbox_start = self.background_bbox(width, height)
        self.status.set("正在调整底图。")
        return True

    def handle_background_drag(self, event) -> bool:
        if self._bg_drag_mode is None or self._bg_drag_start is None or self._bg_transform_start is None:
            return False
        zoom = max(1.0, float(self.zoom.get()))
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        sx, sy = self._bg_drag_start
        transform = dict(self._bg_transform_start)
        if self._bg_drag_mode == "move":
            transform["offset_col"] = self._bg_transform_start["offset_col"] + (x - sx) / zoom
            transform["offset_row"] = self._bg_transform_start["offset_row"] + (y - sy) / zoom
        elif self._bg_bbox_start is not None:
            x0, y0, x1, y1 = self._bg_bbox_start
            cx = (x0 + x1) / 2
            cy = (y0 + y1) / 2
            old_dist = max(np.hypot(sx - cx, sy - cy), 1.0)
            new_dist = max(np.hypot(x - cx, y - cy), 1.0)
            transform["scale"] = max(0.1, min(5.0, self._bg_transform_start["scale"] * new_dist / old_dist))
        self.background_transform = normalize_background_transform(transform)
        self.sync_background_vars()
        self.redraw()
        return True

    def handle_background_release(self) -> bool:
        if self._bg_drag_mode is None:
            return False
        self._bg_drag_mode = None
        self._bg_drag_start = None
        self._bg_transform_start = None
        self._bg_bbox_start = None
        self.status.set("底图调整完成。")
        return True

    def cell_center_px(self, row: int, col: int, width: int, height: int) -> tuple[float, float]:
        return (
            (float(col) + 0.5) * width / max(1, self.grid_width.get()),
            (float(row) + 0.5) * height / max(1, self.grid_height.get()),
        )

    def selected_candidate_record(self) -> dict | None:
        if not self._result_rows:
            return None
        label = self.selected_candidate.get()
        if label in self._candidate_options:
            idx = self._candidate_options[label]
            if 0 <= idx < len(self._result_rows):
                return self._result_rows[idx]
        return self._result_rows[0]

    def draw_candidate_overlay(self, draw: ImageDraw.ImageDraw, width: int, height: int) -> None:
        selected = self.selected_candidate_record()
        selected_rank = selected.get("排序") if selected else None
        radius = max(5, int(min(width / max(1, self.grid_width.get()), height / max(1, self.grid_height.get())) * 1.5))
        for record in self._result_rows:
            row = int(record["行"])
            col = int(record["列"])
            x, y = self.cell_center_px(row, col, width, height)
            rank = int(record["排序"])
            fill = (255, 255, 255, 235) if rank != selected_rank else (255, 236, 59, 245)
            outline = (25, 80, 180, 255) if rank != selected_rank else (210, 40, 40, 255)
            r = radius + (3 if rank == selected_rank else 0)
            draw.ellipse((x - r, y - r, x + r, y + r), fill=fill, outline=outline, width=3)
            draw.text((x + r + 2, y - r - 2), str(rank), fill=(20, 20, 20, 255))

    def candidate_zone_min_score(self) -> float:
        try:
            raw_value = float(self.candidate_zone_threshold.get())
        except (tk.TclError, ValueError):
            raw_value = 4.4
            self.candidate_zone_threshold.set(raw_value)
        value = min(5.0, max(1.0, raw_value))
        if abs(value - raw_value) > 1e-9:
            self.candidate_zone_threshold.set(value)
        return value

    def rebuild_candidate_zones(self) -> None:
        if self.result is None:
            self.status.set("请先运行适宜性计算，再更新候选区。")
            return
        threshold = self.candidate_zone_min_score()
        self.candidate_zones = self.compute_candidate_zones(min_score=threshold)
        self.show_candidate_zones.set(True)
        self.status.set(f"候选区已更新：最低总分 {threshold:.2f}，共 {len(self.candidate_zones)} 个候选区。")
        self.redraw()

    def compute_candidate_zones(self, min_score: float = 4.4, eps_cells: float = 4.0, min_samples: int = 5) -> list[dict]:
        if self.result is None:
            return []
        score = self.result.final_score
        rows, cols = np.nonzero(np.isfinite(score) & (score >= min_score))
        if rows.size == 0:
            return []
        points = np.column_stack([rows, cols]).astype(float)
        tree = cKDTree(points)
        neighbors = tree.query_ball_point(points, eps_cells)
        labels = np.full(points.shape[0], -1, dtype=int)
        visited = np.zeros(points.shape[0], dtype=bool)
        cluster_id = 0
        for idx in range(points.shape[0]):
            if visited[idx]:
                continue
            visited[idx] = True
            idx_neighbors = neighbors[idx]
            if len(idx_neighbors) < min_samples:
                continue
            labels[idx] = cluster_id
            seeds = list(idx_neighbors)
            seed_set = set(seeds)
            cursor = 0
            while cursor < len(seeds):
                current = seeds[cursor]
                cursor += 1
                if not visited[current]:
                    visited[current] = True
                    current_neighbors = neighbors[current]
                    if len(current_neighbors) >= min_samples:
                        for item in current_neighbors:
                            if item not in seed_set:
                                seeds.append(item)
                                seed_set.add(item)
                if labels[current] == -1:
                    labels[current] = cluster_id
            cluster_id += 1

        zones = []
        for cid in range(cluster_id):
            member = labels == cid
            if member.sum() < min_samples:
                continue
            zone_rows = rows[member]
            zone_cols = cols[member]
            zone_scores = score[zone_rows, zone_cols]
            member_mask = np.zeros(score.shape, dtype=bool)
            member_mask[zone_rows, zone_cols] = True
            zones.append(
                {
                    "id": cid + 1,
                    "mask": member_mask,
                    "member_mask": member_mask,
                    "mean_score": float(np.nanmean(zone_scores)),
                    "count": int(member.sum()),
                    "center_row": float(zone_rows.mean()),
                    "center_col": float(zone_cols.mean()),
                }
            )
        zones.sort(key=lambda z: z["mean_score"], reverse=True)
        return zones

    def apply_candidate_zone_overlay(self, image: Image.Image, width: int, height: int) -> Image.Image:
        if not self.candidate_zones:
            return image
        result = image.convert("RGBA")
        zone_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        font = self.ui_font(14)
        for idx, zone in enumerate(self.candidate_zones, start=1):
            mask_img = Image.fromarray((zone["mask"].astype(np.uint8) * 255), "L").resize((width, height), Image.Resampling.NEAREST)
            fill = Image.new("RGBA", (width, height), (58, 97, 150, 96))
            zone_layer.alpha_composite(Image.composite(fill, Image.new("RGBA", (width, height), (0, 0, 0, 0)), mask_img))
            boundary = mask_img.filter(ImageFilter.FIND_EDGES)
            halo = boundary.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(radius=1))
            halo_layer = Image.new("RGBA", (width, height), (255, 255, 255, 170))
            zone_layer.alpha_composite(Image.composite(halo_layer, Image.new("RGBA", (width, height), (0, 0, 0, 0)), halo))
            edge = boundary.filter(ImageFilter.MaxFilter(5))
            outline = Image.new("RGBA", (width, height), (28, 56, 112, 245))
            zone_layer.alpha_composite(Image.composite(outline, Image.new("RGBA", (width, height), (0, 0, 0, 0)), edge))
        result.alpha_composite(zone_layer)
        draw = ImageDraw.Draw(result, "RGBA")
        for idx, zone in enumerate(self.candidate_zones, start=1):
            x, y = self.cell_center_px(int(zone["center_row"]), int(zone["center_col"]), width, height)
            label = f"S{idx}: {zone['mean_score']:.2f}"
            draw.rounded_rectangle((x - 35, y - 16, x + 48, y + 12), radius=6, fill=(255, 255, 255, 240), outline=(28, 56, 112, 235), width=2)
            draw.text((x - 27, y - 13), label, fill=(24, 48, 98, 255), font=font)
        return result

    def draw_selected_candidate_analysis(self, draw: ImageDraw.ImageDraw, width: int, height: int) -> None:
        record = self.selected_candidate_record()
        if not record:
            return
        row = int(record["行"])
        col = int(record["列"])
        x, y = self.cell_center_px(row, col, width, height)
        px_per_cell = width / max(1, self.grid_width.get())
        cell_size = max(float(self.cell_size.get()), 0.001)
        exclusion_cells = float(self.params.get("window_exclusion_distance", 5.0)) / cell_size
        penalty_cells = float(self.params.get("window_penalty_distance", 30.0)) / cell_size
        for radius_cells, color, label in [
            (penalty_cells, (255, 152, 0, 70), "扰民惩罚范围"),
            (exclusion_cells, (244, 67, 54, 95), "窗面硬排除范围"),
        ]:
            r = radius_cells * px_per_cell
            draw.ellipse((x - r, y - r, x + r, y + r), outline=color[:3] + (180,), width=2, fill=color)
        if self.attribute_layers is not None:
            wr, wc = np.nonzero(self.attribute_layers["window_sensitive"])
            if wr.size:
                dist_cells = np.sqrt((wr - row) ** 2 + (wc - col) ** 2)
                near = np.flatnonzero(dist_cells <= penalty_cells)
                for idx in near[:200]:
                    wx, wy = self.cell_center_px(int(wr[idx]), int(wc[idx]), width, height)
                    line_color = (244, 67, 54, 150) if dist_cells[idx] <= exclusion_cells else (255, 152, 0, 110)
                    draw.line((x, y, wx, wy), fill=line_color, width=1)
                    draw.ellipse((wx - 3, wy - 3, wx + 3, wy + 3), fill=line_color)
        draw.ellipse((x - 8, y - 8, x + 8, y + 8), fill=(255, 0, 0, 255), outline=(255, 255, 255, 255), width=2)
        paths = self.compute_paths_to_candidate(row, col, max_paths=80)
        font = self.ui_font(12)
        for path, distance in paths:
            if len(path) < 2:
                continue
            points = [self.cell_center_px(r, c, width, height) for r, c in path]
            draw.line(points, fill=(30, 136, 229, 190), width=3)
            label_x, label_y = points[max(0, len(points) // 2)]
            draw.rounded_rectangle((label_x - 4, label_y - 14, label_x + 56, label_y + 4), radius=3, fill=(255, 255, 255, 210))
            draw.text((label_x, label_y - 14), f"{distance:.0f}m", fill=(10, 75, 150, 255), font=font)

    def passable_for_paths(self) -> np.ndarray:
        passable = (
            (self.base_layer == BASE_KEY_TO_CODE["walkable_area"])
            | (self.base_layer == BASE_KEY_TO_CODE["permeable_building"])
            | (self.base_layer == BASE_KEY_TO_CODE["not_recommended"])
            | (self.base_layer == BASE_KEY_TO_CODE["green_area_unwalkable"])
            | (self.base_layer == BASE_KEY_TO_CODE["vehicle_road_walkable"])
        )
        if self.attribute_layers is not None:
            reusable_building = self.attribute_layers["integration_redevelopment"] & (
                (self.base_layer == BASE_KEY_TO_CODE["building"])
                | (self.base_layer == BASE_KEY_TO_CODE["permeable_building"])
            )
            passable |= reusable_building
        return passable

    def path_cost_grid(self) -> np.ndarray:
        cost = np.full(self.base_layer.shape, np.inf, dtype=np.float32)
        cost[self.base_layer == BASE_KEY_TO_CODE["walkable_area"]] = 1.0
        cost[self.base_layer == BASE_KEY_TO_CODE["permeable_building"]] = 1.2
        cost[self.base_layer == BASE_KEY_TO_CODE["not_recommended"]] = 1.4
        cost[self.base_layer == BASE_KEY_TO_CODE["vehicle_road_walkable"]] = 2.5
        cost[self.base_layer == BASE_KEY_TO_CODE["green_area_unwalkable"]] = 3.0
        if self.attribute_layers is not None:
            reusable_building = self.attribute_layers["integration_redevelopment"] & (
                (self.base_layer == BASE_KEY_TO_CODE["building"])
                | (self.base_layer == BASE_KEY_TO_CODE["permeable_building"])
            )
            cost[reusable_building] = 1.4
        return cost

    def nearest_passable_cell(self, row: int, col: int, passable: np.ndarray, max_radius: int = 5) -> tuple[int, int] | None:
        if 0 <= row < passable.shape[0] and 0 <= col < passable.shape[1] and passable[row, col]:
            return row, col
        best = None
        best_dist = 10**9
        for radius in range(1, max_radius + 1):
            r0 = max(0, row - radius)
            r1 = min(passable.shape[0] - 1, row + radius)
            c0 = max(0, col - radius)
            c1 = min(passable.shape[1] - 1, col + radius)
            rr, cc = np.nonzero(passable[r0 : r1 + 1, c0 : c1 + 1])
            for local_r, local_c in zip(rr, cc):
                pr = int(local_r + r0)
                pc = int(local_c + c0)
                dist = abs(pr - row) + abs(pc - col)
                if dist < best_dist:
                    best_dist = dist
                    best = (pr, pc)
            if best is not None:
                return best
        return None

    def compute_paths_to_candidate(self, target_row: int, target_col: int, max_paths: int = 80) -> list[tuple[list[tuple[int, int]], float]]:
        if self.attribute_layers is None or self.base_layer is None:
            return []
        passable = self.passable_for_paths()
        cost = self.path_cost_grid()
        target = self.nearest_passable_cell(target_row, target_col, passable, max_radius=3)
        if target is None:
            return []
        h, w = passable.shape
        dist = np.full((h, w), np.inf, dtype=np.float32)
        next_step: dict[tuple[int, int], tuple[int, int]] = {}
        heap: list[tuple[float, int, int]] = []
        tr, tc = target
        dist[tr, tc] = 0.0
        heapq.heappush(heap, (0.0, tr, tc))
        neighbors = [(-1, 0), (1, 0), (0, -1), (0, 1)]
        while heap:
            current, row, col = heapq.heappop(heap)
            if current != float(dist[row, col]):
                continue
            for dr, dc in neighbors:
                nr, nc = row + dr, col + dc
                if nr < 0 or nr >= h or nc < 0 or nc >= w or not passable[nr, nc]:
                    continue
                step = float(self.cell_size.get()) * (float(cost[row, col]) + float(cost[nr, nc])) / 2.0
                new_dist = current + step
                if new_dist < float(dist[nr, nc]):
                    dist[nr, nc] = new_dist
                    next_step[(nr, nc)] = (row, col)
                    heapq.heappush(heap, (new_dist, nr, nc))

        entrances = list(zip(*np.nonzero(self.attribute_layers["residential_entrance"])))
        starts = []
        for er, ec in entrances:
            near = self.nearest_passable_cell(int(er), int(ec), passable, max_radius=5)
            if near and np.isfinite(dist[near]):
                starts.append((float(dist[near]), near))
        starts.sort(key=lambda item: item[0])
        max_distance = float(self.params.get("max_walking_distance", 100.0))
        in_range = [item for item in starts if item[0] <= max_distance]
        selected_starts = in_range if in_range else starts[:max_paths]
        paths = []
        for distance, start in selected_starts[:max_paths]:
            path = [start]
            current = start
            guard = 0
            while current != target and current in next_step and guard < h * w:
                current = next_step[current]
                path.append(current)
                guard += 1
            if path[-1] == target:
                paths.append((path, float(distance)))
        return paths

    def change_zoom(self, factor: float) -> None:
        self.zoom.set(min(30.0, max(1.0, self.zoom.get() * factor)))
        self.redraw()

    def fit_zoom(self) -> None:
        self.root.update_idletasks()
        w = max(200, self.canvas.winfo_width() - 30)
        h = max(200, self.canvas.winfo_height() - 30)
        self.zoom.set(max(1.0, min(w / self.grid_width.get(), h / self.grid_height.get())))
        self.redraw()

    def canvas_to_cell(self, event) -> tuple[int, int] | None:
        zoom = max(1.0, float(self.zoom.get()))
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        col = int(x // zoom)
        row = int(y // zoom)
        if row < 0 or col < 0 or row >= self.grid_height.get() or col >= self.grid_width.get():
            return None
        return row, col

    def active_tab_text(self) -> str:
        selected = self.notebook.select()
        return self.notebook.tab(selected, "text") if selected else ""

    def select_candidate_at_event(self, event) -> bool:
        if self.result is None or not self._result_rows or not self.show_candidates.get():
            return False
        if self.active_tab_text() != "计算导出":
            return False
        zoom = max(1.0, float(self.zoom.get()))
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        threshold = max(8.0, zoom * 3.0)
        best_label = None
        best_dist = threshold * threshold
        for label, idx in self._candidate_options.items():
            record = self._result_rows[idx]
            cx = (float(record["列"]) + 0.5) * zoom
            cy = (float(record["行"]) + 0.5) * zoom
            dist = (cx - x) ** 2 + (cy - y) ** 2
            if dist <= best_dist:
                best_dist = dist
                best_label = label
        if best_label:
            self.selected_candidate.set(best_label)
            self.show_selected_analysis.set(True)
            self.redraw()
            return True
        return False

    def on_left_press(self, event) -> None:
        if self.handle_background_press(event):
            return
        if self.select_candidate_at_event(event):
            return
        cell = self.canvas_to_cell(event)
        if cell is None or not self.ensure_project():
            return
        tool = self.tool.get()
        if tool == "cell":
            mask = np.zeros_like(self.base_layer, dtype=bool)
            mask[cell] = True
            self.apply_mask(mask, "单格")
        elif tool == "circle":
            self.push_undo()
            self._circle_drag_active = True
            mask = circle_cells(
                self.grid_height.get(),
                self.grid_width.get(),
                cell[0],
                cell[1],
                self.brush_radius.get(),
            )
            self.apply_mask(mask, "圆形笔刷", record_undo=False)
        elif tool == "rect":
            self._start_cell = cell
            self.delete_preview()
        elif tool == "polygon":
            self.add_polygon_point(cell)
        elif tool == "move":
            self.start_move_tool(cell)

    def on_left_drag(self, event) -> None:
        if self.handle_background_drag(event):
            return
        if self.tool.get() == "move":
            self.drag_move_tool(event)
            return
        if self.tool.get() == "circle":
            cell = self.canvas_to_cell(event)
            if cell is not None:
                mask = circle_cells(
                    self.grid_height.get(),
                    self.grid_width.get(),
                    cell[0],
                    cell[1],
                    self.brush_radius.get(),
                )
                self.apply_mask(mask, "圆形笔刷", record_undo=False)
            return
        if self.tool.get() != "rect" or self._start_cell is None:
            return
        cell = self.canvas_to_cell(event)
        if cell is None:
            return
        self.draw_rectangle_preview(self._start_cell, cell)

    def on_left_release(self, event) -> None:
        if self.handle_background_release():
            return
        if self.tool.get() == "move":
            self.release_move_tool(event)
            return
        if self.tool.get() == "circle":
            self._circle_drag_active = False
            return
        if self.tool.get() != "rect" or self._start_cell is None or not self.ensure_project():
            return
        end = self.canvas_to_cell(event)
        start = self._start_cell
        self._start_cell = None
        self.delete_preview()
        if end is None:
            return
        r0, c0 = start
        r1, c1 = end
        row_min, row_max = sorted([r0, r1])
        col_min, col_max = sorted([c0, c1])
        mask = np.zeros_like(self.base_layer, dtype=bool)
        mask[row_min : row_max + 1, col_min : col_max + 1] = True
        self.apply_mask(mask, "矩形")

    def draw_rectangle_preview(self, start: tuple[int, int], end: tuple[int, int]) -> None:
        self.delete_preview()
        zoom = self.zoom.get()
        r0, c0 = start
        r1, c1 = end
        x0, x1 = sorted([c0 * zoom, (c1 + 1) * zoom])
        y0, y1 = sorted([r0 * zoom, (r1 + 1) * zoom])
        self._preview_id = self.canvas.create_rectangle(x0, y0, x1, y1, outline="#ff0000", width=2)

    def draw_move_selection_preview(self, draw: ImageDraw.ImageDraw, width: int, height: int) -> None:
        if self._move_selection is None:
            return
        r0, c0, r1, c1 = self._move_selection
        dr, dc = self._move_delta if self._move_mode == "moving" else (0, 0)
        x0 = (c0 + dc) * width / max(1, self.grid_width.get())
        x1 = (c1 + 1 + dc) * width / max(1, self.grid_width.get())
        y0 = (r0 + dr) * height / max(1, self.grid_height.get())
        y1 = (r1 + 1 + dr) * height / max(1, self.grid_height.get())
        draw.rectangle((x0, y0, x1, y1), outline=(255, 0, 0, 230), width=3)
        draw.text((x0, max(0, y0 - 18)), "移动选区", fill=(220, 0, 0, 255), font=self.ui_font(12))

    def point_in_move_selection(self, cell: tuple[int, int]) -> bool:
        if self._move_selection is None:
            return False
        r0, c0, r1, c1 = self._move_selection
        row, col = cell
        return r0 <= row <= r1 and c0 <= col <= c1

    def start_move_tool(self, cell: tuple[int, int]) -> None:
        if self.point_in_move_selection(cell):
            self._move_mode = "moving"
            self._move_start_cell = cell
            self._move_delta = (0, 0)
        else:
            self._move_mode = "selecting"
            self._move_start_cell = cell
            self._move_selection = None
            self._move_delta = (0, 0)
            self.delete_preview()

    def drag_move_tool(self, event) -> None:
        cell = self.canvas_to_cell(event)
        if cell is None or self._move_start_cell is None:
            return
        if self._move_mode == "selecting":
            self.draw_rectangle_preview(self._move_start_cell, cell)
        elif self._move_mode == "moving":
            sr, sc = self._move_start_cell
            self._move_delta = (cell[0] - sr, cell[1] - sc)
            self.redraw()

    def release_move_tool(self, event) -> None:
        cell = self.canvas_to_cell(event)
        if cell is None or self._move_start_cell is None:
            self._move_mode = None
            return
        if self._move_mode == "selecting":
            r0, c0 = self._move_start_cell
            r1, c1 = cell
            self._move_selection = (min(r0, r1), min(c0, c1), max(r0, r1), max(c0, c1))
            self._move_mode = None
            self.delete_preview()
            self.redraw()
            self.status.set("已框选区域；从选区内拖动即可移动。")
        elif self._move_mode == "moving":
            dr, dc = self._move_delta
            self._move_mode = None
            self._move_start_cell = None
            if dr != 0 or dc != 0:
                self.apply_move_selection(dr, dc)
            else:
                self.redraw()

    def apply_move_selection(self, dr: int, dc: int) -> None:
        if self._move_selection is None or not self.ensure_project():
            return
        self.push_undo()
        r0, c0, r1, c1 = self._move_selection
        src_base = self.base_layer[r0 : r1 + 1, c0 : c1 + 1].copy()
        src_attrs = {key: arr[r0 : r1 + 1, c0 : c1 + 1].copy() for key, arr in self.attribute_layers.items()}
        self.base_layer[r0 : r1 + 1, c0 : c1 + 1] = BASE_KEY_TO_CODE["walkable_area"]
        for arr in self.attribute_layers.values():
            arr[r0 : r1 + 1, c0 : c1 + 1] = False

        nr0, nc0 = r0 + dr, c0 + dc
        nr1, nc1 = r1 + dr, c1 + dc
        dst_r0 = max(0, nr0)
        dst_c0 = max(0, nc0)
        dst_r1 = min(self.grid_height.get() - 1, nr1)
        dst_c1 = min(self.grid_width.get() - 1, nc1)
        if dst_r0 <= dst_r1 and dst_c0 <= dst_c1:
            src_r0 = dst_r0 - nr0
            src_c0 = dst_c0 - nc0
            src_r1 = src_r0 + (dst_r1 - dst_r0)
            src_c1 = src_c0 + (dst_c1 - dst_c0)
            self.base_layer[dst_r0 : dst_r1 + 1, dst_c0 : dst_c1 + 1] = src_base[src_r0 : src_r1 + 1, src_c0 : src_c1 + 1]
            for key, arr in self.attribute_layers.items():
                arr[dst_r0 : dst_r1 + 1, dst_c0 : dst_c1 + 1] = src_attrs[key][src_r0 : src_r1 + 1, src_c0 : src_c1 + 1]
            self._move_selection = (dst_r0, dst_c0, dst_r1, dst_c1)
        self._move_delta = (0, 0)
        self.result = None
        self.redraw()
        self.status.set(f"已移动选区：行 {dr:+d}，列 {dc:+d}。")

    def delete_preview(self) -> None:
        if self._preview_id is not None:
            self.canvas.delete(self._preview_id)
            self._preview_id = None

    def add_polygon_point(self, cell: tuple[int, int]) -> None:
        self._polygon_points.append(cell)
        zoom = self.zoom.get()
        row, col = cell
        x = (col + 0.5) * zoom
        y = (row + 0.5) * zoom
        self._polygon_items.append(self.canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#ff0000", outline=""))
        if len(self._polygon_points) > 1:
            prev_row, prev_col = self._polygon_points[-2]
            px = (prev_col + 0.5) * zoom
            py = (prev_row + 0.5) * zoom
            self._polygon_items.append(self.canvas.create_line(px, py, x, y, fill="#ff0000", width=2))
        self.status.set(f"多边形已记录 {len(self._polygon_points)} 个点；右键完成。")

    def finish_polygon(self, event=None) -> None:
        if self.tool.get() != "polygon" or len(self._polygon_points) < 3 or not self.ensure_project():
            return
        mask = polygon_cells(self.grid_height.get(), self.grid_width.get(), self._polygon_points)
        count = int(mask.sum())
        self.apply_mask(mask, "多边形")
        self.cancel_polygon()
        self.status.set(f"已用多边形更新 {count} 个栅格。")

    def cancel_polygon(self) -> None:
        for item in self._polygon_items:
            self.canvas.delete(item)
        self._polygon_items = []
        self._polygon_points = []
        self.delete_preview()

    def apply_precise_rectangle(self) -> None:
        if not self.ensure_project():
            return
        mask = rotated_rectangle_cells(
            self.grid_height.get(),
            self.grid_width.get(),
            self.rect_center_row.get(),
            self.rect_center_col.get(),
            self.rect_h.get(),
            self.rect_w.get(),
            self.rect_angle.get(),
        )
        self.apply_mask(mask, "旋转矩形")

    def apply_mask(self, mask: np.ndarray, source: str, record_undo: bool = True) -> None:
        if not self.ensure_project():
            return
        if not mask.any():
            self.status.set(f"{source}没有命中任何栅格。")
            return
        if record_undo:
            self.push_undo()
        apply_paint_to_layer(
            self.base_layer,
            self.attribute_layers,
            mask,
            self.target_type.get(),
            self.active_key,
            self.erase,
        )
        self.result = None
        self.redraw()
        self.status.set(f"{source}已更新 {int(mask.sum())} 个栅格。")

    def clear_current_layer(self) -> None:
        if not self.ensure_project():
            return
        if not messagebox.askyesno("确认清空", "确定要清空当前选中的图层/类别吗？"):
            return
        self.push_undo()
        clear_layer(self.base_layer, self.attribute_layers, self.target_type.get(), self.active_key)
        self.result = None
        self.redraw()

    def apply_scenario_to_params(self) -> None:
        self.save_params_from_ui(show_message=False)
        self.params = apply_scenario(self.params, self.scenario_name.get())
        self.sync_param_vars()
        messagebox.showinfo("参数", "已应用权重情景。")

    def sync_param_vars(self) -> None:
        for key, var in self.param_vars.items():
            if key in self.params:
                var.set(self.params[key])

    def save_params_from_ui(self, show_message: bool = True) -> None:
        for key, var in self.param_vars.items():
            self.params[key] = bool(var.get()) if isinstance(var, BooleanVar) else float(var.get())
        if show_message:
            messagebox.showinfo("参数", "参数已保存。")

    def run_calculation(self) -> None:
        if not self.ensure_project():
            return
        self.save_params_from_ui(show_message=False)
        self.result_text.delete("1.0", END)
        self.result_text.insert(END, "正在计算，请稍候...\n")
        self.status.set("正在计算适宜性...")
        threading.Thread(target=self._calculation_worker, daemon=True).start()

    def _calculation_worker(self) -> None:
        try:
            result = calculate_suitability(
                self.base_layer,
                self.attribute_layers,
                self.params,
                self.cell_size.get(),
                top_n=self.top_n.get(),
            )
        except Exception as exc:
            self.root.after(0, lambda: messagebox.showerror("计算失败", str(exc)))
            return
        self.root.after(0, lambda: self.show_calculation_result(result))

    def show_calculation_result(self, result) -> None:
        self.result = result
        table = result.candidate_table
        self._result_rows = table.to_dict("records") if not table.empty else []
        self._candidate_options = {}
        self.candidate_zones = self.compute_candidate_zones(min_score=self.candidate_zone_min_score())
        labels = []
        for idx, record in enumerate(self._result_rows):
            label = f"第{int(record['排序'])}名  行{int(record['行'])} 列{int(record['列'])}  总分{float(record['总分']):.2f}"
            labels.append(label)
            self._candidate_options[label] = idx
        self.candidate_combo.configure(values=labels)
        if labels:
            self.selected_candidate.set(labels[0])
            self.show_candidates.set(False)
        self.show_candidate_zones.set(True)
        self.show_heatmap.set(True)
        self.result_text.delete("1.0", END)
        valid_count = int(np.isfinite(result.final_score).sum())
        self.result_text.insert(END, f"通过硬约束的候选格：{valid_count}\n")
        if table.empty:
            self.result_text.insert(END, "没有候选点通过硬约束。\n")
        else:
            self.result_text.insert(END, table.to_string(index=False))
        self.redraw()
        self.status.set("适宜性计算完成。")

    def export_image_size(self) -> tuple[int, int]:
        return max(1, self.grid_width.get() * 4), max(1, self.grid_height.get() * 4)

    def render_grayscale_base_export(self, width: int, height: int) -> Image.Image:
        gray_values = {
            "unknown": 245,
            "walkable_area": 235,
            "building": 62,
            "permeable_building": 112,
            "vehicle_road_walkable": 165,
            "vehicle_road_unwalkable": 88,
            "green_area_unwalkable": 205,
            "not_recommended": 188,
        }
        rgba = np.zeros((*self.base_layer.shape, 4), dtype=np.uint8)
        for key, gray in gray_values.items():
            code = BASE_KEY_TO_CODE.get(key)
            if code is None:
                continue
            rgba[self.base_layer == code] = (gray, gray, gray, 255)
        return Image.fromarray(rgba, "RGBA").resize((width, height), Image.Resampling.NEAREST)

    def render_color_base_export(self, width: int, height: int) -> Image.Image:
        rgba = np.zeros((*self.base_layer.shape, 4), dtype=np.uint8)
        for key in BASE_CATEGORIES:
            code = BASE_KEY_TO_CODE.get(key)
            if code is None:
                continue
            color = self.color_config["base"].get(key, BASE_CATEGORIES[key]["color"])
            r, g, b = hex_to_rgb(color)
            rgba[self.base_layer == code] = (r, g, b, 255)
        return Image.fromarray(rgba, "RGBA").resize((width, height), Image.Resampling.NEAREST)

    def render_attribute_export(self, attr_key: str, width: int, height: int) -> Image.Image:
        image = self.render_grayscale_base_export(width, height)
        mask = self.attribute_layers[attr_key]
        if mask.any():
            attr_mask = Image.fromarray((mask.astype(np.uint8) * 255), "L").resize((width, height), Image.Resampling.NEAREST)
            color = self.color_config["attribute"].get(attr_key, ATTRIBUTE_LAYERS[attr_key]["color"])
            r, g, b = hex_to_rgb(color)
            overlay = Image.new("RGBA", (width, height), (r, g, b, 215))
            image.alpha_composite(Image.composite(overlay, Image.new("RGBA", (width, height), (0, 0, 0, 0)), attr_mask))
        return image

    def content_crop_box(self, image: Image.Image, padding_cells: int = 5) -> tuple[int, int, int, int] | None:
        if not self.crop_exports.get() or self.base_layer is None or self.attribute_layers is None:
            return None
        content = self.base_layer != BASE_KEY_TO_CODE["walkable_area"]
        for arr in self.attribute_layers.values():
            content |= arr
        if self.result is not None and self.candidate_zones:
            for zone in self.candidate_zones:
                content |= zone["mask"]
        if not content.any():
            return None
        rows, cols = np.nonzero(content)
        r0 = max(0, int(rows.min()) - padding_cells)
        r1 = min(self.grid_height.get() - 1, int(rows.max()) + padding_cells)
        c0 = max(0, int(cols.min()) - padding_cells)
        c1 = min(self.grid_width.get() - 1, int(cols.max()) + padding_cells)
        x0 = int(c0 * image.width / max(1, self.grid_width.get()))
        x1 = int((c1 + 1) * image.width / max(1, self.grid_width.get()))
        y0 = int(r0 * image.height / max(1, self.grid_height.get()))
        y1 = int((r1 + 1) * image.height / max(1, self.grid_height.get()))
        return x0, y0, x1, y1

    def save_export_image(self, image: Image.Image, path: str) -> None:
        box = self.content_crop_box(image)
        if box is not None:
            image = image.crop(box)
        image.save(path)

    def export_heatmap(self) -> None:
        if self.result is None:
            messagebox.showwarning("导出", "请先运行适宜性计算。")
            return
        path = filedialog.asksaveasfilename(title="导出热力图 PNG", defaultextension=".png", initialdir=EXPORT_DIR)
        if not path:
            return
        width, height = self.export_image_size()
        image = self.render_canvas_image(
            width,
            height,
            include_results=True,
            force_heatmap=True,
            force_candidate_zones=False,
            force_candidates=False,
            force_analysis=False,
            include_grid=False,
            include_decorations=False,
            heatmap_opacity_override=1.0,
        )
        self.save_export_image(image, path)
        self.status.set(f"热力图已导出：{path}")

    def export_candidate_map(self) -> None:
        if self.result is None:
            messagebox.showwarning("导出", "请先运行适宜性计算。")
            return
        path = filedialog.asksaveasfilename(title="导出候选点图 PNG", defaultextension=".png", initialdir=EXPORT_DIR)
        if not path:
            return
        image = self.render_canvas_image(
            *self.export_image_size(),
            include_results=True,
            force_heatmap=True,
            force_candidate_zones=False,
            force_candidates=True,
            force_analysis=False,
            include_grid=False,
            include_decorations=False,
            heatmap_opacity_override=1.0,
        )
        self.save_export_image(image, path)
        self.status.set(f"候选点图已导出：{path}")

    def export_candidate_zone_map(self) -> None:
        if self.result is None:
            messagebox.showwarning("导出", "请先运行适宜性计算。")
            return
        path = filedialog.asksaveasfilename(title="导出候选区图 PNG", defaultextension=".png", initialdir=EXPORT_DIR)
        if not path:
            return
        image = self.render_canvas_image(
            *self.export_image_size(),
            include_results=True,
            force_heatmap=True,
            force_candidate_zones=True,
            force_candidates=False,
            force_analysis=False,
            include_grid=False,
            include_decorations=False,
            heatmap_opacity_override=1.0,
        )
        self.save_export_image(image, path)
        self.status.set(f"候选区图已导出：{path}")

    def export_selected_analysis_map(self) -> None:
        if self.result is None:
            messagebox.showwarning("导出", "请先运行适宜性计算。")
            return
        path = filedialog.asksaveasfilename(title="导出选中点分析图 PNG", defaultextension=".png", initialdir=EXPORT_DIR)
        if not path:
            return
        image = self.render_canvas_image(
            *self.export_image_size(),
            include_results=True,
            force_heatmap=True,
            force_candidate_zones=True,
            force_candidates=True,
            force_analysis=True,
            include_grid=False,
            include_decorations=False,
            heatmap_opacity_override=1.0,
        )
        self.save_export_image(image, path)
        self.status.set(f"选中点分析图已导出：{path}")

    def export_all_maps(self) -> None:
        if self.result is None:
            messagebox.showwarning("导出", "请先运行适宜性计算。")
            return
        folder = filedialog.askdirectory(title="选择一键导出文件夹", initialdir=EXPORT_DIR)
        if not folder:
            return
        output_dir = Path(folder)
        output_dir.mkdir(parents=True, exist_ok=True)

        self.candidate_zones = self.compute_candidate_zones(min_score=self.candidate_zone_min_score())
        width, height = self.export_image_size()
        self.save_export_image(self.render_color_base_export(width, height), str(output_dir / "00_基底空间类型彩图.png"))
        self.save_export_image(self.render_grayscale_base_export(width, height), str(output_dir / "01_基底空间类型灰度图.png"))
        attribute_files = {
            "residential_entrance": "02_属性_住宅出入口.png",
            "window_sensitive": "03_属性_窗面敏感区.png",
            "tree_canopy": "04_属性_树木树冠.png",
            "no_fly_or_high_risk": "05_属性_禁飞高风险区.png",
            "integration_redevelopment": "06_属性_可整合改造建筑设施.png",
        }
        for attr_key, filename in attribute_files.items():
            self.save_export_image(self.render_attribute_export(attr_key, width, height), str(output_dir / filename))

        heatmap_files = {
            "final": "07_总适宜性热力图.png",
            "accessibility": "08_取餐便利性热力图.png",
            "low_disturbance": "09_低扰民性热力图.png",
            "physical_feasibility": "10_空间可实施性热力图.png",
            "facility_integration": "11_协同整合性热力图.png",
            "low_renovation_cost": "12_低改造成本热力图.png",
        }
        for key, filename in heatmap_files.items():
            image = self.render_canvas_image(
                width,
                height,
                include_results=True,
                force_heatmap=True,
                force_candidate_zones=False,
                force_candidates=False,
                force_analysis=False,
                include_grid=False,
                include_decorations=False,
                score_override=self.score_array_for_key(key),
                heatmap_opacity_override=1.0,
            )
            self.save_export_image(image, str(output_dir / filename))

        zone_image = self.render_canvas_image(
            width,
            height,
            include_results=True,
            force_heatmap=True,
            force_candidate_zones=True,
            force_candidates=False,
            force_analysis=False,
            include_grid=False,
            include_decorations=False,
            score_override=self.result.final_score,
            heatmap_opacity_override=1.0,
        )
        self.save_export_image(zone_image, str(output_dir / "13_候选区范围图.png"))
        self.export_candidate_zone_bar_chart(output_dir / "14_候选区分项均分柱状图.png")
        self.status.set(f"全部适宜性图已导出：{output_dir}")

    def export_candidate_zone_bar_chart(self, path: Path) -> None:
        configure_matplotlib_chinese_font()
        metric_keys = [
            "accessibility",
            "low_disturbance",
            "physical_feasibility",
            "facility_integration",
            "low_renovation_cost",
        ]
        metric_labels = ["取餐便利", "低扰民", "实施性", "协同整合", "低改造成本"]
        fig, ax = plt.subplots(figsize=(9.5, 5.6), dpi=160)
        fig.patch.set_facecolor("#FFFFFF")
        ax.set_facecolor("#FAFAF7")

        if not self.candidate_zones:
            ax.text(0.5, 0.5, "暂无候选区", ha="center", va="center", fontsize=18, color="#555555", transform=ax.transAxes)
            ax.set_axis_off()
        else:
            x = np.arange(len(metric_keys), dtype=float)
            zone_count = len(self.candidate_zones)
            bar_w = min(0.16, 0.72 / max(zone_count, 1))
            palette = ["#2E7D32", "#1976D2", "#F57C00", "#7B1FA2", "#00897B", "#C2185B", "#5D4037"]
            for idx, zone in enumerate(self.candidate_zones):
                mask = zone.get("member_mask", zone["mask"])
                values = []
                for key in metric_keys:
                    arr = self.result.score_maps[key]
                    data = arr[mask & np.isfinite(arr)]
                    values.append(float(np.nanmean(data)) if data.size else np.nan)
                offset = (idx - (zone_count - 1) / 2.0) * bar_w
                ax.bar(
                    x + offset,
                    values,
                    width=bar_w * 0.92,
                    label=f"S{idx + 1}: {zone['mean_score']:.2f}",
                    color=palette[idx % len(palette)],
                    edgecolor="white",
                    linewidth=0.8,
                    alpha=0.92,
                )
            ax.set_ylim(1, 5)
            ax.set_yticks([1, 2, 3, 4, 5])
            ax.set_ylabel("分值")
            ax.set_xticks(x)
            ax.set_xticklabels(metric_labels)
            ax.grid(axis="y", color="#D8D8D8", linewidth=0.8, alpha=0.7)
            ax.set_axisbelow(True)
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_color("#BBBBBB")
            ax.spines["bottom"].set_color("#BBBBBB")
            ax.legend(frameon=False, ncol=min(3, zone_count), loc="upper center", bbox_to_anchor=(0.5, 1.13))
            ax.set_title("候选区分项适宜性均分", fontsize=15, pad=28)

        fig.tight_layout()
        fig.savefig(path, bbox_inches="tight")
        plt.close(fig)

    def on_mouse_wheel(self, event) -> None:
        if self.background_adjust_mode.get() and self.active_tab_text() == "项目":
            factor = 1.05 if event.delta > 0 else 0.95
            transform = dict(self.background_transform)
            transform["scale"] = max(0.1, min(5.0, transform["scale"] * factor))
            self.background_transform = normalize_background_transform(transform)
            self.sync_background_vars()
            self.redraw()
            return
        factor = 1.1 if event.delta > 0 else 0.9
        old_zoom = max(1.0, float(self.zoom.get()))
        canvas_x = self.canvas.canvasx(event.x)
        canvas_y = self.canvas.canvasy(event.y)
        rel_x = canvas_x / old_zoom
        rel_y = canvas_y / old_zoom
        self.zoom.set(min(30.0, max(1.0, old_zoom * factor)))
        self.redraw()
        new_zoom = max(1.0, float(self.zoom.get()))
        new_x = rel_x * new_zoom - event.x
        new_y = rel_y * new_zoom - event.y
        bbox = self.canvas.bbox("all")
        if bbox:
            width = max(1, bbox[2] - bbox[0])
            height = max(1, bbox[3] - bbox[1])
            self.canvas.xview_moveto(max(0.0, min(1.0, new_x / width)))
            self.canvas.yview_moveto(max(0.0, min(1.0, new_y / height)))

    def on_middle_press(self, event) -> None:
        self._middle_dragging = True
        self.canvas.scan_mark(event.x, event.y)

    def on_middle_drag(self, event) -> None:
        if self._middle_dragging:
            self.canvas.scan_dragto(event.x, event.y, gain=1)

    def on_middle_release(self, event) -> None:
        self._middle_dragging = False

    def cancel_polygon_event(self, event=None) -> None:
        if self._polygon_points:
            self.cancel_polygon()
            self.status.set("已取消当前多边形。")

    def ensure_project(self) -> bool:
        if self.base_layer is None or self.attribute_layers is None:
            messagebox.showwarning("项目", "请先新建栅格项目。")
            return False
        return True


def main() -> None:
    root = Tk()
    DroneSiteGui(root)
    root.mainloop()


if __name__ == "__main__":
    main()
