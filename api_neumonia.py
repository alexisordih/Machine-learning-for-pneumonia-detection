import os
import sqlite3
import io
import json
import threading
import time
import shutil
from datetime import datetime
import numpy as np
import pydicom
from fastapi import FastAPI, File, UploadFile
from fastapi.responses import JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from ultralytics import YOLO
from PIL import Image
import uvicorn
from pydantic import BaseModel

class InformeMedico(BaseModel):
    texto: str

# IMPORTACIONES PARA EL NODO RECEPTOR DICOM EN RED
from pynetdicom import AE, evt, AllStoragePresentationContexts

# ==========================================
# 1. CONFIGURACIÓN DE RUTAS Y CARPETAS
# ==========================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RUTA_MODELO = os.path.join(BASE_DIR, "best.pt")
DB_PATH = os.path.join(BASE_DIR, "triaje_pacs.db")

# Definición de la arquitectura de almacenamiento
DICOM_IN = os.path.join(BASE_DIR, "dicom_in")               # Carpeta Caliente (Entrada)
STORAGE_DIR = os.path.join(BASE_DIR, "pacs_storage")       # Bóveda Definitiva (PACS Web)

os.makedirs(DICOM_IN, exist_ok=True)
os.makedirs(STORAGE_DIR, exist_ok=True)

app = FastAPI(title="RIS-PACS Contingencia - Motor IA Portable")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# 2. LECTORA DE CONFIGURACIÓN 

def cargar_configuracion_txt():
    config = {
        "AE_TITLE": "TRIAJE_IA",
        "PUERTO": 11112,
        "IP_ESCUCHA": "0.0.0.0"
    }
    ruta_txt = os.path.join(BASE_DIR, "configuracion_dicom.txt")
    if os.path.exists(ruta_txt):
        try:
            with open(ruta_txt, "r", encoding="utf-8") as f:
                for linea in f:
                    linea = linea.strip()
                    if "=" in linea and not linea.startswith("#"):
                        clave, valor = linea.split("=", 1)
                        clave = clave.strip()
                        valor = valor.strip()
                        if clave == "PUERTO":
                            config[clave] = int(valor)
                        else:
                            config[clave] = valor
            print(f"[CONFIG] Cargada con éxito desde TXT -> AET: {config['AE_TITLE']}, Puerto: {config['PUERTO']}")
        except Exception as e:
            print(f"[CONFIG] Error leyendo TXT, usando valores de respaldo: {e}")
    else:
        print("[CONFIG] No se encontró configuracion_dicom.txt, usando valores por defecto.")
    return config


# 3. BASE DE DATOS LOCAL (SQLITE )

