import json
from datetime import datetime
from collections import defaultdict

from config import MAX_REPORT_LINES

CRITERIA = {
    'C1-alt-text':      'Imágenes con texto alternativo',
    'C2-pdfs':          'PDFs accesibles (OCR y estructura)',
    'C3-hidden-text':   'Texto visible percibido por lectores',
    'C4-labels':        'Labels en elementos interactivos',
    'C5-reading-order': 'Orden de lectura',
    'C6-keyboard-nav':  'Navegación por teclado (Espacio/menú)',
}

TYPE_ICON = {
    'FALLA':       '✗',
    'ADVERTENCIA': '⚠',
    'OK':          '✓',
    'ERROR':       '!',
    'INFO':        'ℹ',
}

# Tipos que hacen que un criterio NO se considere superado. Un INFO (p.ej.
# "no hay submenús") o un ERROR (fallo de red) no son incumplimientos de
# accesibilidad y por tanto no deben tumbar el criterio.
BLOCKING_TYPES = ('FALLA', 'ADVERTENCIA')

LINE = '─' * 65


def _group(findings: list) -> dict:
    grouped = defaultdict(list)
    for f in findings:
        grouped[f.get('criterion', 'other')].append(f)
    return grouped


def _criterion_passes(items: list) -> bool:
    return not any(f.get('type') in BLOCKING_TYPES for f in items)


def _header_for(items: list):
    """Devuelve (icono+texto) según el tipo más severo presente."""
    types = {f.get('type') for f in items}
    if 'FALLA' in types:
        return '✗ FALLA '
    if 'ADVERTENCIA' in types:
        return '⚠ AVISO '
    if 'ERROR' in types:
        return '! ERROR '
    return 'ℹ INFO  '


def summarize(findings: list) -> dict:
    grouped = _group(findings)
    passed = sum(1 for c in CRITERIA if _criterion_passes(grouped.get(c, [])))
    return {
        'fallas': sum(1 for f in findings if f.get('type') == 'FALLA'),
        'advertencias': sum(1 for f in findings if f.get('type') == 'ADVERTENCIA'),
        'errores': sum(1 for f in findings if f.get('type') == 'ERROR'),
        'criterios_ok': passed,
        'total_criterios': len(CRITERIA),
    }


def print_report(url: str, findings: list) -> None:
    grouped = _group(findings)
    s = summarize(findings)
    now = datetime.now().strftime('%Y-%m-%d %H:%M')

    print()
    print('=' * 65)
    print('  NORTIC B2 / WCAG 2.1 AA — Reporte de Accesibilidad')
    print('=' * 65)
    print(f'  URL:       {url}')
    print(f'  Fecha:     {now}')
    print(f'  Resultado: {s["fallas"]} fallas  |  {s["advertencias"]} advertencias  |  '
          f'{s["criterios_ok"]}/{s["total_criterios"]} criterios OK')
    print('=' * 65)

    for key, label in CRITERIA.items():
        items = grouped.get(key, [])
        if not items:
            print(f'\n  ✓ OK    {label}')
            continue

        if _criterion_passes(items):
            # Solo INFO/ERROR: el criterio se cumple, pero mostramos las notas.
            print(f'\n  ✓ OK    {label}')
        else:
            print(f'\n  {_header_for(items)} {label}')

        shown = 0
        for f in items:
            if shown >= MAX_REPORT_LINES:
                print(f'         ... y {len(items) - shown} más (ver reporte JSON)')
                break
            icon = TYPE_ICON.get(f.get('type'), '?')
            print(f'  {icon} {f["message"]}')
            for detail_key in ('src', 'url', 'context', 'element'):
                val = f.get(detail_key)
                if val and val != url:
                    print(f'    └─ {str(val)[:100]}')
            shown += 1

    print()
    print(LINE)
    print(f'  Criterios superados: {s["criterios_ok"]}/{s["total_criterios"]}')
    print(LINE)
    print()


def save_json(url: str, findings: list, path: str) -> None:
    report = {
        'url': url,
        'date': datetime.now().isoformat(),
        'summary': summarize(findings),
        'findings': findings,
    }
    with open(path, 'w', encoding='utf-8') as fp:
        json.dump(report, fp, ensure_ascii=False, indent=2)
    return path
