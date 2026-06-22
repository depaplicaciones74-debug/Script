"""Utilidades compartidas: formateo de ejemplos, sesión HTTP con reintentos,
nombre accesible de elementos y helpers JS reutilizables para los page.evaluate.
"""
import requests
from requests.adapters import HTTPAdapter

try:
    from urllib3.util.retry import Retry
except Exception:  # pragma: no cover - urllib3 siempre viene con requests
    Retry = None

from config import MAX_EXAMPLES, HTTP_RETRIES, USER_AGENT


def fmt_examples(items, n=MAX_EXAMPLES):
    """Formatea una lista como '"a", "b", "c" ... y N más' (lado Python)."""
    items = list(items)
    shown = items[:n]
    body = ', '.join(f'"{x}"' for x in shown)
    extra = len(items) - len(shown)
    if extra > 0:
        body += f' ... y {extra} más'
    return body


def make_session():
    """Sesión requests con reintentos para fallos transitorios (502/503/timeout)."""
    session = requests.Session()
    session.headers.update({'User-Agent': USER_AGENT})
    if Retry is not None:
        retry = Retry(
            total=HTTP_RETRIES,
            backoff_factor=0.5,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=frozenset(['GET', 'HEAD']),
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount('http://', adapter)
        session.mount('https://', adapter)
    return session


def has_accessible_name(tag):
    """¿El elemento bs4 (a/button) tiene un nombre accesible?

    Considera texto visible, aria-label, aria-labelledby y title. Esto evita
    falsos positivos en patrones válidos como
    <a aria-label="Inicio"><i class="fa-home" aria-hidden="true"></i></a>.
    """
    if tag is None:
        return False
    if tag.get_text(strip=True):
        return True
    for attr in ('aria-label', 'aria-labelledby', 'title'):
        if (tag.get(attr) or '').strip():
            return True
    return False


# --- Helpers JS compartidos, inyectados al inicio de cada page.evaluate ---
# isShown: ¿el elemento es realmente visible (no display:none, visibility:hidden,
#          opacity 0, ni fuera de layout)? Sube por los ancestros para descartar
#          un display:none heredado.
# fmtList: equivalente JS de fmt_examples para construir mensajes en el DOM.
JS_HELPERS = r"""
  function isShown(el) {
    if (!el) return false;
    if (el.offsetParent === null && getComputedStyle(el).position !== 'fixed') return false;
    let node = el;
    while (node && node.nodeType === 1) {
      const s = getComputedStyle(node);
      if (s.display === 'none' || s.visibility === 'hidden' || parseFloat(s.opacity || '1') < 0.02)
        return false;
      node = node.parentElement;
    }
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1;
  }
  function fmtList(arr, n) {
    n = n || 3;
    const shown = arr.slice(0, n).map(x => '"' + x + '"').join(', ');
    const extra = arr.length - Math.min(arr.length, n);
    return extra > 0 ? shown + ' ... y ' + extra + ' más' : shown;
  }
  function normText(s) { return (s || '').replace(/\s+/g, ' ').trim().toLowerCase(); }
"""


def js(body: str) -> str:
    """Envuelve un cuerpo JS en una arrow function con los helpers compartidos."""
    return "() => {\n" + JS_HELPERS + "\n" + body + "\n}"
