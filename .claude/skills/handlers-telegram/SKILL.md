---
name: handlers-telegram
description: Patrones para la interfaz de Telegram de ReservaLavadero: comandos por rol, flujos con teclados inline, confirmación con clave de idempotencia, paginación y traducción de errores. Úsalo al escribir o probar código en interfaces/telegram.
---
# Interfaz Telegram

## Estructura
`interfaces/telegram/` → `app.py` (long polling), `contexto.py` (resuelve usuario/lavadero/rol), `handlers/{cliente,empleado,admin,comun}.py`, `teclados.py`, `paginacion.py`, `mensajes.py`, `errores.py`.

## Reglas
- `/start <lavadero_id>` crea o asocia al cliente (BR-19); `/miid` responde el ID sin requerir perfil (SPEC-015).
- Menús distintos por rol; un usuario con rol equivocado recibe un mensaje neutro, no un detalle técnico.
- Flujos con `ConversationHandler`: cada paso con botón "Cancelar"; paso final de confirmación con resumen (servicio, vehículo, fecha, hora, precio).
- La clave de idempotencia se genera al mostrar el resumen y se guarda en el estado de la conversación; un segundo toque reusa la misma.
- Paginación: si el texto supera ~3800 caracteres, dividir en páginas con botones ◀ ▶ (`paginacion.py`, BR-21).
- Mapa error de dominio → mensaje en `errores.py` (sin cupo, fuera de horario, menos de 2 h, par sin tarifa, estado no permitido…). Nunca mostrar trazas.
- No importar `infrastructure`; los casos de uso se inyectan desde `bootstrap/`.

## Pruebas
Simular `Update` y verificar mensaje y teclado resultantes con casos de uso falsos; cubrir el flujo feliz y cada error mapeado.
