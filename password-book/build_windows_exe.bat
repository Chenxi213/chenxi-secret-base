@echo off
chcp 65001 >nul
setlocal

title 打包本地密码本 Windows EXE
echo.
echo ========================================
echo   本地密码本 - Windows EXE 打包工具
echo ========================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo 未找到 Python。
  echo 请先安装 Python 3，并在安装时勾选 “Add Python to PATH”。
  echo 下载地址：https://www.python.org/downloads/windows/
  echo.
  pause
  exit /b 1
)

echo 正在安装打包所需组件，请稍等...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo 依赖安装失败。请检查网络，或用管理员身份重新运行本文件。
  pause
  exit /b 1
)

echo.
echo 正在生成 Windows 可执行文件...
python -m PyInstaller ^
  --onefile ^
  --windowed ^
  --name "本地密码本" ^
  --clean ^
  password_book.py

if errorlevel 1 (
  echo.
  echo 打包失败。
  pause
  exit /b 1
)

echo.
echo ========================================
echo 打包完成！
echo 生成位置：dist\本地密码本.exe
echo.
echo 你可以把 dist\本地密码本.exe 复制到桌面使用。
echo 数据文件 vault.dat 会保存在 exe 所在文件夹旁边。
echo 请不要删除 vault.dat，否则保存的密码本数据会丢失。
echo ========================================
echo.
pause
