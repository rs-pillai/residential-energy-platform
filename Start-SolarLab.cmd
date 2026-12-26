@echo off
setlocal
cd /d "%~dp0" || exit /b 1
for %%D in ("%CONDA_PREFIX%" "%USERPROFILE%\miniforge3" "%USERPROFILE%\miniconda3" "%USERPROFILE%\anaconda3" "%LOCALAPPDATA%\miniforge3" "%ProgramData%\miniforge3" "%ProgramData%\anaconda3") do (
    if not "%%~D"=="" if exist "%%~D\Scripts\conda.exe" if exist "%%~D\python.exe" (
        "%%~D\python.exe" -s start_local.py
        if errorlevel 1 goto failed
        exit /b 0
    )
)
echo Install Miniforge first. For a custom location see docs\INSTALL.md.
:failed
pause
exit /b 1
