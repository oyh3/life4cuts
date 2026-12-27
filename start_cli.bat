@echo off
echo ===================================================
echo     📸 인생네컷 CLI 모드를 시작합니다 📸
echo ===================================================

if exist venv\Scripts\python.exe (
    venv\Scripts\python.exe run.py --cli
) else if exist ..\venv\Scripts\python.exe (
    ..\venv\Scripts\python.exe run.py --cli
) else (
    python run.py --cli
)

pause
exit /b 0

