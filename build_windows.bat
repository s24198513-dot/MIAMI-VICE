@echo off
cd /d "%~dp0"
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean --onedir --windowed --name MIAMI_VICE --collect-all ursina --collect-all panda3d --hidden-import PIL.Image --hidden-import PIL.ImageDraw --hidden-import PIL.ImageChops miami_vice_v7.py
echo.
if exist "dist\MIAMI_VICE\MIAMI_VICE.exe" (
  echo Build finished: dist\MIAMI_VICE\MIAMI_VICE.exe
) else (
  echo Build failed. Read the error messages above.
)
pause
