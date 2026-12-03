# Material para el video de demostración (1920x1080)

| Archivo | Qué es | ¿Se edita a mano? |
|---|---|---|
| `capturar_escenas.py` | Ejecuta las conversaciones con el bot real y genera las escenas | Sí (guion) |
| `escenas.json` | Mensajes, teclados y botones tocados de cada escena | No, se genera |
| `timeline.json` | Orden, título y duración (segundos) de cada escena | **Sí** |
| `escenas.js` | Copia incrustada de los dos JSON, la que lee el HTML | No, se genera |
| `simulador.html` | Teléfono estilo Telegram oscuro que reproduce las escenas | - |

## Ver el simulador

Abrir `simulador.html` con doble clic (Edge o Chrome). No usa red. Los emojis salen de la fuente del
sistema (**Segoe UI Emoji** en Windows); en otro sistema operativo se verán distintos.

Está quieto en el instante 0. Solo para previsualizar:

- barra espaciadora (o `simulador.html?play=1`): reproducir o pausar;
- flechas: saltar 1 s (con Mayús, 10 s);
- `simulador.html?t=42.5`: abrir en ese segundo.

## Grabar el video

La ventana debe tener un área visible de 1920x1080 (si es distinta, la escena se escala). Desde el
programa que capture los fotogramas:

```js
window.duracionTotal();   // segundos totales
window.setTime(t);        // deja la pantalla exactamente en el segundo t
window.escenasEnLinea();  // [{id, rol, inicio, duracion}], útil para sincronizar la narración
```

`setTime(t)` es determinista: el mismo `t` da la misma pantalla, también al saltar hacia atrás. No hay
transiciones ni animaciones CSS. Para 30 fps: `setTime(i / 30)` y una captura por cada `i`.

La onda inferior es decorativa: no está ligada a ningún audio.

## Editar duraciones o títulos

1. Editar `timeline.json` (una entrada por escena: `id`, `rol`, `titulo`, `duracion`). El tiempo de
   cada paso de la escena se reparte proporcionalmente dentro de esa duración.
2. Regenerar `escenas.js` (no necesita base de datos), desde la raíz del repo:

   ```powershell
   backend\.venv\Scripts\python.exe docs\video\capturar_escenas.py --solo-incrustar
   ```

3. Recargar el HTML.

Una captura nueva **no** sobrescribe las duraciones, títulos ni el orden ya editados. Para volver a las
duraciones sugeridas, borrar `timeline.json` y regenerar. Cambiar el orden en `timeline.json` no cambia el
historial del chat, que sigue el orden de `escenas.json`.

## Volver a capturar las escenas

Requiere PostgreSQL en marcha (`docker compose up -d`) y el `.env` habitual:

```powershell
backend\.venv\Scripts\python.exe docs\video\capturar_escenas.py
```

- Crea una base temporal `video_demo_tmp_*` en el mismo servidor, la migra con Alembic y la borra al
  terminar, también si falla. El usuario de PostgreSQL necesita permiso para crear bases.
- La base configurada en `.env` solo se lee: se comparan filas y huella de cada tabla antes y después.
  Si el bot está en uso durante la captura, el aviso de "cambió" puede deberse a él.
- No se conecta a Telegram: usa los handlers y casos de uso reales con `Update` falso (arnés
  `backend/tests/lote_c_helpers.py`), reloj falso (lunes 07/12/2026, zona de Bogotá) y datos ficticios
  (nombres, precios e IDs de Telegram inventados).

## Qué es real y qué es decorado

- **Real:** los textos del bot, los teclados, sus etiquetas, los avisos (job de SPEC-005) y qué botón
  se toca.
- **Decorado del simulador:** el marco del teléfono, la cabecera "ReservaLavadero / bot", la barra de
  estado, las marcas de enviado, "escribiendo…", el separador de fecha, los títulos y la onda.
- **Datos sembrados directamente en la base temporal** (no pasan por una conversación): el lavadero, el
  catálogo, los usuarios y la semana anterior de reservas que alimenta Reportes. En el reporte, la
  ocupación y los conteos salen de esos datos ficticios.
- El `/start` del primer ingreso lleva el identificador del lavadero, que Telegram no muestra en el chat.
