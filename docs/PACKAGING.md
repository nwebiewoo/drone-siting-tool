# Windows EXE 打包说明

本项目可以用 PyInstaller 打包成 Windows 上可双击运行的桌面程序。

## 推荐方式

在项目根目录双击：

```text
build_exe.bat
```

脚本会自动完成以下步骤：

1. 如果没有 `venv`，自动创建虚拟环境。
2. 安装 GUI 版依赖。
3. 安装 PyInstaller。
4. 使用 PyInstaller 生成文件夹版 exe。

打包完成后会生成：

```text
dist/DroneSitingTool/
```

把整个 `DroneSitingTool` 文件夹压缩发给使用者即可。

使用者解压后双击：

```text
DroneSitingTool.exe
```

## 为什么使用文件夹版，而不是单文件版

本工具依赖 NumPy、SciPy、Matplotlib 和 Pillow。单文件版 exe 首次启动慢，也更容易遇到缺少动态库的问题。文件夹版虽然文件多一些，但更稳定，适合发给不会使用 Python 的同学。

## 手动打包命令

如果不使用批处理脚本，也可以手动执行：

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements_gui.txt pyinstaller
python -m PyInstaller --noconfirm --clean --windowed --onedir --collect-all matplotlib --collect-all scipy --name DroneSitingTool app_gui.py
```

## 打包后目录

```text
dist/
  DroneSitingTool/
    DroneSitingTool.exe
    data/
    exports/
    ...
```

程序运行时会在 exe 所在目录旁边创建或使用：

- `data/`：默认项目数据目录。
- `exports/`：默认导出图片目录。

## 常见问题

### Windows 提示“已保护你的电脑”

这是因为 exe 没有代码签名。点击“更多信息”，再点击“仍要运行”即可。

### 同学双击 exe 没反应

请确认同学收到的是整个 `DroneSitingTool` 文件夹，而不是单独一个 exe。

### 打包时下载依赖失败

通常是网络问题。可以换网络后重新双击 `build_exe.bat`。

### 打包后程序很大

这是正常的。SciPy 和 Matplotlib 会带入较多运行文件。对于课程作业原型，优先保证可运行性。
