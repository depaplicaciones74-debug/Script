"""Criterio 3 (C3): texto que el usuario VE en pantalla pero el lector de
pantalla NO anuncia.

El caso real es texto computacionalmente visible marcado con aria-hidden="true"
(o dentro de un ancestro con aria-hidden) que NO está disponible de forma
accesible en otra parte. aria-hidden sobre contenido duplicado en otra zona
accesible es una técnica VÁLIDA, así que se suprime para evitar falsos positivos.
"""
from utils import js


async def check_hidden_text(page) -> list:
    findings = []

    aria_findings = await page.evaluate(js(r"""
        const results = [];

        // 1) Conjunto de textos disponibles para el lector (NO aria-hidden, visibles).
        const accessibleTexts = new Set();
        document.querySelectorAll('p,h1,h2,h3,h4,h5,h6,li,td,th,span,a,button,figcaption,dd,dt')
            .forEach(el => {
                if (el.closest('[aria-hidden="true"]')) return;
                if (!isShown(el)) return;
                const t = normText(el.textContent);
                if (t.length >= 8) accessibleTexts.add(t);
            });

        // 2) Elementos con aria-hidden="true". Reportamos solo el ancestro más alto
        //    (si su padre ya es aria-hidden, lo omitimos) para no duplicar.
        const reported = new Set();
        document.querySelectorAll('[aria-hidden="true"]').forEach(el => {
            const parentHidden = el.parentElement && el.parentElement.closest('[aria-hidden="true"]');
            if (parentHidden) return;                 // el ancestro ya cubre este nodo
            if (!isShown(el)) return;                 // no visible para el vidente -> fuera de C3
            const text = el.textContent.trim();
            if (text.length < 15) return;             // íconos/etiquetas cortas: ignorar
            const norm = normText(text);
            if (reported.has(norm)) return;
            // Si el mismo texto está disponible para el lector en otra parte, es uso válido.
            if (accessibleTexts.has(norm)) return;
            reported.add(norm);

            const prev = el.previousElementSibling;
            const nearHeading = prev && /^H[1-6]$/.test(prev.tagName);
            results.push({
                type: 'ADVERTENCIA',
                criterion: 'C3-hidden-text',
                message: (nearHeading ? 'Texto visible tras un encabezado ' : 'Bloque de texto visible ') +
                    'con aria-hidden="true" que el lector de pantalla NO anuncia: "' +
                    text.substring(0, 90) + (text.length > 90 ? '...' : '') + '"',
                context: nearHeading ? ('Encabezado previo: "' + prev.textContent.trim().substring(0, 50) + '"') : ''
            });
        });

        return results.slice(0, 15);
    """))
    findings.extend(aria_findings)

    # Texto sustancial en pseudo-elementos ::before/::after de encabezados.
    # Solo se advierte si parece TEXTO (varias letras) y no está ya en el heading;
    # los glifos decorativos / iconos CSS / símbolos se ignoran.
    pseudo_findings = await page.evaluate(js(r"""
        const results = [];
        document.querySelectorAll('h1,h2,h3,h4,h5,h6').forEach(h => {
            const headingText = normText(h.textContent);
            ['::before', '::after'].forEach(pe => {
                let c = getComputedStyle(h, pe).content;
                if (!c || c === 'none' || c === 'normal') return;
                c = c.replace(/^["']|["']$/g, '');
                const letters = (c.match(/[a-zA-ZáéíóúñüÁÉÍÓÚÑÜ]/g) || []).length;
                const words = c.trim().split(/\s+/).filter(w => w.length > 1);
                // Requiere texto real: >=4 letras y al menos 2 "palabras", no un glifo suelto.
                if (letters >= 4 && words.length >= 2 && !headingText.includes(normText(c))) {
                    results.push({
                        type: 'ADVERTENCIA',
                        criterion: 'C3-hidden-text',
                        message: 'Encabezado "' + h.textContent.trim().substring(0, 50) +
                            '" añade texto vía pseudo-elemento CSS (' + pe + ': "' + c.substring(0, 40) +
                            '") que el lector de pantalla puede no anunciar'
                    });
                }
            });
        });
        return results.slice(0, 8);
    """))
    findings.extend(pseudo_findings)

    return findings
