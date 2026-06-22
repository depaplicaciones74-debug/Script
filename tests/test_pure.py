"""Tests de las funciones puras (sin red ni navegador)."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from bs4 import BeautifulSoup

from utils import fmt_examples, has_accessible_name
from report import summarize
from checks.pdfs import find_pdf_links, _ocr_metrics
from checks.images import check_images


def soup(html):
    return BeautifulSoup(html, 'html.parser')


# --- utils.fmt_examples ---
def test_fmt_examples_short():
    assert fmt_examples(['a', 'b']) == '"a", "b"'


def test_fmt_examples_truncates():
    assert fmt_examples(['a', 'b', 'c', 'd', 'e'], n=3) == '"a", "b", "c" ... y 2 más'


# --- utils.has_accessible_name ---
def test_accessible_name_from_text():
    assert has_accessible_name(soup('<a>Inicio</a>').a) is True


def test_accessible_name_from_aria_label():
    assert has_accessible_name(soup('<a aria-label="Buscar"><i></i></a>').a) is True


def test_no_accessible_name():
    assert has_accessible_name(soup('<a><i class="fa-home"></i></a>').a) is False


# --- pdfs.find_pdf_links ---
def test_find_pdf_links_variants():
    html = '''
      <a href="/a.pdf">a</a>
      <a href="https://x.gob.do/b.PDF?v=2">b</a>
      <a href="/c.pdf#page=3">c</a>
      <a href="/a.pdf">dup</a>
      <a href="/no.html">no</a>
    '''
    links = find_pdf_links(soup(html), 'https://x.gob.do/')
    assert 'https://x.gob.do/a.pdf' in links
    assert any(l.endswith('b.PDF?v=2') or 'b.PDF' in l for l in links)
    assert any('c.pdf' in l for l in links)
    assert not any('no.html' in l for l in links)
    # deduplicado
    assert sum(1 for l in links if l.endswith('/a.pdf')) == 1


# --- pdfs._ocr_metrics ---
def test_ocr_metrics_clean_text():
    quality, garbage = _ocr_metrics('El presupuesto 2026 asciende a RD$1,250.00 (decreto 45-26).')
    assert quality > 0.9
    assert garbage < 0.05


def test_ocr_metrics_garbage():
    quality, garbage = _ocr_metrics('���\x01\x02��' * 20)
    assert garbage > 0.2


# --- images.check_images ---
def test_image_without_alt_is_fallo():
    findings = check_images(soup('<img src="/x.jpg">'))
    assert any(f['type'] == 'FALLA' and 'sin atributo alt' in f['message'] for f in findings)


def test_decorative_alt_empty_is_ok():
    findings = check_images(soup('<p>texto</p><img src="/line.png" alt="">'))
    assert findings == []  # decorativa válida, sin hallazgos


def test_icon_link_with_aria_label_not_flagged():
    # Patrón accesible: enlace con aria-label e ícono oculto -> NO debe ser falla.
    html = '<a href="/" aria-label="Inicio"><i class="fa-home" aria-hidden="true"></i></a>'
    findings = check_images(soup(html))
    assert findings == []


def test_icon_only_link_without_name_is_fallo():
    html = '<a href="/x"><i class="fa-twitter"></i></a>'
    findings = check_images(soup(html))
    assert any(f['type'] == 'FALLA' for f in findings)


def test_generic_alt_is_warning():
    findings = check_images(soup('<img src="/x.jpg" alt="imagen">'))
    assert any(f['type'] == 'ADVERTENCIA' for f in findings)


# --- report.summarize ---
def test_summarize_info_does_not_break_criterion():
    findings = [{'type': 'INFO', 'criterion': 'C6-keyboard-nav', 'message': 'x'}]
    s = summarize(findings)
    assert s['criterios_ok'] == 6  # un INFO no tumba el criterio


def test_summarize_fallo_breaks_criterion():
    findings = [{'type': 'FALLA', 'criterion': 'C1-alt-text', 'message': 'x'}]
    s = summarize(findings)
    assert s['criterios_ok'] == 5
    assert s['fallas'] == 1
