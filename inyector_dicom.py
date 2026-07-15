import os
import time
import shutil
import requests

# Configuración de rutas
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CARPETA_ENTRADA = os.path.join(BASE_DIR, 'dicom_in')
CARPETA_PROCESADOS = os.path.join(BASE_DIR, 'dicom_procesados')
CARPETA_ERRORES = os.path.join(BASE_DIR, 'dicom_errores') # NUEVA CARPETA DE CUARENTENA
URL_SERVIDOR = 'http://localhost:8000/analizar_placa/'

# Crear carpetas si no existen
os.makedirs(CARPETA_ENTRADA, exist_ok=True)
os.makedirs(CARPETA_PROCESADOS, exist_ok=True)
os.makedirs(CARPETA_ERRORES, exist_ok=True)

print("======================================================")
print(" 🏥 INYECTOR DICOM ACTIVO (MODO HOT FOLDER ROBUSTO)")
print("======================================================")
print(f"📂 Pega tus archivos .dcm aquí: {CARPETA_ENTRADA}")
print("El sistema revisará la carpeta cada 3 segundos...")
print("Presiona Ctrl+C en esta ventana para detener.\n")

while True:
    archivos = [f for f in os.listdir(CARPETA_ENTRADA) if f.lower().endswith('.dcm')]

    for archivo in archivos:
        ruta_completa = os.path.join(CARPETA_ENTRADA, archivo)
        print(f"-> Nueva placa detectada: {archivo}. Enviando al servidor...")

        try:
            with open(ruta_completa, 'rb') as f:
                archivos_post = {'file': (archivo, f, 'application/dicom')}
                respuesta = requests.post(URL_SERVIDOR, files=archivos_post)

            if respuesta.status_code == 200:
                datos = respuesta.json()
                print(f"   [ÉXITO] Paciente ID: {datos.get('patient_id')} | Triaje: {datos.get('prioridad_asignada')}")
                
                ruta_destino = os.path.join(CARPETA_PROCESADOS, archivo)
                if os.path.exists(ruta_destino): os.remove(ruta_destino)
                shutil.move(ruta_completa, ruta_destino)
                
            else:
                print(f"   [ERROR {respuesta.status_code}] El servidor rechazó la placa.")
                print(f"   [DETALLE]: {respuesta.text}")
                
                # MOVER A CUARENTENA PARA EVITAR EL BUCLE INFINITO
                ruta_error = os.path.join(CARPETA_ERRORES, archivo)
                if os.path.exists(ruta_error): os.remove(ruta_error)
                shutil.move(ruta_completa, ruta_error)
                print("   -> Archivo movido a la carpeta 'dicom_errores'.")

        except Exception as e:
            print(f"   [FALLO] ¿Está encendido el servidor? Error: {e}")

    time.sleep(3)