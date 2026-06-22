"""Criterio 5 (C5): orden de lectura.

Combina:
- Estructura: idioma de la página, jerarquía de encabezados, tabindex, landmarks, skip link.
- Orden real: el árbol de accesibilidad (page.accessibility.snapshot(), lo que recorre
  un lector como Windows Narrator) y la detección de reordenamientos por CSS
  (propiedad `order`, `flex-direction: *-reverse`) que rompen la secuencia lógica.
"""
from utils import js


async def check_reading_order(page) -> list:
    findings = []

    # --- Idioma de la página (WCAG 3.1.1) ---
    lang = await page.evaluate("() => document.documentElement.getAttribute('lang')")
    if not lang or not lang.strip():
        findings.append({
            'type': 'FALLA', 'criterion': 'C5-reading-order',
            'message': 'La página no declara idioma (atributo lang en <html>) — el lector de pantalla usará la voz/pronunciación incorrecta',
        })

    # --- Jerarquía de encabezados ---
    findings.extend(await page.evaluate(js(r"""
        const results = [];
        const headings = Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6'))
            .filter(h => isShown(h));
        if (headings.length === 0) {
            results.push({ type: 'FALLA', criterion: 'C5-reading-order',
                message: 'La página no tiene encabezados (h1-h6) visibles — el lector no puede navegar por secciones' });
            return results;
        }
        const h1s = headings.filter(h => h.tagName === 'H1');
        if (h1s.length === 0)
            results.push({ type: 'FALLA', criterion: 'C5-reading-order',
                message: 'La página no tiene un H1 principal' });
        else if (h1s.length > 1)
            results.push({ type: 'ADVERTENCIA', criterion: 'C5-reading-order',
                message: 'La página tiene ' + h1s.length + ' elementos H1 — debería tener solo uno' });

        const levels = headings.map(h => parseInt(h.tagName[1]));
        const jumps = [];
        for (let i = 1; i < levels.length; i++)
            if (levels[i] > levels[i-1] + 1)
                jumps.push('H' + levels[i-1] + '→H' + levels[i] + ' ("' + headings[i].textContent.trim().substring(0,40) + '")');
        if (jumps.length)
            results.push({ type: 'ADVERTENCIA', criterion: 'C5-reading-order',
                message: jumps.length + ' salto(s) en la jerarquía de encabezados',
                context: fmtList(jumps, 3) });
        return results;
    """)))

    # --- tabindex positivo ---
    tab = await page.evaluate(js(r"""
        const off = [];
        document.querySelectorAll('[tabindex]').forEach(el => {
            const v = parseInt(el.getAttribute('tabindex'));
            if (v > 0) off.push(el.tagName.toLowerCase() + '[tabindex=' + v + ']');
        });
        return off.length ? { type:'ADVERTENCIA', criterion:'C5-reading-order',
            message: off.length + ' elemento(s) con tabindex positivo — rompen el orden natural de tabulación',
            context: fmtList(off, 3) } : null;
    """))
    if tab:
        findings.append(tab)

    # --- Reordenamiento por CSS (order / flex-direction reverse) ---
    css_order = await page.evaluate(js(r"""
        const reordered = [];
        const reversed = [];
        document.querySelectorAll('*').forEach(el => {
            const s = getComputedStyle(el);
            if ((s.display === 'flex' || s.display === 'grid') &&
                /(row|column)-reverse/.test(s.flexDirection)) {
                if (isShown(el)) reversed.push(el.tagName.toLowerCase() + '.' + (el.className || '').toString().split(' ')[0]);
            }
            const o = parseInt(s.order);
            if (o && o !== 0 && isShown(el)) reordered.push(el.tagName.toLowerCase());
        });
        const out = [];
        if (reversed.length)
            out.push({ type:'ADVERTENCIA', criterion:'C5-reading-order',
                message: reversed.length + ' contenedor(es) con flex-direction *-reverse — el orden visual difiere del orden del DOM que lee el lector',
                context: fmtList([...new Set(reversed)], 3) });
        if (reordered.length)
            out.push({ type:'ADVERTENCIA', criterion:'C5-reading-order',
                message: reordered.length + ' elemento(s) con CSS order≠0 — reordenan visualmente respecto al orden de lectura del DOM',
                context: fmtList([...new Set(reordered)], 3) });
        return out;
    """))
    findings.extend(css_order)

    # --- Landmarks ---
    findings.extend(await page.evaluate(js(r"""
        const results = [];
        if (!document.querySelector('main, [role="main"]'))
            results.push({ type:'ADVERTENCIA', criterion:'C5-reading-order',
                message:'Sin <main> ni role="main" — el lector no puede saltar directo al contenido principal' });
        const hasNav = Array.from(document.querySelectorAll('nav,[role="navigation"]')).some(n => n.querySelector('li,a'));
        if (!hasNav)
            results.push({ type:'ADVERTENCIA', criterion:'C5-reading-order',
                message:'Sin <nav> de navegación — el menú no está marcado como región de navegación' });
        if (!document.querySelector('header,[role="banner"]'))
            results.push({ type:'ADVERTENCIA', criterion:'C5-reading-order', message:'Sin <header> ni role="banner"' });
        if (!document.querySelector('footer,[role="contentinfo"]'))
            results.push({ type:'ADVERTENCIA', criterion:'C5-reading-order', message:'Sin <footer> ni role="contentinfo"' });
        return results;
    """)))

    # --- Skip link (WCAG 2.4.1) — busca en los primeros enlaces, no solo el primero;
    #     y reconoce que los landmarks también satisfacen el bypass. ---
    skip = await page.evaluate(js(r"""
        const pat = /(skip|saltar|ir al contenido|ir directamente|contenido principal|jump to)/i;
        const candidates = Array.from(document.querySelectorAll('a[href^="#"], button')).slice(0, 12);
        let found = false;
        for (const el of candidates) {
            const txt = el.textContent || '';
            const href = el.getAttribute('href') || '';
            const target = href.startsWith('#') && href.length > 1 ? document.getElementById(href.slice(1)) : null;
            if (pat.test(txt) || (target && pat.test(txt))) { found = true; break; }
        }
        if (found) return null;
        const hasMain = !!document.querySelector('main, [role="main"]');
        return {
            type: hasMain ? 'INFO' : 'ADVERTENCIA',
            criterion: 'C5-reading-order',
            message: hasMain
                ? 'No se detectó un "skip link" explícito, pero existe <main>: el bypass de bloques (WCAG 2.4.1) se satisface vía landmarks'
                : 'No se detectó "skip link" ni <main> — los usuarios de teclado deben tabular por todo el menú para llegar al contenido'
        };
    """))
    if skip:
        findings.append(skip)

    # --- Árbol de accesibilidad: lo que realmente recorre un lector de pantalla ---
    # La API page.accessibility fue retirada de Playwright; se usa el árbol AX vía
    # Chrome DevTools Protocol (Accessibility.getFullAXTree), que es justo lo que
    # consumen las tecnologías de asistencia (NVDA/JAWS/Narrator).
    ax_nodes = None
    try:
        cdp = await page.context.new_cdp_session(page)
        await cdp.send('Accessibility.enable')
        ax = await cdp.send('Accessibility.getFullAXTree')
        ax_nodes = ax.get('nodes', [])
        await cdp.detach()
    except Exception:
        ax_nodes = None

    if ax_nodes is not None:
        non_ignored = [n for n in ax_nodes if not n.get('ignored')]
        seq = []
        for n in non_ignored:
            role = (n.get('role') or {}).get('value')
            name = ((n.get('name') or {}).get('value') or '').strip()
            if name and role not in ('none', 'generic', 'InlineTextBox'):
                seq.append(f'{role}: "{name[:30]}"')

        findings.append({
            'type': 'INFO', 'criterion': 'C5-reading-order',
            'message': f'El lector de pantalla recorre {len(non_ignored)} nodos accesibles (árbol AX, lo que "oye" Narrator). Primeros elementos anunciados:',
            'context': ' | '.join(seq[:6]) if seq else '(sin elementos con nombre expuestos)',
        })

        # Señal de alerta: árbol muy pequeño frente a una página con bastante texto
        # visible suele indicar grandes regiones ocultas al lector (aria-hidden masivo).
        visible_blocks = await page.evaluate(js(r"""
            let n = 0;
            document.querySelectorAll('p,li,h1,h2,h3,h4,h5,h6,td').forEach(el => {
                if (isShown(el) && !el.closest('[aria-hidden="true"]') && el.textContent.trim().length > 20) n++;
            });
            return n;
        """))
        if visible_blocks > 15 and len(non_ignored) < 8:
            findings.append({
                'type': 'ADVERTENCIA', 'criterion': 'C5-reading-order',
                'message': f'El árbol de accesibilidad expone muy pocos nodos ({len(non_ignored)}) frente a {visible_blocks} bloques de texto visibles — gran parte del contenido podría estar oculta a los lectores de pantalla',
            })

    return findings
