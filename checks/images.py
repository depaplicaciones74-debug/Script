import re
from bs4 import BeautifulSoup

from utils import fmt_examples, has_accessible_name

GENERIC_ALT_VALUES = {
    "imagen", "foto", "image", "img", "photo", "picture",
    "banner", "1", "2", "3", "undefined", "null", ".", "icon",
}
ICON_CLASS_RE = re.compile(r'\b(fa-|bi-|icon-|glyphicon-|material-icons)', re.I)


def _img_has_name(img):
    """¿La <img> aporta nombre por sí misma (alt no vacío, aria-label o title)?"""
    alt = img.get('alt')
    if alt is not None and alt.strip():
        return True
    for attr in ('aria-label', 'aria-labelledby', 'title'):
        if (img.get(attr) or '').strip():
            return True
    return False


def check_images(soup: BeautifulSoup) -> list:
    findings = []

    no_alt = []
    no_name_links = []
    bad_decorative = []
    generic_alt = []

    for img in soup.find_all('img'):
        src = (img.get('src', '') or '').split('/')[-1][:80]
        alt = img.get('alt')
        aria_hidden = img.get('aria-hidden', '').lower() == 'true'
        role = img.get('role', '').lower()
        is_decorative = aria_hidden or role in ('presentation', 'none') or (alt is not None and alt.strip() == '')
        interactive_parent = img.find_parent(['a', 'button'])

        # Un enlace/botón que contiene la imagen está "sin nombre" solo si NO tiene
        # texto NI aria-label/aria-labelledby/title, y la imagen tampoco aporta nombre.
        parent_unnamed = bool(interactive_parent) and not has_accessible_name(interactive_parent)

        if is_decorative:
            if parent_unnamed and not _img_has_name(img):
                bad_decorative.append(src)
            continue

        if alt is None:
            if interactive_parent and parent_unnamed:
                # Enlace/botón sin nombre cuyo único contenido es esta imagen.
                no_name_links.append(src)
            else:
                # Imagen a la que le falta el atributo alt.
                no_alt.append(src)
        elif alt.strip().lower() in GENERIC_ALT_VALUES:
            generic_alt.append(alt.strip())

    if no_alt:
        findings.append({
            'type': 'FALLA', 'criterion': 'C1-alt-text',
            'message': f'{len(no_alt)} imagen(es) sin atributo alt',
            'context': fmt_examples(no_alt),
        })
    if no_name_links:
        findings.append({
            'type': 'FALLA', 'criterion': 'C1-alt-text',
            'message': f'{len(no_name_links)} enlace(s)/botón(es) cuyo único contenido es una imagen sin nombre — el lector dirá "enlace sin nombre"',
            'context': fmt_examples(no_name_links),
        })
    if bad_decorative:
        findings.append({
            'type': 'FALLA', 'criterion': 'C1-alt-text',
            'message': f'{len(bad_decorative)} imagen(es) decorativa(s) dentro de un enlace/botón que tampoco tiene nombre accesible',
            'context': fmt_examples(bad_decorative),
        })
    if generic_alt:
        findings.append({
            'type': 'ADVERTENCIA', 'criterion': 'C1-alt-text',
            'message': f'{len(generic_alt)} imagen(es) con alt no descriptivo',
            'context': fmt_examples(generic_alt),
        })

    # SVG sin nombre accesible
    svgs_no_label = []
    for svg in soup.find_all('svg'):
        if svg.get('aria-hidden', '').lower() == 'true' or svg.get('role', '').lower() in ('presentation', 'none'):
            continue
        if not (svg.find('title') or svg.get('aria-label') or svg.get('aria-labelledby')):
            svgs_no_label.append(svg.get('id', 'sin-id')[:30])
    if svgs_no_label:
        findings.append({
            'type': 'FALLA', 'criterion': 'C1-alt-text',
            'message': f'{len(svgs_no_label)} SVG(s) sin <title>, aria-label ni aria-labelledby',
            'context': fmt_examples(svgs_no_label),
        })

    # role="img" sin nombre
    role_img_no_label = sum(
        1 for el in soup.find_all(attrs={'role': 'img'})
        if not ((el.get('aria-label') or '').strip() or (el.get('aria-labelledby') or '').strip())
    )
    if role_img_no_label:
        findings.append({
            'type': 'FALLA', 'criterion': 'C4-labels',
            'message': f'{role_img_no_label} elemento(s) con role="img" sin aria-label ni aria-labelledby',
        })

    # Botones sin nombre accesible
    unnamed_buttons = 0
    for btn in soup.find_all('button'):
        if btn.get('aria-hidden', '').lower() == 'true':
            continue
        if not has_accessible_name(btn):
            unnamed_buttons += 1
    if unnamed_buttons:
        findings.append({
            'type': 'FALLA', 'criterion': 'C4-labels',
            'message': f'{unnamed_buttons} botón(es) sin texto visible ni aria-label — el lector dirá "botón sin nombre"',
        })

    # Enlaces cuyo único contenido es un ícono de fuente (<i>/<span> con clase fa-/bi-)
    # y que no tienen nombre accesible: el lector anunciará "enlace sin nombre".
    icon_only_links = []
    for a in soup.find_all('a'):
        if has_accessible_name(a):
            continue
        icons = [c for c in a.find_all(['i', 'span'])
                 if ICON_CLASS_RE.search(' '.join(c.get('class', [])))]
        # Solo si el contenido del enlace es esencialmente el/los ícono(s) y nada de texto
        if icons and not a.find('img'):
            icon_only_links.append((a.get('href') or '#')[:50])
    if icon_only_links:
        findings.append({
            'type': 'FALLA', 'criterion': 'C4-labels',
            'message': f'{len(icon_only_links)} enlace(s) cuyo único contenido es un ícono de fuente sin nombre accesible — añadir aria-label al enlace',
            'context': fmt_examples(icon_only_links),
        })

    return findings
