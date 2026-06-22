"""Criterio 6 (C6): navegación por teclado del menú.

El usuario pidió verificar EMPÍRICAMENTE que los desplegables y sub-menús se
abran con la tecla ESPACIO. Por eso:

1. Análisis estático: localiza el menú, clasifica los disparadores de submenú
   (<button> nativo / <a href="#"> / <a> con URL real / otro) y marca el menú
   que carece de <nav> o de aria-expanded.
2. Prueba empírica (NO depende de aria-expanded): para cada submenú, mide su
   VISIBILIDAD real antes/después de enfocar el disparador y de pulsar Espacio.
   Así se responde directamente la pregunta del usuario, incluso en menús
   WordPress que no usan aria-expanded.
"""
from config import MAX_TRIGGERS_TO_SIMULATE, SUBMENU_OPEN_WAIT_MS, ESCAPE_WAIT_MS
from utils import js, fmt_examples


async def check_keyboard_nav(page) -> list:
    findings = []

    # --- Fase 1: análisis estático + marcado de disparadores/submenús con data-* ---
    static = await page.evaluate(js(r"""
        const out = { missingNav:false, navFound:true, triggers:[],
                      aHash:[], aReal:[], bad:[], noAria:[], total:0 };

        let nav = Array.from(document.querySelectorAll('nav,[role="navigation"]')).find(n => n.querySelector('li'));
        if (!nav) {
            out.missingNav = true;
            const wp = document.querySelector('li.menu-item-has-children');
            if (wp) nav = wp.closest('ul') || wp.parentElement;
            else nav = Array.from(document.querySelectorAll('ul')).find(ul => ul.querySelector('ul'));
        }
        if (!nav) { out.navFound = false; return out; }

        const lis = Array.from(nav.querySelectorAll('li'))
            .filter(li => li.querySelector(':scope > ul, :scope > div > ul'));

        const seen = new Set();
        let idx = 0;
        lis.forEach(li => {
            const sub = li.querySelector(':scope > ul, :scope > div > ul');
            let trigger = null;
            for (const ch of li.children) { if (ch !== sub && !ch.contains(sub)) { trigger = ch; break; } }
            if (!trigger) return;

            const tag = trigger.tagName.toLowerCase();
            const role = (trigger.getAttribute('role') || '').toLowerCase();
            const href = (trigger.getAttribute('href') || '').trim();
            const text = trigger.textContent.trim().substring(0, 40);
            const key = tag + '|' + normText(text);
            if (seen.has(key)) return;
            seen.add(key);
            out.total++;

            let kind;
            if (tag === 'button' || role === 'button') kind = 'button';
            else if (tag === 'a' && (!href || href === '#' || href.startsWith('#'))) { kind = 'a-hash'; out.aHash.push('"'+text+'"'); }
            else if (tag === 'a') { kind = 'a-real'; out.aReal.push('"'+text+'"'); }
            else { kind = 'other'; out.bad.push('<'+tag+'> '+text); }

            if (trigger.getAttribute('aria-expanded') === null) out.noAria.push('"'+text+'"');

            // Marca para la prueba empírica.
            trigger.setAttribute('data-nortic-trigger', idx);
            sub.setAttribute('data-nortic-submenu', idx);
            out.triggers.push({ idx, text, kind });
            idx++;
        });
        return out;
    """))

    if not static['navFound']:
        findings.append({'type': 'ADVERTENCIA', 'criterion': 'C6-keyboard-nav',
                         'message': 'No se encontró un menú de navegación en la página'})
        return findings

    if static['missingNav']:
        findings.append({'type': 'ADVERTENCIA', 'criterion': 'C6-keyboard-nav',
                         'message': 'El menú principal no está dentro de un <nav> — los lectores de pantalla no lo identifican como región de navegación'})

    if static['total'] == 0:
        findings.append({'type': 'INFO', 'criterion': 'C6-keyboard-nav',
                         'message': 'No se detectaron submenús desplegables en el menú'})
        return findings

    # Asesoría de marcado (el "porqué"), agregada.
    if static['bad']:
        findings.append({'type': 'FALLA', 'criterion': 'C6-keyboard-nav',
                         'message': f'{len(static["bad"])} disparador(es) de submenú sin elemento ni rol interactivo — no alcanzables por teclado',
                         'context': fmt_examples(static['bad'])})
    markup_bits = []
    if static['aHash'] or static['aReal']:
        n = len(static['aHash']) + len(static['aReal'])
        markup_bits.append(f'{n} usan <a> en vez de <button> (los <a> no responden a Espacio de forma nativa)')
    if static['noAria']:
        markup_bits.append(f'{len(static["noAria"])} carecen de aria-expanded (el lector no sabe si está abierto)')
    if markup_bits:
        findings.append({'type': 'ADVERTENCIA', 'criterion': 'C6-keyboard-nav',
                         'message': 'Marcado del menú mejorable: ' + '; '.join(markup_bits)})

    # --- Fase 2: prueba empírica de la tecla Espacio (independiente de aria-expanded) ---
    space_ok, focus_only, no_open, escape_fail, already_open = [], [], [], [], []

    async def submenu_shown(idx):
        return await page.evaluate(
            js(r"""const el = document.querySelector('[data-nortic-submenu="' + IDX + '"]'); return isShown(el);""")
            .replace('IDX', str(idx))
        )

    for t in static['triggers'][:MAX_TRIGGERS_TO_SIMULATE]:
        idx, text = t['idx'], t['text']
        try:
            trigger = await page.query_selector(f'[data-nortic-trigger="{idx}"]')
            if trigger is None:
                continue

            before = await submenu_shown(idx)
            if before:
                already_open.append(text)
                continue

            await trigger.focus()
            await page.wait_for_timeout(150)
            opened_focus = await submenu_shown(idx)

            opened_space = False
            if not opened_focus:
                await page.keyboard.press('Space')
                await page.wait_for_timeout(SUBMENU_OPEN_WAIT_MS)
                opened_space = await submenu_shown(idx)

            if opened_space:
                space_ok.append(text)
            elif opened_focus:
                focus_only.append(text)
            else:
                no_open.append(text)

            # Si abrió, comprobar que Escape cierra.
            if opened_focus or opened_space:
                await page.keyboard.press('Escape')
                await page.wait_for_timeout(ESCAPE_WAIT_MS)
                if await submenu_shown(idx):
                    escape_fail.append(text)

            # Reset de foco para no arrastrar :focus-within al siguiente.
            await page.evaluate("() => document.activeElement && document.activeElement.blur()")
        except Exception as e:
            findings.append({'type': 'ERROR', 'criterion': 'C6-keyboard-nav',
                             'message': f'No se pudo probar el submenú "{text}": {str(e)[:80]}'})

    if no_open:
        findings.append({'type': 'FALLA', 'criterion': 'C6-keyboard-nav',
                         'message': f'{len(no_open)} submenú(s) NO se abren con la tecla Espacio ni al enfocar el disparador — inaccesibles por teclado',
                         'context': fmt_examples(no_open)})
    if focus_only:
        findings.append({'type': 'ADVERTENCIA', 'criterion': 'C6-keyboard-nav',
                         'message': f'{len(focus_only)} submenú(s) se abren al ENFOCAR (tabular) pero NO con la tecla Espacio — alcanzables, aunque sin responder a Espacio como pidió la verificación',
                         'context': fmt_examples(focus_only)})
    if escape_fail:
        findings.append({'type': 'ADVERTENCIA', 'criterion': 'C6-keyboard-nav',
                         'message': f'{len(escape_fail)} submenú(s) se abren pero la tecla Escape no los cierra',
                         'context': fmt_examples(escape_fail)})
    if space_ok:
        findings.append({'type': 'INFO', 'criterion': 'C6-keyboard-nav',
                         'message': f'{len(space_ok)} submenú(s) se abren correctamente con la tecla Espacio',
                         'context': fmt_examples(space_ok)})
    if already_open:
        findings.append({'type': 'INFO', 'criterion': 'C6-keyboard-nav',
                         'message': f'{len(already_open)} submenú(s) ya estaban visibles sin interacción (no se pudo probar la apertura)',
                         'context': fmt_examples(already_open)})

    if static['total'] > MAX_TRIGGERS_TO_SIMULATE:
        findings.append({'type': 'INFO', 'criterion': 'C6-keyboard-nav',
                         'message': f'Se probaron empíricamente {MAX_TRIGGERS_TO_SIMULATE} de {static["total"]} submenús (límite configurable en config.MAX_TRIGGERS_TO_SIMULATE)'})

    return findings