def iniciar_base_datos():
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS worklist_pacientes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT,
                fecha_estudio TEXT,
                modalidad TEXT,
                confianza_ia REAL,
                bounding_boxes INTEGER,
                prioridad TEXT,
                coordenadas TEXT,
                archivo_dicom TEXT,
                estado TEXT,
                informe_medico TEXT
            )
        ''')
        nuevas_columnas = [
            "nombre_paciente TEXT",
            "fecha_nacimiento TEXT",
            "sexo_paciente TEXT",
            "descripcion_estudio TEXT"
        ]
        for col in nuevas_columnas:
            try:
                cursor.execute(f"ALTER TABLE worklist_pacientes ADD COLUMN {col}")
            except sqlite3.OperationalError:
                pass

iniciar_base_datos()

# 4. CARGA DE MODELO IA

print("Cargando modelo de IA en memoria...")
model = YOLO(RUTA_MODELO)
print("¡Modelo cargado y listo!")

# 5. MOTOR IA

def procesar_archivo_dicom_local(ruta_origen):
    try:
        time.sleep(2)
        
        dicom_data = pydicom.dcmread(ruta_origen)

        patient_id = str(getattr(dicom_data, "PatientID", "ID_DESCONOCIDO"))
        modalidad = str(getattr(dicom_data, "Modality", "X-RAY"))
        nombre_paciente = str(getattr(dicom_data, "PatientName", "DESCONOCIDO")).replace("^", " ")
        fecha_nacimiento = str(getattr(dicom_data, "PatientBirthDate", "----"))
        sexo_paciente = str(getattr(dicom_data, "PatientSex", "-"))
        descripcion_estudio = str(getattr(dicom_data, "StudyDescription", "SIN DESCRIPCION"))
        
        fecha_tag = getattr(dicom_data, "StudyDate", "")
        if fecha_tag:
            try:
                fecha_estudio = datetime.strptime(fecha_tag, "%Y%m%d").strftime("%Y-%m-%d")
            except:
                fecha_estudio = datetime.now().strftime("%Y-%m-%d %H:%M")
        else:
            fecha_estudio = datetime.now().strftime("%Y-%m-%d %H:%M")

        timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        nombre_dicom = f"{patient_id}_{timestamp_str}.dcm"
        ruta_destino = os.path.join(STORAGE_DIR, nombre_dicom)
        
        shutil.move(ruta_origen, ruta_destino)

        # Análisis IA
        matriz_pixeles = dicom_data.pixel_array
        matriz_min = matriz_pixeles.min()
        matriz_max = matriz_pixeles.max()
        
        if matriz_max != matriz_min:
            matriz_normalizada = ((matriz_pixeles - matriz_min) / (matriz_max - matriz_min) * 255).astype(np.uint8)
        else:
            matriz_normalizada = np.zeros(matriz_pixeles.shape, dtype=np.uint8)

        interpretacion = str(getattr(dicom_data, "PhotometricInterpretation", "MONOCHROME2"))
        if interpretacion == "MONOCHROME1":
            matriz_normalizada = 255 - matriz_normalizada

        imagen = Image.fromarray(matriz_normalizada).convert("RGB")
        resultados = model.predict(source=imagen, conf=0.25, verbose=False)

        detecciones = []
        max_confianza = 0.0
        
        for resultado in resultados:
            cajas = resultado.boxes
            for caja in cajas:
                coord = caja.xyxy[0].tolist() 
                fiabilidad = float(caja.conf[0]) * 100
                
                if fiabilidad > max_confianza:
                    max_confianza = fiabilidad
                    
                detecciones.append({
                    "coordenadas": {
                        "x1": round(coord[0], 2), "y1": round(coord[1], 2),
                        "x2": round(coord[2], 2), "y2": round(coord[3], 2)
                    },
                    "fiabilidad": round(fiabilidad, 2) 
                })

        cantidad_hallazgos = len(detecciones)
        
        if cantidad_hallazgos >= 1 and max_confianza > 80.0:
            prioridad = "ALTA"
        elif cantidad_hallazgos >= 1 and max_confianza <= 80.0:
            prioridad = "MODERADA"
        else:
            prioridad = "NORMAL"

        coordenadas_json = json.dumps(detecciones)

        # INSERCIÓN CON ESTADO 'PENDIENTE' POR DEFECTO
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO worklist_pacientes (patient_id, nombre_paciente, sexo_paciente, fecha_nacimiento, 
                    descripcion_estudio, fecha_estudio, modalidad, confianza_ia, 
                    bounding_boxes, prioridad, coordenadas, archivo_dicom, estado)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDIENTE')
            ''', (patient_id, nombre_paciente, sexo_paciente, fecha_nacimiento,
                descripcion_estudio, fecha_estudio, modalidad, round(max_confianza, 2),
                cantidad_hallazgos, prioridad, coordenadas_json, nombre_dicom))

        print(f"[VIGILANTE IA] Procesamiento exitoso: ID {patient_id} -> Prioridad {prioridad} [Bandeja: PENDIENTE]")

    except Exception as e:
        print(f"[ERROR VIGILANTE] No se pudo procesar {ruta_origen}: {e}")
        if os.path.exists(ruta_origen):
            try:
                os.rename(ruta_origen, ruta_origen + ".err")
            except:
                pass

