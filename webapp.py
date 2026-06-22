"""Interfaz web simple para el NORTIC B2 checker.

Uso:
    pip install flask
    python webapp.py
    # abrir http://127.0.0.1:5000 en el navegador

Pegas una URL, das clic en "Analizar" y ves el reporte con colores.
Reutiliza la misma lógica de análisis que la CLI (main.analyze).
"""
import os
import sys
import logging
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))

from flask import Flask, request, render_template_string

from main import analyze, normalize_url
from report import CRITERIA, _group, summarize, _criterion_passes

logging.basicConfig(level=logging.INFO, format='  %(message)s', stream=sys.stderr)

app = Flask(__name__)

TYPE_META = {
    'FALLA':       {'cls': 'falla', 'badge': 'FALLA'},
    'ADVERTENCIA': {'cls': 'aviso', 'badge': 'AVISO'},
    'INFO':        {'cls': 'info',  'badge': 'INFO'},
    'ERROR':       {'cls': 'error', 'badge': 'ERROR'},
    'OK':          {'cls': 'ok',    'badge': 'OK'},
}

PAGE = r"""
<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NORTIC B2 · Verificador de Accesibilidad</title>
<style>
  :root{
    --bg:#f1f5f9; --card:#fff; --ink:#1e293b; --muted:#64748b; --line:#e2e8f0;
    --falla:#dc2626; --aviso:#d97706; --ok:#16a34a; --info:#2563eb; --error:#64748b;
    --accent:#0f766e;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);
    font-family:system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;line-height:1.5}
  .wrap{max-width:880px;margin:0 auto;padding:24px 16px 64px}
  header h1{font-size:1.5rem;margin:.2rem 0;letter-spacing:-.01em}
  header p{color:var(--muted);margin:.2rem 0 1.2rem}
  .badge-accent{display:inline-block;background:var(--accent);color:#fff;font-size:.7rem;
    font-weight:700;padding:2px 8px;border-radius:999px;letter-spacing:.04em;vertical-align:middle}
  form.card{background:var(--card);border:1px solid var(--line);border-radius:14px;
    padding:18px;box-shadow:0 1px 3px rgba(0,0,0,.05);display:flex;flex-wrap:wrap;gap:10px;align-items:center}
  input[type=url]{flex:1 1 320px;min-width:0;padding:12px 14px;border:1px solid var(--line);
    border-radius:10px;font-size:1rem;color:var(--ink)}
  input[type=url]:focus{outline:2px solid var(--accent);border-color:var(--accent)}
  button{background:var(--accent);color:#fff;border:0;border-radius:10px;padding:12px 22px;
    font-size:1rem;font-weight:600;cursor:pointer}
  button:hover{filter:brightness(1.08)}
  .opt{display:flex;align-items:center;gap:6px;color:var(--muted);font-size:.9rem;flex:1 1 100%}
  .opt input{width:16px;height:16px}
  .err{background:#fef2f2;border:1px solid #fecaca;color:#991b1b;padding:14px;border-radius:12px;margin-top:18px}

  .summary{display:flex;flex-wrap:wrap;gap:14px;align-items:center;margin:22px 0 6px}
  .score{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 20px;
    text-align:center;box-shadow:0 1px 3px rgba(0,0,0,.05)}
  .score .n{font-size:2rem;font-weight:800;line-height:1}
  .score .l{color:var(--muted);font-size:.8rem;text-transform:uppercase;letter-spacing:.05em}
  .chips{display:flex;gap:8px;flex-wrap:wrap}
  .chip{padding:6px 12px;border-radius:999px;font-weight:600;font-size:.85rem;border:1px solid}
  .chip.f{color:var(--falla);border-color:#fecaca;background:#fef2f2}
  .chip.a{color:var(--aviso);border-color:#fde68a;background:#fffbeb}
  .chip.o{color:var(--ok);border-color:#bbf7d0;background:#f0fdf4}
  .meta{color:var(--muted);font-size:.85rem;margin:2px 0 18px;word-break:break-all}

  .crit{background:var(--card);border:1px solid var(--line);border-left-width:5px;border-radius:12px;
    padding:14px 16px;margin:12px 0;box-shadow:0 1px 2px rgba(0,0,0,.04)}
  .crit.s-ok{border-left-color:var(--ok)}
  .crit.s-falla{border-left-color:var(--falla)}
  .crit.s-aviso{border-left-color:var(--aviso)}
  .crit h3{margin:0 0 2px;font-size:1.05rem;display:flex;align-items:center;gap:8px}
  .status{font-size:.72rem;font-weight:700;padding:2px 9px;border-radius:999px;color:#fff}
  .status.s-ok{background:var(--ok)} .status.s-falla{background:var(--falla)} .status.s-aviso{background:var(--aviso)}
  .findings{list-style:none;margin:10px 0 0;padding:0;display:flex;flex-direction:column;gap:8px}
  .f-row{display:flex;gap:10px;align-items:flex-start;padding:8px 10px;border-radius:8px;background:#f8fafc}
  .f-badge{flex:none;font-size:.68rem;font-weight:700;padding:2px 8px;border-radius:6px;margin-top:2px;color:#fff}
  .f-badge.falla{background:var(--falla)} .f-badge.aviso{background:var(--aviso)}
  .f-badge.info{background:var(--info)} .f-badge.error{background:var(--error)} .f-badge.ok{background:var(--ok)}
  .f-msg{flex:1}
  .f-detail{color:var(--muted);font-size:.85rem;margin-top:3px;word-break:break-word}
  .empty-ok{color:var(--ok);font-weight:600;margin-top:8px}

  /* overlay de carga */
  #overlay{position:fixed;inset:0;background:rgba(241,245,249,.92);display:none;
    flex-direction:column;align-items:center;justify-content:center;gap:18px;z-index:50}
  #overlay.show{display:flex}
  .spin{width:44px;height:44px;border:4px solid var(--line);border-top-color:var(--accent);
    border-radius:50%;animation:r 1s linear infinite}
  @keyframes r{to{transform:rotate(360deg)}}
  footer{color:var(--muted);font-size:.8rem;text-align:center;margin-top:36px}
</style>
</head>
<body>
<div id="overlay"><div class="spin"></div><div>Analizando la página… <br><small>(puede tardar ~30 s)</small></div></div>

<div class="wrap">
  <header>
    <h1>Verificador de Accesibilidad <span class="badge-accent">NORTIC B2</span></h1>
    <p>Audita una página contra criterios NORTIC B2 / WCAG 2.1 AA (imágenes, PDFs, texto oculto, etiquetas, orden de lectura y teclado).</p>
  </header>

  <form class="card" method="post" action="/analizar" onsubmit="document.getElementById('overlay').classList.add('show')">
    <input type="url" name="url" placeholder="https://ejemplo.gob.do/" value="{{ url|e }}" required autofocus>
    <button type="submit">Analizar</button>
    <label class="opt"><input type="checkbox" name="rapido" {{ 'checked' if rapido }}>
      Análisis rápido (sin navegador; omite texto oculto, orden de lectura y teclado)</label>
  </form>

  {% if error %}
    <div class="err"><strong>No se pudo analizar:</strong> {{ error|e }}</div>
  {% endif %}

  {% if results %}
    <div class="summary">
      <div class="score">
        <div class="n">{{ summary.criterios_ok }}/{{ summary.total_criterios }}</div>
        <div class="l">criterios OK</div>
      </div>
      <div class="chips">
        <span class="chip f">{{ summary.fallas }} fallas</span>
        <span class="chip a">{{ summary.advertencias }} advertencias</span>
        <span class="chip o">{{ summary.criterios_ok }} criterios superados</span>
      </div>
    </div>
    <div class="meta">URL: {{ url|e }} · {{ fecha }}</div>

    {% for c in results %}
      <div class="crit s-{{ c.status }}">
        <h3>{{ c.label }} <span class="status s-{{ c.status }}">{{ c.status_label }}</span></h3>
        {% if c.findings %}
          <ul class="findings">
            {% for f in c.findings %}
              <li class="f-row">
                <span class="f-badge {{ f.cls }}">{{ f.badge }}</span>
                <div class="f-msg">{{ f.message }}
                  {% if f.detail %}<div class="f-detail">↳ {{ f.detail }}</div>{% endif %}
                </div>
              </li>
            {% endfor %}
          </ul>
        {% else %}
          <div class="empty-ok">✓ Sin problemas detectados</div>
        {% endif %}
      </div>
    {% endfor %}
  {% endif %}

  <footer>NORTIC B2 Checker · análisis local del DOM renderizado</footer>
</div>
</body>
</html>
"""


