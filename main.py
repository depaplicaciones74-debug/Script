import argparse
import asyncio
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

# Forzar salida UTF-8 para que los símbolos del reporte se vean en Windows.
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

from bs4 import BeautifulSoup
from urllib.parse import urlparse
from datetime import datetime

from config import (
    HTTP_TIMEOUT, PAGE_TIMEOUT_MS, PAGE_NETWORKIDLE_MS, PAGE_SETTLE_MS,
)
from utils import make_session
from checks.images import check_images
from checks.pdfs import check_pdfs
from report import print_report, save_json

log = logging.getLogger('nortic')


def make_soup(html: str) -> BeautifulSoup:
    """BeautifulSoup con fallback de parser: lxml puede faltar en Windows."""
    try:
        return BeautifulSoup(html, 'lxml')
    except Exception:
        log.warning('lxml no disponible; usando html.parser (más lento)')
        return BeautifulSoup(html, 'html.parser')


def fetch_static_html(url: str):
    """Descarga el HTML sin renderizar (con reintentos). None ante fallo."""
    try:
        resp = make_session().get(url, timeout=HTTP_TIMEOUT)
        resp.raise_for_status()
        return resp.text
    except Exception as e:
        log.error('No se pudo acceder a la URL: %s', e)
        return None


async def _goto(page, url: str) -> bool:
    """Carga la página priorizando 'load' y un networkidle breve y opcional."""
    try:
        await page.goto(url, wait_until='load', timeout=PAGE_TIMEOUT_MS)
    except Exception:
        try:
            await page.goto(url, wait_until='domcontentloaded', timeout=PAGE_TIMEOUT_MS)
        except Exception as e:
            log.error('No se pudo cargar la página en el navegador: %s', e)
            return False
    try:
        await page.wait_for_load_state('networkidle', timeout=PAGE_NETWORKIDLE_MS)
    except Exception:
        pass  # sitios con analytics/polling nunca quedan idle; no es un error
    return True


async def run_browser_checks(url: str):
    """Ejecuta los checks de navegador y devuelve (findings, html_renderizado).

    html_renderizado es el DOM post-JS (page.content()), que se reutiliza para
    los checks estáticos de imágenes/PDFs — así los 6 criterios analizan el mismo
    contenido que ve el usuario, no el HTML inicial sin JavaScript.
    """
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        log.warning('Playwright no está instalado; se omiten C3/C5/C6. '
                    'Instálalo con: pip install playwright && playwright install chromium')
        return [], None

    from checks.hidden_text import check_hidden_text
    from checks.reading_order import check_reading_order
    from checks.keyboard_nav import check_keyboard_nav

    findings = []
    html = None
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            if not await _goto(page, url):
                return [], None
            await page.wait_for_timeout(PAGE_SETTLE_MS)

            steps = [
                ('Texto visible percibido por lectores (C3)', check_hidden_text),
                ('Orden de lectura / árbol de accesibilidad (C5)', check_reading_order),
                ('Navegación por teclado del menú (C6)', check_keyboard_nav),
            ]
            for label, fn in steps:
                log.info('Analizando: %s', label)
                try:
                    findings.extend(await fn(page))
                except Exception as e:
                    log.error('Error en "%s": %s', label, e)
                    findings.append({'type': 'ERROR', 'criterion': 'other',
                                     'message': f'Error interno en {label}: {str(e)[:120]}'})

            try:
                html = await page.content()
            except Exception as e:
                log.error('No se pudo obtener el HTML renderizado: %s', e)
        finally:
            await browser.close()
    return findings, html


def run_static_checks(soup: BeautifulSoup, url: str) -> list:
    findings = []
    log.info('Analizando: Imágenes y etiquetas (C1, C4)')
    findings.extend(check_images(soup))
    log.info('Analizando: PDFs enlazados (C2)')
    findings.extend(check_pdfs(soup, url))
    return findings


def normalize_url(url: str) -> str:
    url = (url or '').strip()
    if url and not url.startswith('http'):
        url = 'https://' + url
    return url


def analyze(url: str, no_browser: bool = False) -> list:
    """Orquesta los checks y devuelve la lista de hallazgos.

    Reutilizado por la CLI (main) y por la interfaz web (webapp). Prefiere el
    DOM renderizado por Playwright; si no hay navegador, usa el HTML sin renderizar.
    Lanza RuntimeError si no se puede analizar por ningún método.
    """
    browser_findings, rendered_html = [], None
    if not no_browser:
        browser_findings, rendered_html = asyncio.run(run_browser_checks(url))

    if rendered_html is not None:
        soup = make_soup(rendered_html)
    else:
        if not no_browser:
            log.warning('Usando HTML sin renderizar (el navegador no aportó DOM)')
        static_html = fetch_static_html(url)
        soup = make_soup(static_html) if static_html is not None else None

    static_findings = run_static_checks(soup, url) if soup is not None else []

    if soup is None and not browser_findings:
        raise RuntimeError('No se pudo analizar la página por ningún método '
                           '(la URL no respondió o no se pudo cargar).')

    return static_findings + browser_findings


def parse_args():
    parser = argparse.ArgumentParser(
        prog='nortic_checker',
        description='Audita una URL contra criterios NORTIC B2 / WCAG 2.1 AA.')
    parser.add_argument('url', help='URL de la página a auditar')
    parser.add_argument('--no-browser', action='store_true',
                        help='Omitir Playwright (solo C1/C2/C4 sobre HTML sin renderizar)')
    parser.add_argument('-o', '--output', metavar='RUTA',
                        help='Ruta del reporte JSON (por defecto se autogenera)')
    parser.add_argument('--json-only', action='store_true',
                        help='No imprimir el reporte de texto, solo guardar el JSON')
    return parser.parse_args()


def main():
    args = parse_args()
    logging.basicConfig(level=logging.INFO, format='  %(message)s', stream=sys.stderr)

    url = normalize_url(args.url)
    log.info('Analizando: %s', url)

    try:
        all_findings = analyze(url, no_browser=args.no_browser)
    except RuntimeError as e:
        log.error('%s', e)
        sys.exit(1)

    if not args.json_only:
        print_report(url, all_findings)

    if args.output:
        json_path = args.output
    else:
        domain = urlparse(url).netloc.replace('.', '-').replace(':', '-')
        date_str = datetime.now().strftime('%Y%m%d-%H%M')
        json_path = os.path.join(os.path.dirname(__file__), f'reporte-{domain}-{date_str}.json')

    save_json(url, all_findings, json_path)
    log.info('Reporte JSON guardado en: %s', json_path)


if __name__ == '__main__':
    main()
