@echo off
rem 一键打包：生成单文件 exe 并复制到仓库根目录
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 未找到 python，请先安装 Python 3.10+ 并加入 PATH
    pause & exit /b 1
)

python -m pip install -r requirements.txt
if errorlevel 1 ( echo [错误] 依赖安装失败 & pause & exit /b 1 )

python -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name "电缸设计计算" ^
    --icon "assets\icon.ico" ^
    --add-data "app\data;app\data" ^
    --add-data "assets;assets" ^
    main.py
if errorlevel 1 ( echo [错误] 打包失败 & pause & exit /b 1 )

copy /y "dist\电缸设计计算.exe" "电缸设计计算.exe" >nul
echo.
echo [完成] exe 已生成：%~dp0电缸设计计算.exe
pause