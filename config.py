"""Constantes de configuración centralizadas para el NORTIC B2 checker.

Cada valor que afecta el comportamiento de la auditoría vive aquí, con un
comentario que explica su razón de ser, para poder ajustarlo sin bucear en
la lógica de cada check.
"""

# --- HTTP (descarga de la página y de los PDFs) ---
HTTP_TIMEOUT = 15            # segundos para la página principal
PDF_HTTP_TIMEOUT = 25        # segundos por PDF (suelen ser más pesados)
HTTP_RETRIES = 2             # reintentos ante fallos transitorios (502/503/timeout)
USER_AGENT = (
    "Mozilla/5.0 (NORTIC-B2-Checker/1.0; +https://ogtic.gob.do)"
)

# --- Playwright (navegador headless) ---
PAGE_TIMEOUT_MS = 25000          # carga primaria con 'load'
PAGE_NETWORKIDLE_MS = 8000       # espera corta extra de 'networkidle' (no bloquea si falla)
PAGE_SETTLE_MS = 1000            # asentamiento tras la carga para que el JS pinte el menú

# --- PDFs ---
MAX_PDFS = 10                # nº máximo de PDFs auditados por página
PDF_MAX_BYTES = 40 * 1024 * 1024   # tope de descarga (40 MB) para no agotar memoria
PDF_MAX_PAGES = 30           # solo se extrae texto de las primeras N páginas
MIN_OCR_CHARS = 100          # < esto = prácticamente sin texto (imagen/escaneo sin OCR)
MIN_OCR_QUALITY = 0.45       # ratio de caracteres legibles bajo el cual se sospecha OCR malo
OCR_GARBAGE_RATIO = 0.20     # proporción de caracteres de reemplazo/control que confirma basura
OCR_SAMPLE_CHARS = 3000      # muestra de texto usada para evaluar la calidad

# --- Navegación por teclado ---
MAX_TRIGGERS_TO_SIMULATE = 5     # nº de submenús que se prueban empíricamente con el teclado
SUBMENU_OPEN_WAIT_MS = 400       # espera tras pulsar Espacio / enfocar
ESCAPE_WAIT_MS = 300             # espera tras pulsar Escape

# --- Presentación del reporte ---
MAX_EXAMPLES = 3             # ejemplos concretos mostrados por hallazgo agregado
MAX_REPORT_LINES = 8         # líneas máximas impresas por criterio en consola
