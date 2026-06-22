# NORTIC B2 Checker

Herramienta de línea de comandos que audita una página web contra criterios de
accesibilidad de la **NORTIC B2** (Norma de Accesibilidad Web del Estado
Dominicano, alineada con **WCAG 2.1 AA**).

Recibe una URL, analiza el **DOM renderizado** (post-JavaScript, lo que realmente
ve el usuario) y emite un reporte en consola más un JSON con los hallazgos.

## Instalación

```bash
pip install -r requirements.txt
playwright install chromium      # descarga el navegador headless (paso obligatorio)
```

> Si `lxml` no compila en Windows, la herramienta sigue funcionando con el parser
> `html.parser` de la librería estándar (solo más lento).

## Uso

### Interfaz web (la forma más simple)

```bash
pip install flask
python webapp.py
```

Abre **http://127.0.0.1:5000** en tu navegador, pega la URL, da clic en **Analizar**
y verás el reporte con colores: una puntuación (criterios superados) y, por cada
criterio, los hallazgos marcados como FALLA (rojo), AVISO (ámbar) o INFO (azul).
La casilla *"Análisis rápido"* omite el navegador (solo C1/C2/C4) para resultados
inmediatos.

### Línea de comandos

```bash
python main.py https://ejemplo.gob.do/
python main.py ejemplo.gob.do --no-browser          # solo C1/C2/C4, sin Playwright
python main.py ejemplo.gob.do -o reporte.json        # ruta de salida JSON
python main.py ejemplo.gob.do --json-only            # sin reporte de texto
```

El progreso y los errores salen por **stderr**; el reporte legible por **stdout**,
de modo que se puede redirigir limpiamente (`python main.py URL > reporte.txt`).

## Criterios verificados

| Código | Criterio | Cómo se verifica |
|--------|----------|------------------|
| **C1** | Texto alternativo en imágenes | `<img>` sin `alt`, `alt` genérico, SVG/decorativas mal marcadas, enlaces sin nombre accesible |
| **C2** | PDFs accesibles | Descarga (con tope de tamaño) y comprueba: OCR/texto extraíble, calidad del texto y presencia de *tags* de accesibilidad |
| **C3** | Texto visible que el lector no anuncia | Texto computacionalmente visible con `aria-hidden="true"` no duplicado en zona accesible; texto en pseudo-elementos CSS |
| **C4** | Etiquetas en elementos interactivos | Botones/enlaces/`role="img"` sin nombre accesible |
| **C5** | Orden de lectura | Idioma (`lang`), jerarquía de encabezados, `tabindex`, landmarks, skip link, **árbol de accesibilidad** (`accessibility.snapshot()`) y reordenamientos por CSS (`order`, `flex-direction: *-reverse`) |
| **C6** | Navegación por teclado del menú | Localiza el menú y **prueba empíricamente** si los submenús se abren con la tecla **Espacio** (mide la visibilidad real antes/después, sin depender de `aria-expanded`) |

## Tipos de hallazgo

- `FALLA` — incumplimiento de accesibilidad (tumba el criterio).
- `ADVERTENCIA` — problema probable o marcado mejorable (tumba el criterio).
- `INFO` — nota informativa (no afecta el cumplimiento).
- `ERROR` — fallo técnico al analizar (red, dependencia, etc.; no es un incumplimiento).

Un criterio se considera **superado** si no tiene hallazgos `FALLA` ni `ADVERTENCIA`.

## Salida JSON

```json
{
  "url": "https://ejemplo.gob.do/",
  "date": "2026-06-22T10:25:00",
  "summary": { "fallas": 2, "advertencias": 5, "errores": 0, "criterios_ok": 3, "total_criterios": 6 },
  "findings": [ { "type": "FALLA", "criterion": "C1-alt-text", "message": "...", "context": "..." } ]
}
```

## Configuración

Todos los umbrales (timeouts, tope de PDFs, umbrales de OCR, esperas del teclado,
etc.) están centralizados y documentados en `config.py`.

## Tests

```bash
pip install pytest
pytest                 # prueba las funciones puras (no requiere red ni navegador)
```
