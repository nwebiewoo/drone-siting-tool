from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


OUT = Path("exports")
OUT.mkdir(exist_ok=True)
TARGET = OUT / "无人机配送选址评估工具_给同学的使用说明.docx"


def set_run_font(run, size: float | None = None, bold: bool | None = None, color=None) -> None:
    run.font.name = "Arial"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = RGBColor(*color)


def style_doc(doc: Document) -> None:
    section = doc.sections[0]
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(0.75)
    section.left_margin = Inches(0.8)
    section.right_margin = Inches(0.8)
    normal = doc.styles["Normal"]
    normal.font.name = "Arial"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(10.5)
    for name, size, color in [
        ("Heading 1", 16, (31, 78, 121)),
        ("Heading 2", 12.5, (31, 78, 121)),
    ]:
        style = doc.styles[name]
        style.font.name = "Arial"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor(*color)


def add_p(doc: Document, text: str, style: str | None = None):
    p = doc.add_paragraph(style=style)
    run = p.add_run(text)
    set_run_font(run)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.12
    return p


def add_bullet(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="List Bullet")
    run = p.add_run(text)
    set_run_font(run)
    p.paragraph_format.space_after = Pt(2)


def add_number(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="List Number")
    run = p.add_run(text)
    set_run_font(run)
    p.paragraph_format.space_after = Pt(2)


def add_note(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Inches(0.12)
    p.paragraph_format.right_indent = Inches(0.12)
    run = p.add_run(text)
    set_run_font(run, size=10, color=(80, 80, 80))
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(6)
    p_pr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), "F2F6FA")
    p_pr.append(shd)


doc = Document()
style_doc(doc)

title = add_p(doc, "无人机配送选址评估工具使用说明", "Heading 1")
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
add_note(doc, "这份说明写给第一次使用这个工具的同学。只要会打开软件、导入图片、用鼠标画范围，就可以完成基本操作。")

add_p(doc, "1. 打开程序", "Heading 2")
add_number(doc, "解压收到的 zip 文件。")
add_number(doc, "打开“DroneSitingTool”文件夹。")
add_number(doc, "双击“DroneSitingTool.exe”。")
add_number(doc, "如果 Windows 弹出安全提醒，点“更多信息”，再点“仍要运行”。")
add_note(doc, "注意：不要把 exe 单独拿出来运行。整个文件夹里的文件都要放在一起。")

add_p(doc, "2. 新建项目和导入底图", "Heading 2")
add_number(doc, "打开后，先看左侧“项目”页面。")
add_number(doc, "设置栅格宽度和高度，例如 400 x 400。")
add_number(doc, "设置格子大小，例如 1 米/格，或者 0.5 米/格。")
add_number(doc, "点击“新建/重置项目”。")
add_number(doc, "点击“上传底图”，选择社区底图图片。")
add_number(doc, "如果底图位置不合适，勾选“开启底图调整模式”。")
add_bullet(doc, "鼠标滚轮：缩放底图。")
add_bullet(doc, "鼠标拖动：移动底图。")
add_bullet(doc, "拖四个角点：等比例缩放底图。")
add_bullet(doc, "输入旋转角度后，点击“应用底图变换”。")
add_note(doc, "底图只是参考图。真正参与计算的是后面画出来的栅格标注。")

add_p(doc, "3. 画基底空间类型", "Heading 2")
add_p(doc, "先画基底空间类型。每个格子只能有一种基底类型。")
add_number(doc, "点左侧“标注”页面。")
add_number(doc, "在“基底空间类型”里选择要画的类型。")
add_number(doc, "点击“切换到基底绘制”。")
add_number(doc, "选择单格、圆形笔刷、矩形、多边形或移动范围工具来画。")
add_bullet(doc, "可步行区域：普通可以走人的地方，默认大部分区域都是这个。")
add_bullet(doc, "建筑：普通建筑，一般不能布置设施。")
add_bullet(doc, "可穿行建筑：例如底层架空，可以走人，但仍然算建筑。")
add_bullet(doc, "可步行车行道路：人可以借道走，但不适合放设施。")
add_bullet(doc, "不可步行车行道路：人不能走，也不适合放设施。")
add_bullet(doc, "不可步行绿地：可以被计算为可改造空间，但有改造代价。")
add_bullet(doc, "不建议使用区域：例如停车、操场等，不是首选，但可以作为低优先级候选。")

