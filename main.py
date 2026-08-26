import os
import re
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
# FUNCIONES AUXILIARES (LIMPIEZA DE PDF Y EXTRACCIÓN)
# ---------------------------------------------------------
def limpiar_texto_pdf(texto: str) -> str:
    """Limpia guiones de corte de palabra y saltos de línea raros del PDF para mantener la fidelidad."""
    if not texto:
        return ""
    # Une palabras cortadas al final de la línea (ej. comu- nicación -> comunicación)
    texto = re.sub(r'(\w+)-\n(\w+)', r'\1\2', texto)
    # Reemplaza saltos de línea múltiples por espacios limpios
    texto = re.sub(r'\s+', ' ', texto)
    return texto.strip()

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
    """Extrae el texto de los PDFs registrando la página exacta y manteniendo fidelidad."""
    texto_consolidado = ""
    
    # Si no se suben PDFs desde el formulario, procesa el reglamento base local
    if not archivos:
        nombre_local = "ROP-05-10 Centro de Comunicaciones e INFORMATICA DE CAMPAÑA.pdf"
        if os.path.exists(nombre_local):
            try:
                reader = PdfReader(nombre_local)
                texto_consolidado += f"\n=== DOCUMENTO BASE: {nombre_local} ===\n"
                for idx, page in enumerate(reader.pages):
                    t = limpiar_texto_pdf(page.extract_text())
                    if t: 
                        texto_consolidado += f"\n--- [ARCHIVO: {nombre_local} | PÁGINA: {idx + 1}] ---\n" + t
            except Exception as e:
                texto_consolidado += f"\n[Error al leer {nombre_local}: {e}]\n"
        return texto_consolidado[:18000]

    # Si se suben archivos desde la interfaz web
    for archivo in archivos:
        try:
            reader = PdfReader(archivo.file)
            texto_consolidado += f"\n=== DOCUMENTO SUBIDO: {archivo.filename} ===\n"
            for idx, page in enumerate(reader.pages):
                t = limpiar_texto_pdf(archivo.file)
                if t: 
                    texto_consolidado += f"\n--- [ARCHIVO: {archivo.filename} | PÁGINA: {idx + 1}] ---\n" + t
        except Exception as e:
            texto_consolidado += f"\n[Error al leer {archivo.filename}: {e}]\n"

    return texto_consolidado[:22000]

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
    """Procesa la consulta aplicando la regla de extracción textual 100% exacta."""
    datos_web = obtener_datos_web(url_web)
    datos_doctrina = procesar_pdfs_cargados(archivos_pdf)

    contexto = f"""
    Eres un Buscador y Extractor Doctrinario Militar Estricto. Tu tarea es transcribir citas TEXTUALES Y LITERALES.

    FUENTES DISPONIBLES:
    
    [DATOS DE PROPAGACIÓN HF / VOACAP WEB]
    {datos_web}

    [REGLAMENTOS MILITARES (TEXTO EXTRAÍDO CON PÁGINAS)]
    {datos_doctrina}

    INSTRUCCIONES INVARIABLEMENTE OBLIGATORIAS:

    1. EXTRAE LA CITA TEXTUAL (MÁXIMA FIDELIDAD):
       - Si la pregunta refiere al reglamento o manual, responde COPIANDO LITERALMENTE EL TEXTO tal como está redactado en el PDF.
       - PROHIBIDO resumir, parafrasear, reordenar oraciones, interpretar o usar sinónimos.
       - Transcribe exactamente en el mismo orden y formato del reglamento.

    2. CITA DE UBICACIÓN EXACTA:
       - Encabeza siempre la respuesta indicando la fuente así:
         📌 **Ubicación:** [Nombre del Archivo | PÁGINA: X]
       - A continuación, coloca el texto extraído tal cual figura en la fuente.

    3. AISLAMIENTO DE VOACAP:
       - Si la consulta es sobre normas, conceptos, definiciones o reglamentos, NO MENCIONES ni incluyas absolutamente ningún dato de VOACAP ni de propagación radioeléctrica.
       - Usa la fuente de VOACAP ÚNICAMENTE si el operador pide expresamente un cálculo de enlace radioeléctrico o frecuencia en tiempo real.

    4. FORMATO:
       - No uses sintaxis LaTeX ni signos de dólar ($ o $$).
    """

    try:
        # Cambio a modelo estable gemini-2.5-flash para evitar límite 429
        chat = client.chats.create(model="gemini-2.5-flash")
        respuesta = chat.send_message(f"{contexto}\n\nPREGUNTA DEL OPERADOR:\n{pregunta}")
        return {"status": "ok", "informe": respuesta.text}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
