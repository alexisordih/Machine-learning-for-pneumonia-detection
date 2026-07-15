@echo off
title Instalador Absoluto de Entorno Portable PACS-RIS
cd /d "%~dp0"

echo ============================================================
echo   CONFIGURANDO COMPONENTES BACKEND Y FRONTEND EN TU USB
echo ============================================================
echo Asegurate de tener conexion a internet (Solo para este paso).
echo.

:: ==========================================
:: BLOQUE 1: BACKEND (PYTHON E IA)
:: ==========================================
echo [1/2] Verificando e instalando librerias de IA y Servidor...
echo.

:: Actualiza el gestor de paquetes
"WinPython_Portable\python\python.exe" -m pip install --upgrade pip

:: Instala todas las dependencias del backend en un solo bloque eficiente (pynetdicom agregado)
"WinPython_Portable\python\python.exe" -m pip install fastapi uvicorn ultralytics pillow python-multipart pydicom numpy pynetdicom

echo.
echo ------------------------------------------------------------
:: ==========================================
:: BLOQUE 2: FRONTEND (VISOR MEDICOS OFFLINE)
:: ==========================================
echo [2/2] Verificando librerias medicas del Visor DICOM (Cornerstone.js)...
echo.

:: Crear la carpeta js dentro de App si no existe
if not exist "App\js" mkdir "App\js"

:: Verificación y descarga inteligente de cada componente frontend
if not exist "App\js\cornerstone.min.js" (
    echo [DESCARGA] Descargando cornerstone.min.js...
    curl -s -L -o "App\js\cornerstone.min.js" "https://unpkg.com/cornerstone-core@2.3.0/dist/cornerstone.min.js"
) else (
    echo   [OK] cornerstone.min.js ya esta presente en el USB.
)

if not exist "App\js\dicomParser.min.js" (
    echo [DESCARGA] Descargando dicomParser.min.js...
    curl -s -L -o "App\js\dicomParser.min.js" "https://unpkg.com/dicom-parser@1.8.13/dist/dicomParser.min.js"
) else (
    echo   [OK] dicomParser.min.js ya esta presente en el USB.
)

if not exist "App\js\cornerstoneWADOImageLoader.bundle.min.js" (
    echo [DESCARGA] Descargando cornerstoneWADOImageLoader.bundle.min.js...
    curl -s -L -o "App\js\cornerstoneWADOImageLoader.bundle.min.js" "https://unpkg.com/cornerstone-wado-image-loader@4.1.5/dist/cornerstoneWADOImageLoader.bundle.min.js"
) else (
    echo   [OK] cornerstoneWADOImageLoader ya esta presente en el USB.
)

if not exist "App\js\cornerstoneMath.min.js" (
    echo [DESCARGA] Descargando cornerstoneMath.min.js...
    curl -s -L -o "App\js\cornerstoneMath.min.js" "https://unpkg.com/cornerstone-math@0.1.9/dist/cornerstoneMath.min.js"
) else (
    echo   [OK] cornerstoneMath.min.js ya esta presente en el USB.
)

echo.
echo ============================================================
echo  ¡PROCESO COMPLETADO! Todo tu entorno ya vive de forma local.
echo ============================================================
pause