def _build_results(findings):
    grouped = _group(findings)
    results = []
    for key, label in CRITERIA.items():
        items = grouped.get(key, [])
        passes = _criterion_passes(items)
        has_falla = any(f.get('type') == 'FALLA' for f in items)
        if passes:
            status, status_label = 'ok', 'OK'
        elif has_falla:
            status, status_label = 'falla', 'FALLA'
        else:
            status, status_label = 'aviso', 'AVISO'

        rendered = []
        for f in items:
            meta = TYPE_META.get(f.get('type'), TYPE_META['INFO'])
            detail = ''
            for k in ('context', 'src', 'url', 'element'):
                if f.get(k):
                    detail = str(f[k])
                    break
            rendered.append({'cls': meta['cls'], 'badge': meta['badge'],
                             'message': f.get('message', ''), 'detail': detail})
        results.append({'label': label, 'status': status,
                        'status_label': status_label, 'findings': rendered})
    return results


@app.route('/')
def index():
    return render_template_string(PAGE, url='', rapido=False, results=None,
                                  error=None, summary=None, fecha=None)


@app.route('/analizar', methods=['POST'])
def analizar():
    url = normalize_url(request.form.get('url', ''))
    rapido = bool(request.form.get('rapido'))
    if not url:
        return render_template_string(PAGE, url='', rapido=rapido, results=None,
                                      error='Falta la URL.', summary=None, fecha=None)
    try:
        findings = analyze(url, no_browser=rapido)
    except Exception as e:
        return render_template_string(PAGE, url=url, rapido=rapido, results=None,
                                      error=str(e), summary=None, fecha=None)

    return render_template_string(
        PAGE, url=url, rapido=rapido, results=_build_results(findings),
        error=None, summary=summarize(findings),
        fecha=datetime.now().strftime('%Y-%m-%d %H:%M'))


if __name__ == '__main__':
    port = int(os.environ.get('PORT', '5000'))
    print('\n  NORTIC B2 Checker — interfaz web')
    print(f'  Abre en tu navegador:  http://127.0.0.1:{port}\n')
    app.run(host='127.0.0.1', port=port, debug=False, threaded=True)
