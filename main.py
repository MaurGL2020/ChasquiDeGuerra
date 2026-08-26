import os
import requests
from typing import List
from bs4 import BeautifulSoup
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import HTMLResponse
from google import genai
from pypdf import PdfReader

# Inicialización de la aplicación FastAPI
app = FastAPI(title="COMUNICACIONES")

# ---------------------------------------------------------
# CONFIGURACIÓN DE API KEY DESDE VARIABLES DE ENTORNO
# ---------------------------------------------------------
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "AQ.Ab8RN6KUk-8pxzaBp9Aor92EN0XhYQPonYijnYR6QkqHWYoBWg")
client = genai.Client(api_key=GEMINI_API_KEY)

# ---------------------------------------------------------
# FUNCIONES AUXILIARES (VOACAP Y MULTI-PDF CON PÁGINAS)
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
    """Extrae el texto de los PDFs registrando explícitamente el número de página y archivo."""
    texto_consolidado = ""
    
    # Si no hay PDFs subidos por el usuario, lee el reglamento local base
    if not archivos:
        nombre_local = "ROP-05-10 Centro de Comunicaciones e INFORMATICA DE CAMPAÑA.pdf"
        if os.path.exists(nombre_local):
            try:
                reader = PdfReader(nombre_local)
                texto_consolidado += f"\n=== DOCUMENTO BASE: {nombre_local} ===\n"
                for idx, page in enumerate(reader.pages):
                    t = page.extract_text()
                    if t: 
                        texto_consolidado += f"\n--- [ARCHIVO: {nombre_local} | PÁGINA: {idx + 1}] ---\n" + t
            except Exception as e:
                texto_consolidado += f"\n[Error al leer {nombre_local}: {e}]\n"
        return texto_consolidado[:15000]

    # Si se suben uno o varios PDFs desde la interfaz
    for archivo in archivos:
        try:
            reader = PdfReader(archivo.file)
            texto_consolidado += f"\n=== DOCUMENTO SUBIDO: {archivo.filename} ===\n"
            for idx, page in enumerate(reader.pages):
                t = page.extract_text()
                if t: 
                    texto_consolidado += f"\n--- [ARCHIVO: {archivo.filename} | PÁGINA: {idx + 1}] ---\n" + t
        except Exception as e:
            texto_consolidado += f"\n[Error al leer {archivo.filename}: {e}]\n"

    return texto_consolidado[:20000]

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
    """Procesa la consulta aplicando la regla de extracción exacta y cita de páginas."""
    datos_web = obtener_datos_web(url_web)
    datos_doctrina = procesar_pdfs_cargados(archivos_pdf)

    contexto = f"""
    Eres un Asistente Técnico y Doctrinario de Comunicaciones Militares estrictamente fiel a la documentación cargada.
    
    FUENTES DE DATOS:
    
    [DATOS DE PROPAGACIÓN HF / VOACAP WEB]
    {datos_web}

    [REGLAMENTOS Y MANUALES MILITARES (CON PÁGINAS IDENTIFICADAS)]
    {datos_doctrina}

    REGLAS ESTRICTAS DE RESPUESTA (CUMPLIMIENTO OBLIGATORIO):

    1. CONSULTAS DOCTRINARIAS Y DE REGLAMENTO:
       - Si la pregunta del operador refiere a conceptos, definiciones, estructuras, procedimientos o normas contenidas en los reglamentos:
         a) Extrae y responde de forma TEXTUAL O LO MÁS FIEL Y EXACTA POSIBLE según lo que dice el reglamento cargado, sin alterar el sentido ni parafrasear en exceso.
         b) Indica SIEMPRE en qué parte del reglamento se encuentra la respuesta (Nombre del archivo y Número de Página exacto según los encabezados `[ARCHIVO: ... | PÁGINA: ...]`).
         c) NO AGREGUES ningún dato de VOACAP, fotonización, propagación ni frecuencias si la pregunta es puramente reglamentaria.

    2. CONSULTAS DE ENLACE DE RADIO Y CÁLCULOS TÁCTICOS:
       - Utiliza los datos de VOACAP y cálculos de antenas ÚNICAMENTE si el operador solicita explícitamente un enlace, análisis de propagación en tiempo real o cálculo técnico de antenas/frecuencia.

    3. RESTRICCIÓN DE FORMATO:
       - NO utilices código LaTeX ni signos de dólar ($ o $$). Usa texto plano limpio (ej. "142.5 / f_MHz").
       - Presenta la respuesta de manera clara y directa sin preámbulos innecesarios.
    """

    try:
        chat = client.chats.create(model="gemini-3.6-flash")
        respuesta = chat.send_message(f"{contexto}\n\nPREGUNTA OPERATIVA DEL USUARIO:\n{pregunta}")
        return {"status": "ok", "informe": respuesta.text}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
