@echo off
title Servidor de Triaje IA - Consola Backend
cd /d "%~dp0"

echo ============================================================
echo   INICIANDO MOTOR DE IA Y SERVIDOR WEB DESDE EL USB
echo ============================================================
echo.
echo Cargando modelo YOLOv8 y levantando puerto 8000...
echo (No cierres esta ventana mientras uses el sistema)
echo.

:: Ejecuta el servidor de forma visible usando tu ruta exacta "python\python.exe"
"WinPython_Portable\python\python.exe" "App\api_neumonia.py"

echo.
echo ============================================================
echo  El servidor se ha detenido.
echo ============================================================
cmd /k