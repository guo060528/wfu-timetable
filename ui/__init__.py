"""PySide6 界面层。

模块划分：
- layout.py       不依赖 Qt 的纯布局计算（周几 × 节次 → 矩形、并排、时间线）
- theme.py        亮/暗主题变量、课程调色板、QSS
- widgets.py      自绘按钮、拖动区、应用小图标
- grid.py         自绘课表网格
- main_window.py  无边框主窗口、横幅、变动抽屉
- today_popup.py  托盘左键的今日课程浮窗
- changes_drawer.py 右侧滑入的变动记录
- settings.py     设置对话框
- tray.py         系统托盘与右键菜单
- demo.py         mock / 真实数据预览与 gallery 截图
"""