# 6. ENTORNO DE SEGUNDO PLANO

def vigilante_de_carpeta_caliente():
    print(f"[VIGILANTE] Monitoreando activamente la carpeta de entrada: {DICOM_IN}")
    while True:
        try:
            if os.path.exists(DICOM_IN):
                archivos = [f for f in os.listdir(DICOM_IN) if os.path.isfile(os.path.join(DICOM_IN, f)) and not f.endswith('.err')]
                for archivo in archivos:
                    ruta_completa = os.path.join(DICOM_IN, archivo)
                    procesar_archivo_dicom_local(ruta_completa)
        except Exception as e:
            print(f"[ERROR HILO VIGILANTE]: {e}")
        time.sleep(2)

def handle_c_store(event):
    try:
        ds = event.dataset
        ds.file_meta = event.file_meta
        nombre_temporal = f"net_recv_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.dcm"
        ruta_salida = os.path.join(DICOM_IN, nombre_temporal)
        ds.save_as(ruta_salida, write_like_original=False)
        return 0x0000
    except Exception as e:
        print(f"[RED SCP] Error capturando ráfaga C-STORE: {e}")
        return 0xC000

def iniciar_servidor_dicom_scp():
    config = cargar_configuracion_txt()
    ae = AE(ae_title=config["AE_TITLE"].encode('utf-8'))
    ae.supported_contexts = AllStoragePresentationContexts
    handlers = [(evt.EVT_C_STORE, handle_c_store)]
    print(f"[RED SCP] Activando puerto médico. Escuchando en {config['IP_ESCUCHA']}:{config['PUERTO']}...")
    ae.start_server((config["IP_ESCUCHA"], config["PUERTO"]), block=True, evt_handlers=handlers)

@app.on_event("startup")
def arrancar_servicios_biomedicos():
    threading.Thread(target=vigilante_de_carpeta_caliente, daemon=True).start()
    threading.Thread(target=iniciar_servidor_dicom_scp, daemon=True).start()

# 7. ENDPOINTS DE LA API DEL RIS-PACS

