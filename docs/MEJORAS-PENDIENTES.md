# Mejoras pendientes (prototipo ReservaLavadero)

Deuda técnica y mejoras que NO bloquean el MVP. Se revisa al cerrar cada lote.

## Telegram y experiencia de uso
- Tras `/demo_rol` hay que enviar `/start` para ver el menú del nuevo rol.
- Un botón sin paso vigente no tiene handler y no responde (OBS-33).
- Textos de Cancelar inconsistentes: `HORARIO_CANCELADO` lleva tilde y `CANCELADO_SIN_CAMBIOS` no (P12-11).
- Ocultar tipos de vehículo sin servicios con precio (P01-04, opcional).
- `navegacion.CONVERSACIONES` usa `ConversationHandler._get_key` y `_update_state` (API privada de python-telegram-bot 22.8): congelar la versión y revisar al actualizar.

## Rendimiento y consultas
- P11-18: la paginación de tipos de vehículo no se hace en SQL.
- P03-30: consultas N+1 en el flujo de reservas.
- Detalle de tarifas: una lectura de tarifa por cada tipo activo del lavadero, no solo por los de la página.
- P03-24: bloqueo sobre una tabla de otro módulo.
- P12-02: los puestos se leen antes del bloqueo; falta un e2e de la carrera ConfigurarPuestos vs ConfirmarReserva (OBS-36).
- P14-01: lecturas SQL de solo lectura entre módulos (aceptado).
- OBS-32: el detalle muestra "Duración: 45 min" aunque el fin es inicio + franjas × 30 (DEC-041).

## Pruebas y evidencia
- Telegram se prueba con Update simulado, no con la API real (OBS-35).
- RNF-001-01 no tiene prueba de rendimiento propia.
- SPEC-013 P13-10: falta ActualizarNombreUsuario.
- ERROR intermitente en el setup de test_rendimiento_spec013: investigar si reaparece.
- bugs.md: corregir la frase obsoleta "Defecto de rendimiento abierto:".
- PLAN-MVP: confirmar la línea de SPEC-013 "falta cierre QA".

## Documentación y demo
- Actualizar el documento del Project `claude/contexto-reservalavadero.md` (DEC-008..098, BR-18..24).
- Plan de demo: enlace o QR del bot, uso de `/demo_rol`, preparar horario y puestos por SQL (el horario se cargó con INSERT ... generate_series).
- Manual de usuario y plan de pruebas.
- La base de desarrollo tiene cerca de 1300 lavaderos de prueba mezclados con el demo: limpiar antes de presentar.
- Borrar a mano la carpeta vacía `reservalavadero-specs`.
- Revocar el token del bot si llegó a exponerse.
