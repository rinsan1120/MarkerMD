@echo off
chcp 65001 > nul
setlocal
cd /d %~dp0

rem 配布用 EXE をローカルでビルドする（通常は GitHub Actions を使う）。
rem 前提： Python 3.12 が PATH にあること。

echo ビルド用依存をインストールします...
python -m pip install PySide6 pypdf PyInstaller
if %ERRORLEVEL% neq 0 goto :error

if not exist portable-python\python.exe (
  echo ポータブル Python 3.12.10 を取得します...
  powershell -NoProfile -Command "Invoke-WebRequest 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip' -OutFile pyembed.zip; Expand-Archive pyembed.zip -DestinationPath portable-python; Invoke-WebRequest 'https://bootstrap.pypa.io/get-pip.py' -OutFile portable-python/get-pip.py"
  if %ERRORLEVEL% neq 0 goto :error
  > portable-python\python312._pth echo python312.zip
  >> portable-python\python312._pth echo .
  >> portable-python\python312._pth echo Lib
  >> portable-python\python312._pth echo Lib\site-packages
  >> portable-python\python312._pth echo import site
  portable-python\python.exe portable-python\get-pip.py --no-warn-script-location
  if %ERRORLEVEL% neq 0 goto :error
  del portable-python\get-pip.py
  del pyembed.zip
)

echo PyInstaller でビルドします...
python -m PyInstaller --noconfirm --windowed --name MarkerMD main.py
if %ERRORLEVEL% neq 0 goto :error

echo 同梱 Python を配置します...
xcopy /E /I /Y portable-python dist\MarkerMD\python > nul

echo.
echo 完成： dist\MarkerMD\ （このフォルダごと zip にして配布）
pause
endlocal
exit /b 0

:error
echo [エラー] ビルドに失敗しました。
pause
endlocal
exit /b 1
