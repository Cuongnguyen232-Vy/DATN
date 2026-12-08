@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul 2>&1

REM ==============================================================================
REM VQuant XAU/USD — Windows Launcher (run.bat)
REM Usage:
REM   run.bat              -> Interactive menu (also works via double-click)
REM   run.bat web [port]   -> Launch Web Management Portal (http://127.0.0.1:8000)
REM   run.bat cli          -> Launch CLI Control Center (main.py)
REM   run.bat sentinel     -> Start 24/7 Sentinel & AI Auto-Trader
REM   run.bat backtest     -> Run AI vs Baseline Backtest & open Tear-Sheet
REM   run.bat train        -> Train AI model (24 stationary features, purged OOS)
REM   run.bat benchmark    -> Run 5-Fold Purged Walk-Forward CV Benchmark
REM   run.bat check        -> Run AI Engine Health Check
REM   run.bat test         -> Run full automated pytest suite
REM   run.bat setup        -> Force install/repair .venv dependencies (incl. MetaTrader5)
REM ==============================================================================

set "PROJECT_ROOT=%~dp0"
if "%PROJECT_ROOT:~-1%"=="\" set "PROJECT_ROOT=%PROJECT_ROOT:~0,-1%"
cd /d "%PROJECT_ROOT%"

set "PYTHONIOENCODING=utf-8"
set "PYTHONHOME="
if defined PYTHONPATH (
    set "PYTHONPATH=%PROJECT_ROOT%;%PYTHONPATH%"
) else (
    set "PYTHONPATH=%PROJECT_ROOT%"
)

set "VENV_DIR=%PROJECT_ROOT%\.venv"
set "PY_BIN=%VENV_DIR%\Scripts\python.exe"
if not defined WEB_HOST set "WEB_HOST=127.0.0.1"
if not defined WEB_PORT set "WEB_PORT=8000"

set "CMD=%~1"
if "%CMD%"=="" goto :cmd_menu
if /I "%CMD%"=="web" goto :cmd_web
if /I "%CMD%"=="cli" goto :cmd_cli
if /I "%CMD%"=="sentinel" goto :cmd_sentinel
if /I "%CMD%"=="backtest" goto :cmd_backtest
if /I "%CMD%"=="train" goto :cmd_train
if /I "%CMD%"=="benchmark" goto :cmd_benchmark
if /I "%CMD%"=="check" goto :cmd_check
if /I "%CMD%"=="test" goto :cmd_test
if /I "%CMD%"=="setup" goto :cmd_setup
if /I "%CMD%"=="help" goto :cmd_help
if /I "%CMD%"=="-h" goto :cmd_help
if /I "%CMD%"=="--help" goto :cmd_help

echo [Error] Unknown command: %CMD%
goto :cmd_help

REM ==============================================================================
REM Environment Bootstrap (.venv + core packages + Windows MetaTrader5)
REM ==============================================================================
:ensure_venv
if exist "%PY_BIN%" exit /b 0

if exist "%VENV_DIR%" (
    echo [Setup] Existing .venv is incomplete or from another OS. Recreating for Windows...
    rmdir /s /q "%VENV_DIR%"
) else (
    echo [Setup] .venv not found. Creating Python virtual environment...
)

where uv >nul 2>&1
if errorlevel 1 goto :ensure_venv_python

uv venv --clear "%VENV_DIR%" --python 3.12
if errorlevel 1 uv venv --clear "%VENV_DIR%"
if not exist "%PY_BIN%" (
    echo [Error] Failed to create virtual environment with uv.
    exit /b 1
)
echo [Setup] Installing core dependencies via uv...
uv pip install --python "%PY_BIN%" numpy pandas scikit-learn joblib fastapi uvicorn requests plotly matplotlib seaborn vaderSentiment tabulate pytest httpx pydantic jinja2
echo [Setup] Installing MetaTrader5 native Windows bridge (optional)...
uv pip install --python "%PY_BIN%" MetaTrader5 >nul 2>&1
if errorlevel 1 echo [Notice] MetaTrader5 wheel skipped (Python version may not have prebuilt wheel; HTTP Bridge still works).
echo [Setup] Environment ready at %VENV_DIR%
exit /b 0

:ensure_venv_python
set "SYS_PY="
call :try_python python
if not defined SYS_PY call :try_python "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
if not defined SYS_PY call :try_python "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined SYS_PY call :try_python py -3

if not defined SYS_PY (
    echo [Error] No working Python 3 installation with venv support was found.
    echo         Please install Python 3.11 or 3.12 from https://www.python.org/downloads/
    exit /b 1
)

echo [Setup] Using Python interpreter: %SYS_PY%
%SYS_PY% -m venv --clear "%VENV_DIR%"
if not exist "%PY_BIN%" (
    echo [Error] Failed to create virtual environment at %VENV_DIR%.
    exit /b 1
)

echo [Setup] Installing core dependencies via pip...
"%PY_BIN%" -m pip install --upgrade pip
"%PY_BIN%" -m pip install numpy pandas scikit-learn joblib fastapi uvicorn requests plotly matplotlib seaborn vaderSentiment tabulate pytest httpx pydantic jinja2
echo [Setup] Installing MetaTrader5 native Windows bridge (optional)...
"%PY_BIN%" -m pip install MetaTrader5 >nul 2>&1
if errorlevel 1 echo [Notice] MetaTrader5 wheel skipped (Python version may not have prebuilt wheel; HTTP Bridge still works).
echo [Setup] Environment ready at %VENV_DIR%
exit /b 0

:try_python
%* -c "import encodings, venv" >nul 2>&1
if not errorlevel 1 set "SYS_PY=%*"
exit /b 0

:cmd_setup
if exist "%PY_BIN%" (
    echo [Setup] Updating packages inside %VENV_DIR%...
    "%PY_BIN%" -m pip install --upgrade numpy pandas scikit-learn joblib fastapi uvicorn requests plotly matplotlib seaborn vaderSentiment tabulate pytest httpx pydantic jinja2
    "%PY_BIN%" -m pip install MetaTrader5
) else (
    call :ensure_venv
)
goto :done

REM ==============================================================================
REM Commands
REM ==============================================================================
:cmd_web
call :ensure_venv
if errorlevel 1 goto :fail

set "REQ_PORT=%~2"
if "%REQ_PORT%"=="" set "REQ_PORT=%WEB_PORT%"
set "ACTIVE_PORT="

set "PORT_TMP=%TEMP%\vquant_port_%RANDOM%.txt"
"%PY_BIN%" -c "import socket,sys; h=sys.argv[1]; p0=int(sys.argv[2]); p_free=next((p for p in range(p0,p0+50) if (lambda s: (s.connect_ex((h,p))>0, s.close())[0])(socket.socket(socket.AF_INET,socket.SOCK_STREAM))), p0); print(p_free)" "%WEB_HOST%" "%REQ_PORT%" > "%PORT_TMP%" 2>nul
if exist "%PORT_TMP%" (
    set /p ACTIVE_PORT=<"%PORT_TMP%"
    del /q "%PORT_TMP%" >nul 2>&1
)

if "%ACTIVE_PORT%"=="" set "ACTIVE_PORT=%REQ_PORT%"
if not "%ACTIVE_PORT%"=="%REQ_PORT%" (
    echo [Notice] Port %REQ_PORT% is already in use. Auto-switching to port %ACTIVE_PORT%.
)

echo ==================================================================
echo   VQUANT XAU/USD WEB MANAGEMENT PORTAL (Windows)
echo   URL:   http://%WEB_HOST%:%ACTIVE_PORT%
echo   Login: admin / admin123  (SQLite: data\vquant.db)
echo   Press Ctrl+C to stop the server.
echo ==================================================================

start /b "" cmd /c "timeout /t 2 /nobreak >nul & start "" "http://%WEB_HOST%:%ACTIVE_PORT%""
"%PY_BIN%" -m uvicorn src.web.app:app --host %WEB_HOST% --port %ACTIVE_PORT%
goto :done

:cmd_cli
call :ensure_venv
if errorlevel 1 goto :fail
"%PY_BIN%" main.py
goto :done

:cmd_sentinel
call :ensure_venv
if errorlevel 1 goto :fail
echo [Sentinel 24/7] Starting autonomous AI watchdog & trader...
"%PY_BIN%" src\engine\sentinel_service.py
goto :done

:cmd_backtest
call :ensure_venv
if errorlevel 1 goto :fail
"%PY_BIN%" src\backtest\run_backtest.py
if exist "%PROJECT_ROOT%\data\backtest_report_XAUUSD.html" (
    start "" "%PROJECT_ROOT%\data\backtest_report_XAUUSD.html"
)
goto :done

:cmd_train
call :ensure_venv
if errorlevel 1 goto :fail
"%PY_BIN%" -c "from src.engine.ai_engine import AIEngine; e = AIEngine(); e.initialize(); meta = e.train_model(); print('\n=== OOS TEST REPORT ==='); print(meta['oos_metrics']['classification_report'])"
goto :done

:cmd_benchmark
call :ensure_venv
if errorlevel 1 goto :fail
"%PY_BIN%" src\models\benchmark_models.py
goto :done

:cmd_check
call :ensure_venv
if errorlevel 1 goto :fail
"%PY_BIN%" scripts\check_ai_performance.py
goto :done

:cmd_test
call :ensure_venv
if errorlevel 1 goto :fail
"%PY_BIN%" -m pytest -v tests\test_system.py
goto :done

:cmd_help
echo VQuant XAU/USD Windows Launcher
echo.
echo Usage: run.bat [command]
echo.
echo Commands:
echo   web [port]  Launch Web Management Portal (http://%WEB_HOST%:%WEB_PORT%) and open browser
echo   cli         Launch interactive CLI Control Center (main.py)
echo   sentinel    Start 24/7 Sentinel (News Watchdog + AI Trader)
echo   backtest    Run AI vs Baseline A/B/C Backtest and open HTML Tear-Sheet
echo   train       Train AI model on 24 stationary features (Purged Chronological Split)
echo   benchmark   Run 5-Fold Purged Walk-Forward Cross-Validation Benchmark
echo   check       Run AI Engine Health Check and live inference cycle
echo   test        Run full automated test suite (pytest)
echo   setup       Install or upgrade Python packages in .venv (including MetaTrader5)
echo   help        Show this help message
echo.
echo Double-click run.bat or run without arguments to open the interactive menu.
goto :done

:cmd_menu
cls
echo ==================================================================
echo          VQUANT XAU/USD — WINDOWS LAUNCHER (AI QUANT)
echo ==================================================================
echo   1) Launch Web Management Portal  (http://%WEB_HOST%:%WEB_PORT%)
echo   2) Run AI vs Baseline Backtest   (Generate ^& open Tear-Sheet)
echo   3) Start 24/7 Sentinel Service   (AI Engine + News Watchdog)
echo   4) Launch CLI Control Center     (main.py)
echo   5) Train AI Model                (24 Stationary Features, Purged OOS)
echo   6) Run Academic Benchmark        (5-Fold Walk-Forward CV)
echo   7) Run AI Health Check           (Single live inference cycle)
echo   8) Run Automated Tests           (pytest suite)
echo   9) Install / Repair Dependencies (.venv + MetaTrader5)
echo   0) Exit
echo ==================================================================
set /p "CHOICE=Select option [0-9]: "

if "%CHOICE%"=="1" goto :cmd_web
if "%CHOICE%"=="2" goto :cmd_backtest
if "%CHOICE%"=="3" goto :cmd_sentinel
if "%CHOICE%"=="4" goto :cmd_cli
if "%CHOICE%"=="5" goto :cmd_train
if "%CHOICE%"=="6" goto :cmd_benchmark
if "%CHOICE%"=="7" goto :cmd_check
if "%CHOICE%"=="8" goto :cmd_test
if "%CHOICE%"=="9" goto :cmd_setup
if "%CHOICE%"=="0" (
    echo Bye.
    exit /b 0
)
echo [Error] Invalid selection.
pause
exit /b 1

:fail
echo.
echo [Failed] Launcher stopped due to an error.
pause
exit /b 1

:done
if "%CMD%"=="" (
    echo.
    pause
)
exit /b %ERRORLEVEL%
