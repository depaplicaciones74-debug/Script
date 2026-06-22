export const meta = {
  name: 'nortic-checker-review',
  description: 'Auditoría multidimensional del código del NORTIC B2 checker + verificación adversarial + síntesis priorizada',
  phases: [
    { title: 'Review', detail: 'reviewers paralelos por dimensión (correctness, a11y, robustez, calidad, completitud)' },
    { title: 'Verify', detail: 'verificación adversarial de cada hallazgo contra el código real' },
    { title: 'Synthesize', detail: 'consolidar hallazgos confirmados en plan de cambios priorizado por archivo' },
  ],
}

const FILES = [
  'E:\\\\new\\\\nortic_checker\\\\main.py',
  'E:\\\\new\\\\nortic_checker\\\\report.py',
  'E:\\\\new\\\\nortic_checker\\\\checks\\\\images.py',
  'E:\\\\new\\\\nortic_checker\\\\checks\\\\pdfs.py',
  'E:\\\\new\\\\nortic_checker\\\\checks\\\\hidden_text.py',
  'E:\\\\new\\\\nortic_checker\\\\checks\\\\reading_order.py',
  'E:\\\\new\\\\nortic_checker\\\\checks\\\\keyboard_nav.py',
  'E:\\\\new\\\\nortic_checker\\\\requirements.txt',
]

const CONTEXT = `
PROYECTO: Herramienta Python que audita páginas web del gobierno dominicano contra NORTIC B2 (≈ WCAG 2.1 AA).
Recibe una URL, hace análisis estático con requests+BeautifulSoup (imágenes/PDFs) y análisis con Playwright headless
(texto oculto, orden de lectura, navegación por teclado), e imprime un reporte + JSON.

LOS 6 CRITERIOS QUE EL USUARIO PIDIÓ VERIFICAR:
1. Imágenes con texto alternativo (alt), incluyendo validación profunda de imágenes DECORATIVAS.
2. PDFs legibles por lectores de pantalla: detectar escaneados sin OCR, OCR de mala calidad, y falta de tags de accesibilidad. El usuario enfatizó que MUCHOS PDFs están escaneados y se les aplica OCR.
3. "Subtítulos"/texto visible que los lectores de pantalla NO leen (texto con aria-hidden, display:none, visibility:hidden, o en pseudo-elementos CSS) — el usuario aclaró que NO se refiere a audio/video sino a texto visible que el lector salta.
4. Labels (etiquetas ARIA) en elementos interactivos e imágenes.
5. Orden de lectura — el usuario pidió EXPLÍCITAMENTE revisarlo "por afuera o con lectores de pantalla como el de Windows" (Narrator). El plan aprobado prometía usar page.accessibility.snapshot() (el árbol de accesibilidad que usan los lectores).
6. Menú de teclado — el usuario pidió EXPLÍCITAMENTE: verificar que exista un nav/menú, que los desplegables se abran con la tecla ESPACIO, y que los sub-menús también se abran con ESPACIO.

ARCHIVOS A REVISAR (léelos TODOS con la herramienta Read antes de opinar):
${FILES.join('\\n')}

REGLA: basa cada hallazgo en líneas concretas del código real. No inventes problemas. Distingue mejoras genuinas de preferencias estilísticas triviales.
`

