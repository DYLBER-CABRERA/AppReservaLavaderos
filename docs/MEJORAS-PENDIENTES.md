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
## Lote B (SPEC-004 y SPEC-007)
- AC-004-19 (aviso al modificar o cancelar) queda pendiente de SPEC-005 (P05-08): el handler no solicita nada a NotificacionesApi todavía.
- P07-07: el cambio de estado y la cancelación se serializan con el bloqueo del lavadero; es lo aceptado para el prototipo y las pruebas de concurrencia no muestran interbloqueo.
- Dos reservas idénticas del mismo cliente se ven con la misma etiqueta en "Mis reservas" y no se pueden distinguir (DEC-032 permite duplicados).
- Rango de fechas válido en "Otra fecha" de la agenda: 1900 a 2200, decisión de telegram-dev (FECHA_MIN y FECHA_MAX en agenda.py); la SPEC-007 no lo define.
- El texto de AG_ERROR_GUARDADO lo redactó telegram-dev, porque AC-007-16 no trae un literal.
- P04-11: Cancelar dentro de Modificar vuelve directo al detalle, no sube un nivel por paso como el resto de los flujos.
- Las 2 mutaciones que sobrevivieron de las 45 del QA son equivalentes por defensa en profundidad (ver bugs.md y la matriz).
## Lote C (SPEC-008, SPEC-005, SPEC-014, SPEC-002, backend)
- El job de avisos aun no corre en el bot real: falta que la interfaz arranque `ejecutar_periodicamente` en `post_init` con un `EnviadorTelegram` y que `bootstrap/__main__.py` le pase `app.notificaciones` (P05-10).
- El job reclama filas de todos los lavaderos; las pruebas de SPEC-005 usan un reloj en 2001 para no tocar filas reales de la base de desarrollo. Conviene una base de pruebas separada.
- "Nunca dos recordatorios pendientes del mismo tipo" se garantiza con `pg_advisory_xact_lock`; un indice unico parcial seria mas robusto (requiere migracion, P05-12).
- Reportes: el responsable de una cancelacion se clasifica por el rol ACTUAL de su membresia (P14-07); la ocupacion usa horario y puestos vigentes (P14-02).
- Reportes: el detalle por dia trae todos los dias del periodo con ceros (P14-06); decidir en la interfaz si se omiten.
- SPEC-008: el administrador no tiene limite de fecha al modificar; la lista de fechas a mostrar la decide la interfaz (P08-06).
- RNF-002-01, RNF-005-03, RNF-008-01 y RNF-014-01 no tienen prueba de rendimiento propia en este lote.
## Lote C (interfaz Telegram de SPEC-008, SPEC-005, SPEC-014 y SPEC-002)
- El job de avisos ya corre en el bot real: arranca en `post_init` con `EnviadorTelegram` y se cancela en `post_stop`; `bootstrap/__main__.py` pasa `app.notificaciones` y `app.consultas`. Queda sin prueba contra el API real de Telegram (OBS-35).
- P08-10: el resumen de cancelacion del administrador hace dos lecturas (preparar + detalle) para mostrar el nombre del cliente.
- P02-07: las fechas de "Ver disponibilidad" y de "Reservar" se calculan en la interfaz con la configuracion; conviene exponer `fechas_con_atencion` en `ReservasApi`.
- P08-09: el administrador elige entre los proximos 60 dias con atencion; sin paso de texto para fechas mas lejanas.
- Las pruebas unitarias de avisos reutilizan los `Fake` de otras pruebas unitarias (`tests.unit.test_telegram_*`): si se renombran, hay que ajustar `test_telegram_avisos.py`.
