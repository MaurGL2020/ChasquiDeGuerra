import os
import requests
from typing import List
from bs4 import BeautifulSoup
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import HTMLResponse
from google import genai
from pypdf import PdfReader

# Inicialización de la aplicación FastAPI
app = FastAPI(title="Puesto de Comando CCIC - IA")

# ---------------------------------------------------------
# CONFIGURACIÓN DE API KEY DESDE VARIABLES DE ENTORNO
# ---------------------------------------------------------
# Lee la clave de Gemini desde la variable de entorno del servidor.
# Si estás ejecutando localmente y no existe la variable, usa la clave por defecto.
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "AQ.Ab8RN6KUk-8pxzaBp9Aor92EN0XhYQPonYijnYR6QkqHWYoBWg")
client = genai.Client(api_key=GEMINI_API_KEY)

# ---------------------------------------------------------
# FUNCIONES AUXILIARES (VOACAP Y MULTI-PDF)
# ---------------------------------------------------------
def obtener_datos_web(url: str) -> str:
    """Extrae el contenido de texto en tiempo real desde VOACAP u otra web."""
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.text, "html.parser")
        for script in soup(["script", "style"]):
            script.extract()
            
        texto = soup.get_text(separator="\n", strip=True)
        return texto[:3000]
    except Exception as e:
        return f"[AVISO] Error al conectar con la web ({url}): {str(e)}"

def procesar_pdfs_cargados(archivos: List[UploadFile]) -> str:
    """Consolida el texto de múltiples PDFs subidos o carga el reglamento local base."""
    texto_consolidado = ""
    
    # Si el usuario no subió PDFs nuevos en el formulario web, busca el local
    if not archivos:
        nombre_local = "ROP-05-10 Centro de Comunicaciones e INFORMATICA DE CAMPAÑA.pdf"
        if os.path.exists(nombre_local):
            try:
                reader = PdfReader(nombre_local)
                texto_consolidado += f"\n--- REGLAMENTO BASE LOCAL: {nombre_local} ---\n"
                for page in reader.pages[:20]:
                    t = page.extract_text()
                    if t: 
                        texto_consolidado += t
            except Exception as e:
                texto_consolidado += f"\n[Error al leer {nombre_local}: {e}]\n"
        return texto_consolidado[:8000]

    # Si subió uno o varios archivos PDF desde la interfaz
    for archivo in archivos:
        try:
            reader = PdfReader(archivo.file)
            texto_consolidado += f"\n--- DOCUMENTO DOCTRINARIO: {archivo.filename} ---\n"
            for page in reader.pages[:15]:
                t = page.extract_text()
                if t: 
                    texto_consolidado += t
        except Exception as e:
            texto_consolidado += f"\n[Error al leer {archivo.filename}: {e}]\n"

    return texto_consolidado[:12000]

# ---------------------------------------------------------
# RUTAS DE LA APLICACIÓN WEB
# ---------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
def index():
    """Sirve la interfaz gráfica index.html."""
    if os.path.exists("index.html"):
        with open("index.html", "r", encoding="utf-8") as f:
            return f.read()
    return "<h1>Error: No se encontró el archivo index.html en la carpeta.</h1>"

@app.post("/api/consultar")
async def procesar_consulta(
    pregunta: str = Form(...),
    url_web: str = Form("https://www.voacap.com/hf/"),
    archivos_pdf: List[UploadFile] = File(None)
):
    """Procesa el análisis táctico combinando VOACAP, la doctrina y la consulta."""
    datos_web = obtener_datos_web(url_web)
    datos_doctrina = procesar_pdfs_cargados(archivos_pdf)

    # Prompt Táctico con restricción estricta contra formato LaTeX / Símbolos matemáticos ruidosos
    contexto = f"""
    Eres el Asistente Especialista en Comunicaciones Tácticas y Antenas del CCIC (Puesto de Comando).
    
    1. DATOS DE PROPAGACIÓN HF EN TIEMPO REAL (WEB / VOACAP):
    {datos_web}

    2. DOCTRINA Y REGLAMENTOS MILITARES (PDFs):
    {datos_doctrina}

    INSTRUCCIONES DE FORMATO Y CONTENIDO (CRÍTICO):
    - NO utilices código LaTeX ni rodees fórmulas o variables entre signos de dólar ($ o $$).
    - Escribe todas las fórmulas, parámetros y operaciones en TEXTO PLANO LEGIBLE.
      (Ejemplos de escritura correcta: "foF2", "λ/2 = 142.5 / f_MHz", "Longitud = 142.5 / 6.85 = 20.80 metros").
    - Responde con rigor técnico militar, vocabulario de puesto de comando y formato ejecutivo limpio.
    - Analiza las condiciones HF/NVIS para indicar la mejor frecuencia primaria y secundaria.
    - Fundamenta la elección de antenas, dimensiones y procedimientos en los reglamentos provistos.
    - Estructura la respuesta utilizando exactamente estos encabezados principales:
      • SITUACIÓN
      • FRECUENCIA OPERATIVA
      • ANTENA Y DESPLIEGUE
      • FUNDAMENTACIÓN DOCTRINARIA
    """

    try:
        chat = client.chats.create(model="gemini-3.6-flash")
        respuesta = chat.send_message(f"{contexto}\n\nREQUERIMIENTO OPERATIVO:\n{pregunta}")
        return {"status": "ok", "informe": respuesta.text}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))