const DIMENSIONS = [
  {
    key: 'correctness',
    prompt: `Enfócate en BUGS DE CORRECCIÓN y lógica: errores que produzcan resultados incorrectos, crashes, casos borde mal manejados, conteos/deduplicación erróneos, claves 'criterion' que no coincidan con report.CRITERIA, numeración de pasos engañosa, lógica de "criterios superados" (¿una ADVERTENCIA o un INFO deberían marcar un criterio como NO superado? ¿es correcto?), variables muertas (p.ej. text_ok en pdfs.py), llamadas redundantes (_group llamado de más en report.save_json). Reporta cada bug real.`,
  },
  {
    key: 'a11y-accuracy',
    prompt: `Eres experto en WCAG 2.1 AA y lectores de pantalla. Evalúa la EXACTITUD de la lógica de accesibilidad: ¿los checks producen FALSOS POSITIVOS o FALSOS NEGATIVOS? ¿las severidades (FALLA vs ADVERTENCIA) son correctas según WCAG? Ejemplos a examinar: ¿alt="" es realmente válido para decorativas (sí lo es) y el código lo trata bien?; ¿la heurística de OCR (umbral 100 chars, ratio 0.60) es razonable?; ¿detectar texto en ::before/::after de headings como problema es correcto?; ¿"sin skip link" debería ser ADVERTENCIA?; ¿el check de iconos por clase CSS genera ruido? Señala imprecisiones técnicas de accesibilidad.`,
  },
  {
    key: 'robustness',
    prompt: `Enfócate en ROBUSTEZ y manejo de errores: el parser 'lxml' es obligatorio (¿fallback a html.parser si no está instalado?); requests sin reintentos; PDFs sin límite de tamaño de descarga (riesgo de descargar archivos enormes); networkidle de Playwright puede colgarse; sitios que bloquean bots; INCONSISTENCIA CLAVE: las imágenes/PDFs se analizan sobre el HTML crudo de requests (pre-JavaScript) mientras que los otros checks usan el DOM renderizado por Playwright (post-JS) — esto puede hacer que se analice contenido distinto al que ve el usuario. Evalúa también: truncado silencioso de PDFs a 10 (viola "no silent caps"), excepciones demasiado amplias, falta de cierre del browser ante errores.`,
  },
  {
    key: 'quality',
    prompt: `Enfócate en CALIDAD DE CÓDIGO, reutilización y simplificación: _fmt_examples está duplicado conceptualmente (existe en images.py pero la misma lógica "slice + y N más" se reescribe inline en JS en varios checks); números mágicos sin constantes (timeouts, 100, 0.60, límites); falta de argumentos CLI (--no-browser, --output, --json-only); ausencia de README; ausencia de tests; los bloques JS gigantes embebidos en strings; falta de logging consistente. Propón refactors concretos y de bajo riesgo. NO propongas reescrituras masivas innecesarias.`,
  },
  {
    key: 'completeness',
    prompt: `Evalúa la COMPLETITUD frente a los 6 criterios del usuario y el plan aprobado. GAPS CRÍTICOS a confirmar: (a) El criterio 5 prometía usar page.accessibility.snapshot() (árbol de accesibilidad tipo Windows Narrator) pero reading_order.py NO lo usa — solo revisa headings/tabindex/landmarks. (b) El criterio 6 del usuario pide verificar que el ESPACIO abra los desplegables y sub-menús, pero la simulación real de teclado (Fase 2 en keyboard_nav.py) SOLO corre si el trigger tiene aria-expanded; en menús WordPress típicos (como egehid) NO hay aria-expanded, así que el test real del Espacio NUNCA se ejecuta — solo se infiere estáticamente. ¿Cómo testear de verdad si el Espacio abre el submenú (p.ej. medir visibilidad del submenú antes/después de focus+Space)? (c) ¿Falta verificar idioma de página (lang), o el árbol de accesibilidad para el orden de lectura real? Confirma estos gaps leyendo el código y propón cómo cerrarlos.`,
  },
]

const FINDINGS_SCHEMA = {
  type: 'object',
  additionalProperties: false,
  properties: {
    findings: {
      type: 'array',
      items: {
        type: 'object',
        additionalProperties: false,
        properties: {
          title: { type: 'string', description: 'título corto del hallazgo' },
          file: { type: 'string', description: 'archivo afectado' },
          location: { type: 'string', description: 'función o líneas concretas' },
          severity: { type: 'string', enum: ['critical', 'high', 'medium', 'low'] },
          category: { type: 'string', enum: ['bug', 'false-positive', 'false-negative', 'robustness', 'quality', 'completeness'] },
          description: { type: 'string', description: 'qué está mal y por qué importa' },
          proposed_fix: { type: 'string', description: 'cambio concreto propuesto' },
        },
        required: ['title', 'file', 'severity', 'category', 'description', 'proposed_fix'],
      },
    },
  },
  required: ['findings'],
}

