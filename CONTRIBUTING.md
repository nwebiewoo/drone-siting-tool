# Contributing

This project is a course-level prototype. Contributions should keep the tool simple, readable, and easy to run on a Windows computer.

## Development Setup

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements_gui.txt
python app_gui.py
```

## Before Submitting Changes

Run a syntax check:

```bash
python -m py_compile app_gui.py modules\annotation.py modules\grid.py modules\parameters.py modules\scoring.py modules\visualization.py
```

If you change packaging behavior, test:

```bash
build_exe.bat
```

## Style Notes

- Keep all visible UI text in Chinese.
- Keep the GUI usable for people who do not know Python.
- Avoid adding heavy GIS dependencies unless they are necessary.
- Put generated files in `exports/` or `data/`; these folders are not committed.
- Keep scoring parameters in `modules/parameters.py` instead of hard-coding them in the GUI.