add_p(doc, "4. 画属性图层", "Heading 2")
add_p(doc, "属性图层可以叠加。一个格子可以同时有多个属性。")
add_number(doc, "仍然在“标注”页面。")
add_number(doc, "在“属性叠加图层”里选择属性。")
add_number(doc, "点击“切换到属性绘制”。")
add_number(doc, "用单格、圆形笔刷、矩形或多边形工具画范围。")
add_bullet(doc, "住宅出入口：居民从哪里出发去取餐。")
add_bullet(doc, "窗面/敏感区：住宅窗户或敏感立面，需要尽量远离。")
add_bullet(doc, "树木/树冠：表示有树或树冠覆盖。")
add_bullet(doc, "禁飞/高风险区：不适合进入候选。")
add_bullet(doc, "可整合改造的建筑或设施：例如门岗、驿站、服务点、可改造建筑。这个很重要，标了以后，即使它本来是建筑，也可以进入候选计算。")

add_p(doc, "5. 常用鼠标和键盘操作", "Heading 2")
add_bullet(doc, "鼠标中键拖动：移动画布。")
add_bullet(doc, "鼠标滚轮：缩放画布。")
add_bullet(doc, "Ctrl + Z：撤回。")
add_bullet(doc, "Ctrl + Y：重做。")
add_bullet(doc, "Esc：取消正在画的多边形。")

add_p(doc, "6. 查看图层和改颜色", "Heading 2")
add_number(doc, "点左侧“图层”页面。")
add_number(doc, "可以打开或关闭不同图层。")
add_number(doc, "可以修改每种基底和属性的颜色。")
add_number(doc, "颜色改乱了，可以点“恢复默认配色”。")

add_p(doc, "7. 运行计算", "Heading 2")
add_number(doc, "点左侧“计算导出”页面。")
add_number(doc, "点击“运行适宜性计算”。")
add_number(doc, "计算完成后，右侧会显示热力图和候选区。")
add_number(doc, "如果候选区太大，可以把“候选区最低总分”调高，例如 4.6，再点“更新候选区”。")

add_p(doc, "8. 一键导出所有图", "Heading 2")
add_number(doc, "在“计算导出”页面，点击“一键导出全部适宜性图”。")
add_number(doc, "选择一个保存文件夹。")
add_number(doc, "程序会自动导出基底图、属性图、热力图、候选区图和柱状图。")
add_bullet(doc, "00：彩色基底空间类型图。")
add_bullet(doc, "01：灰度基底空间类型图。")
add_bullet(doc, "02-06：各个属性图。")
add_bullet(doc, "07-12：总适宜性和五个单项适宜性热力图。")
add_bullet(doc, "13：候选区范围图。")
add_bullet(doc, "14：候选区分项均分柱状图。")

add_p(doc, "9. 保存和读取项目", "Heading 2")
add_number(doc, "没画完时，点击左上角“保存项目”。")
add_number(doc, "下次打开程序后，点击“读取项目”。")
add_number(doc, "项目文件会保存底图、标注、颜色、底图位置和透明度。")

add_p(doc, "10. 这个工具不能做什么", "Heading 2")
add_p(doc, "这个工具只是课程作业里的选址评估原型。它不能代替真实 GIS，不能判断真实空域审批，不能模拟真实无人机飞行，也不能做精确噪声传播计算。它主要用来帮助比较：社区里哪些区域更适合放无人机外卖取餐柜或固定接收点。")

doc.save(TARGET)
print(TARGET.resolve())
