# -*- coding: utf-8 -*-
"""电缸设计计算软件入口。

开发运行：python main.py
打包：build.bat（PyInstaller 单文件 exe）
"""
import os
import sys


def main():
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QIcon
    from app.ui.style import QSS
    from app.ui.home import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("电缸设计计算")
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)

    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    icon_path = os.path.join(base, "assets", "icon.png")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    win = MainWindow()
    win.setMinimumSize(1024, 680)
    win.show()
    # 窗口自适应屏幕并居中，避免顶栏按钮被挤出屏幕外
    from PySide6.QtGui import QGuiApplication
    avail = QGuiApplication.primaryScreen().availableGeometry()
    w = min(1280, avail.width() - 60)
    h = min(880, avail.height() - 60)
    win.resize(w, h)
    win.layout().activate()
    aw, ah = win.width(), win.height()
    if aw >= avail.width() - 8 or ah >= avail.height() - 8:
        win.showMaximized()
    else:
        win.move(avail.x() + (avail.width() - aw) // 2,
                 avail.y() + (avail.height() - ah) // 2)
    # 支持命令行直接打开项目：电缸设计计算.exe 项目.json
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        try:
            from app.core.project import Project
            win.open_project(Project.load(sys.argv[1]))
        except Exception:
            pass
    sys.exit(app.exec())


if __name__ == "__main__":
    main()