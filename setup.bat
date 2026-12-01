@echo off
chcp 65001 > nul
setlocal
cd /d %~dp0

echo ============================================
echo  MarkerMD セットアップ
echo  仮想環境 .venv を作り、PySide6 と marker-pdf を入れます。
echo  PyTorch 等で数GBダウンロードします。時間がかかります。
echo ============================================
echo.

where py > nul 2>&1
if %ERRORLEVEL%==0 (
  py -3.12 --version > nul 2>&1
  if %ERRORLEVEL%==0 (
    set PYCMD=py -3.12
    goto :create
  )
  py -3 --version > nul 2>&1
  if %ERRORLEVEL%==0 (
    set PYCMD=py -3
    goto :create
  )
)
where python > nul 2>&1
if %ERRORLEVEL%==0 (
  set PYCMD=python
  goto :create
)
echo [エラー] Python が見つかりません。
echo Python 3.12 を https://www.python.org/downloads/ から入れてください。
echo インストール時は "Add python.exe to PATH" にチェックを入れてください。
pause
exit /b 1

:create
echo 使用する Python: %PYCMD%
%PYCMD% --version

if not exist .venv (
  echo 仮想環境を作成します...
  %PYCMD% -m venv .venv
  if %ERRORLEVEL% neq 0 (
    echo [エラー] 仮想環境の作成に失敗しました。
    pause
    exit /b 1
  )
)

call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
if %ERRORLEVEL% neq 0 (
  echo [エラー] pip の更新に失敗しました。
  pause
  exit /b 1
)

echo.
echo PySide6 と marker-pdf をインストールします（長いです）...
pip install -r requirements.txt
if %ERRORLEVEL% neq 0 (
  echo [エラー] インストールに失敗しました。上のメッセージを確認してください。
  pause
  exit /b 1
)

echo.
echo marker_single の確認:
where marker_single
marker_single --help > nul 2>&1
if %ERRORLEVEL% neq 0 (
  echo [警告] marker_single --help が正常終了しませんでした。
  echo 初回変換時にモデルをダウンロードするため、そこで直る場合があります。
)

echo.
echo ============================================
echo  セットアップ完了。run.bat で起動できます。
echo  初回の変換ではモデル（数GB）を自動ダウンロードします。
echo ============================================
pause
endlocal
