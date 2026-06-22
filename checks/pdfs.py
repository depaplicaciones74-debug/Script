import io
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

from config import (
    MAX_PDFS, PDF_HTTP_TIMEOUT, PDF_MAX_BYTES, PDF_MAX_PAGES,
    MIN_OCR_CHARS, MIN_OCR_QUALITY, OCR_GARBAGE_RATIO, OCR_SAMPLE_CHARS,
)
from utils import make_session

try:
    import pdfplumber
    HAS_PDFPLUMBER = True
except ImportError:
    HAS_PDFPLUMBER = False

try:
    from pypdf import PdfReader
    HAS_PYPDF = True
except ImportError:
    HAS_PYPDF = False

# Caracteres "legibles": letras (cualquier idioma vía isalpha), dígitos, espacios
# y signos de puntuación/tipografía comunes. Antes solo se contaban letras y unos
# pocos signos, lo que marcaba como "OCR malo" PDFs legítimos llenos de números,
# fechas, %, $, guiones o comillas tipográficas.
_PUNCT = set(' .,;:!?¿¡()[]{}-–—/\\@#%&*+=<>"\'«»“”‘’|°ºª…\n\t\r')


def _ocr_metrics(text: str):
    """Devuelve (ratio_legible, ratio_basura) sobre una muestra del texto."""
    if not text:
        return 0.0, 1.0
    sample = text[:OCR_SAMPLE_CHARS]
    valid = 0
    garbage = 0
    for c in sample:
        if c == '�' or (ord(c) < 32 and c not in '\n\t\r') or (0xE000 <= ord(c) <= 0xF8FF):
            garbage += 1
        elif c.isalnum() or c in _PUNCT:
            valid += 1
    n = len(sample)
    return valid / n, garbage / n


def find_pdf_links(soup: BeautifulSoup, base_url: str) -> list:
    seen = set()
    links = []
    for a in soup.find_all('a', href=True):
        href = a['href'].strip()
        # Ignora query/fragment al comparar: capta '/doc.pdf?v=2', '/x.PDF#p3', etc.
        path = urlparse(href).path.lower()
        if path.endswith('.pdf'):
            full_url = urljoin(base_url, href)
            if full_url not in seen:
                seen.add(full_url)
                links.append(full_url)
    return links


def _download(session, pdf_url: str):
    """Descarga con tope de tamaño. Devuelve (bytes, error_message)."""
    try:
        resp = session.get(pdf_url, timeout=PDF_HTTP_TIMEOUT, stream=True)
        resp.raise_for_status()
        clen = resp.headers.get('Content-Length')
        if clen and int(clen) > PDF_MAX_BYTES:
            return None, f'PDF demasiado grande para auditar ({int(clen) // (1024*1024)} MB)'
        buf = io.BytesIO()
        total = 0
        for chunk in resp.iter_content(chunk_size=65536):
            if not chunk:
                continue
            total += len(chunk)
            if total > PDF_MAX_BYTES:
                return None, f'PDF demasiado grande para auditar (>{PDF_MAX_BYTES // (1024*1024)} MB)'
            buf.write(chunk)
        return buf.getvalue(), None
    except Exception as e:
        return None, f'No se pudo descargar: {str(e)[:80]}'


def _check_single_pdf(session, pdf_url: str) -> list:
    findings = []
    raw, err = _download(session, pdf_url)
    if raw is None:
        findings.append({
            'type': 'ERROR' if err and 'descargar' in err else 'ADVERTENCIA',
            'criterion': 'C2-pdfs', 'message': err, 'url': pdf_url,
        })
        return findings

    has_text = False

    if HAS_PDFPLUMBER:
        try:
            with pdfplumber.open(io.BytesIO(raw)) as pdf:
                pages = pdf.pages[:PDF_MAX_PAGES]
                all_text = ''.join((p.extract_text() or '') for p in pages)

            char_count = len(all_text.strip())
            if char_count < MIN_OCR_CHARS:
                findings.append({
                    'type': 'FALLA', 'criterion': 'C2-pdfs',
                    'message': f'Casi sin texto extraíble ({char_count} caracteres) — probablemente PDF de imagen/escaneado sin capa de texto; los lectores de pantalla no podrán leerlo',
                    'url': pdf_url,
                })
                return findings

            has_text = True
            quality, garbage = _ocr_metrics(all_text)
            if garbage >= OCR_GARBAGE_RATIO:
                findings.append({
                    'type': 'FALLA', 'criterion': 'C2-pdfs',
                    'message': f'Texto extraído con mucha "basura" ({garbage:.0%} caracteres ilegibles) — OCR defectuoso que el lector leerá incorrectamente',
                    'url': pdf_url,
                })
            elif quality < MIN_OCR_QUALITY:
                findings.append({
                    'type': 'ADVERTENCIA', 'criterion': 'C2-pdfs',
                    'message': f'Calidad de texto baja (ratio legible {quality:.0%}) — posible OCR imperfecto; conviene revisar manualmente',
                    'url': pdf_url,
                })
        except Exception as e:
            findings.append({
                'type': 'ERROR', 'criterion': 'C2-pdfs',
                'message': f'Error leyendo texto del PDF: {str(e)[:80]}', 'url': pdf_url,
            })

    # La estructura de tags se puede inspeccionar aunque no se haya extraído texto.
    if HAS_PYPDF:
        try:
            reader = PdfReader(io.BytesIO(raw))
            catalog = reader.trailer.get('/Root', {})
            mark_info = catalog.get('/MarkInfo', None)
            struct_tree = catalog.get('/StructTreeRoot', None)
            marked = bool(mark_info.get('/Marked', False)) if mark_info else False
            has_tags = marked and (struct_tree is not None)

            if has_text and not has_tags:
                findings.append({
                    'type': 'FALLA', 'criterion': 'C2-pdfs',
                    'message': 'PDF con texto pero SIN tags de accesibilidad (no etiquetado) — incumple WCAG 1.3.1; el lector no puede navegar por estructura ni garantizar el orden de lectura',
                    'url': pdf_url,
                })
        except Exception as e:
            findings.append({
                'type': 'ADVERTENCIA', 'criterion': 'C2-pdfs',
                'message': f'No se pudo verificar estructura de tags: {str(e)[:80]}', 'url': pdf_url,
            })

    return findings


def check_pdfs(soup: BeautifulSoup, base_url: str) -> list:
    findings = []
    pdf_links = find_pdf_links(soup, base_url)
    if not pdf_links:
        return findings

    if not HAS_PDFPLUMBER and not HAS_PYPDF:
        findings.append({
            'type': 'ERROR', 'criterion': 'C2-pdfs',
            'message': f'Se encontraron {len(pdf_links)} PDF(s) pero el análisis está deshabilitado: faltan las librerías pdfplumber y pypdf (pip install pdfplumber pypdf)',
        })
        return findings

    if len(pdf_links) > MAX_PDFS:
        findings.append({
            'type': 'ADVERTENCIA', 'criterion': 'C2-pdfs',
            'message': f'Se encontraron {len(pdf_links)} PDFs; solo se auditaron los primeros {MAX_PDFS}. Los demás NO fueron analizados.',
        })

    session = make_session()
    for url in pdf_links[:MAX_PDFS]:
        findings.extend(_check_single_pdf(session, url))
    return findings