@app.get("/obtener_worklist")
def obtener_worklist(estado: str = "PENDIENTE"):
    try:
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, patient_id, nombre_paciente, sexo_paciente, fecha_nacimiento, 
                       descripcion_estudio, fecha_estudio, modalidad, confianza_ia, 
                       bounding_boxes, prioridad 
                FROM worklist_pacientes 
                WHERE estado = ?
                ORDER BY 
                    CASE prioridad
                        WHEN 'ALTA' THEN 1
                        WHEN 'MODERADA' THEN 2  
                        WHEN 'NORMAL' THEN 3
                        ELSE 4
                    END ASC,
                    confianza_ia DESC,
                    fecha_estudio DESC,
                    id DESC
            ''', (estado,))
            filas = cursor.fetchall()
        
        pacientes = []
        for fila in filas:
            pacientes.append({
                "id_db": fila[0], 
                "patient_id": fila[1], 
                "nombre_paciente": fila[2],
                "sexo_paciente": fila[3],
                "fecha_nacimiento": fila[4],
                "descripcion_estudio": fila[5],
                "fecha_estudio": fila[6], 
                "modalidad": fila[7],
                "confianza_ia": fila[8], 
                "bounding_boxes": fila[9], 
                "prioridad": fila[10]
            })
            
        return JSONResponse(content={"estado": "exito", "pacientes": pacientes})
    except Exception as e:
        return JSONResponse(content={"estado": "error", "mensaje": str(e)}, status_code=500)

@app.post("/api/finalizar_estudio/{id_db}")
def finalizar_estudio(id_db: int):
    """Mueve una placa de la Worklist a la bandeja de Histórico"""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE worklist_pacientes SET estado = 'FINALIZADO' WHERE id = ?", (id_db,))
            conn.commit()
            if cursor.rowcount == 0:
                return JSONResponse(status_code=404, content={"estado": "error", "mensaje": "Estudio no encontrado"})
        return JSONResponse(content={"estado": "exito", "mensaje": "Estudio marcado como Finalizado"})
    except Exception as e:
        return JSONResponse(content={"estado": "error", "mensaje": str(e)}, status_code=500)

# ENDPOINTS DEL VISOR (Ahora consultan por id_db, no por patient_id)

@app.get("/api/dicom/{id_db}")
def descargar_dicom(id_db: int):
    try:
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT archivo_dicom FROM worklist_pacientes WHERE id = ?', (id_db,))
            fila = cursor.fetchone()
            
        if fila and fila[0]:
            ruta = os.path.join(STORAGE_DIR, fila[0])
            if os.path.exists(ruta):
                return FileResponse(ruta, media_type="application/dicom")
                
        return JSONResponse(status_code=404, content={"estado": "error", "mensaje": "Archivo DICOM no encontrado"})
    except Exception as e:
        return JSONResponse(content={"estado": "error", "mensaje": str(e)}, status_code=500)

@app.get("/api/coordenadas/{id_db}")
def obtener_coordenadas(id_db: int):
    try:
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT coordenadas FROM worklist_pacientes WHERE id = ?', (id_db,))
            fila = cursor.fetchone()
        
        if fila and fila[0]:
            return JSONResponse(content={"estado": "exito", "coordenadas": json.loads(fila[0])})
        return JSONResponse(content={"estado": "exito", "coordenadas": []})
    except Exception as e:
        return JSONResponse(content={"estado": "error", "mensaje": str(e)}, status_code=500)

@app.get("/api/metadata/{id_db}")
def obtener_metadata(id_db: int):
    try:
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT archivo_dicom FROM worklist_pacientes WHERE id = ?', (id_db,))
            fila = cursor.fetchone()

        if fila and fila[0]:
            ruta = os.path.join(STORAGE_DIR, fila[0])
            if os.path.exists(ruta):
                dicom_data = pydicom.dcmread(ruta)
                wc = getattr(dicom_data, "WindowCenter", None)
                ww = getattr(dicom_data, "WindowWidth", None)
                if type(wc) == pydicom.multival.MultiValue: wc = wc[0]
                if type(ww) == pydicom.multival.MultiValue: ww = ww[0]
                
                return JSONResponse(content={
                    "estado": "exito",
                    "window_center": float(wc) if wc is not None else None,
                    "window_width": float(ww) if ww is not None else None
                })
        return JSONResponse(status_code=404, content={"estado": "error", "mensaje": "Metadatos no encontrados"})
    except Exception as e:
        return JSONResponse(content={"estado": "error", "mensaje": str(e)}, status_code=500)

@app.post("/api/guardar_informe/{id_db}")
def guardar_informe(id_db: int, informe: InformeMedico):
    """Guarda el texto redactado por el radiólogo en la base de datos"""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            # Actualizamos la fila agregando el texto del informe
            cursor.execute("UPDATE worklist_pacientes SET informe_medico = ? WHERE id = ?", (informe.texto, id_db))
            conn.commit()
            if cursor.rowcount == 0:
                return JSONResponse(status_code=404, content={"estado": "error", "mensaje": "Estudio no encontrado"})
        return JSONResponse(content={"estado": "exito", "mensaje": "Informe médico guardado correctamente"})
    except Exception as e:
        return JSONResponse(content={"estado": "error", "mensaje": str(e)}, status_code=500)

@app.get("/api/obtener_informe/{id_db}")
def obtener_informe(id_db: int):
    """Devuelve el informe médico guardado para mostrarlo en el PDF o pantalla"""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT informe_medico FROM worklist_pacientes WHERE id = ?", (id_db,))
            fila = cursor.fetchone()
            
        if fila:
            return JSONResponse(content={"estado": "exito", "informe_medico": fila[0] or ""})
        return JSONResponse(status_code=404, content={"estado": "error", "mensaje": "Informe no encontrado"})
    except Exception as e:
        return JSONResponse(content={"estado": "error", "mensaje": str(e)}, status_code=500)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)