const VERDICT_SCHEMA = {
  type: 'object',
  additionalProperties: false,
  properties: {
    isReal: { type: 'boolean', description: 'true solo si es una mejora genuina y correctamente descrita, confirmada contra el código real' },
    confidence: { type: 'string', enum: ['high', 'medium', 'low'] },
    reasoning: { type: 'string' },
    correction: { type: 'string', description: 'si el hallazgo es parcialmente incorrecto, la versión corregida; si no, vacío' },
  },
  required: ['isReal', 'reasoning'],
}

const SYNTH_SCHEMA = {
  type: 'object',
  additionalProperties: false,
  properties: {
    summary: { type: 'string' },
    changes: {
      type: 'array',
      items: {
        type: 'object',
        additionalProperties: false,
        properties: {
          file: { type: 'string' },
          priority: { type: 'string', enum: ['critical', 'high', 'medium', 'low'] },
          change: { type: 'string', description: 'cambio concreto a implementar' },
          rationale: { type: 'string' },
        },
        required: ['file', 'priority', 'change', 'rationale'],
      },
    },
  },
  required: ['summary', 'changes'],
}

phase('Review')
log(`Revisando ${DIMENSIONS.length} dimensiones del código NORTIC B2 checker`)

const reviewed = await pipeline(
  DIMENSIONS,
  (d) => agent(
    `${CONTEXT}\n\nDIMENSIÓN DE REVISIÓN: ${d.key}\n${d.prompt}\n\nDevuelve TODOS los hallazgos genuinos para esta dimensión. Si no hay ninguno, devuelve findings: [].`,
    { schema: FINDINGS_SCHEMA, phase: 'Review', label: `review:${d.key}` }
  ),
  (review, d) => {
    const findings = (review && review.findings) ? review.findings : []
    if (findings.length === 0) return []
    return parallel(findings.map((f) => () =>
      agent(
        `${CONTEXT}\n\nVERIFICACIÓN ADVERSARIAL. Otro revisor propuso este hallazgo de mejora:\n` +
        `TÍTULO: ${f.title}\nARCHIVO: ${f.file}\nUBICACIÓN: ${f.location || 'n/a'}\n` +
        `SEVERIDAD: ${f.severity}\nCATEGORÍA: ${f.category}\nDESCRIPCIÓN: ${f.description}\nFIX PROPUESTO: ${f.proposed_fix}\n\n` +
        `Lee el código real de los archivos relevantes y determina si este hallazgo es GENUINO y está correctamente descrito. ` +
        `Sé escéptico: rechaza falsos positivos, problemas inventados, o preferencias triviales sin impacto. ` +
        `Pero confirma los problemas reales. Si es parcialmente correcto, da la corrección.`,
        { schema: VERDICT_SCHEMA, phase: 'Verify', label: `verify:${d.key}` }
      ).then((v) => ({ ...f, dimension: d.key, verdict: v }))
    ))
  }
)

const confirmed = reviewed
  .flat()
  .filter(Boolean)
  .filter((f) => f.verdict && f.verdict.isReal)

log(`Hallazgos confirmados: ${confirmed.length}`)

phase('Synthesize')
const synthesis = await agent(
  `${CONTEXT}\n\nEstos son los hallazgos CONFIRMADOS tras verificación adversarial (en JSON):\n` +
  JSON.stringify(confirmed.map((f) => ({
    title: f.title, file: f.file, location: f.location, severity: f.severity,
    category: f.category, description: f.description, proposed_fix: f.proposed_fix,
    verdict_reasoning: f.verdict.reasoning, correction: f.verdict.correction || '',
  })), null, 2) +
  `\n\nConsolida en un PLAN DE CAMBIOS priorizado: deduplica hallazgos que se solapen, agrupa por archivo, ordena por prioridad (impacto en exactitud de la auditoría y cumplimiento de los 6 criterios del usuario primero). Para cada cambio, sé concreto sobre QUÉ modificar. Excluye cualquier cosa trivial sin valor real.`,
  { schema: SYNTH_SCHEMA, phase: 'Synthesize', label: 'synthesize' }
)

return { confirmedCount: confirmed.length, confirmed, synthesis }