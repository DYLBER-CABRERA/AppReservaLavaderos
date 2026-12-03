# Checklist de aprobación del estudiante

> **Documento de apoyo generado por IA (Claude, 2026-12-01) para la revisión del estudiante.** No aprueba nada:
> las columnas "Estudiante" y "Comentario" / "Decisión del estudiante" están vacías a propósito. Ningún "Estado"
> de SPEC ni ninguna marca "pendiente de aprobación" se modificó en `docs/specs/`.

Fuentes leídas (solo lectura): [`00-contexto-y-decisiones.md`](../specs/00-contexto-y-decisiones.md), las 15 SPEC de
[`docs/specs/`](../specs/INDEX.md), [`matriz-AC-pruebas.md`](../evidencia/matriz-AC-pruebas.md),
[`bugs.md`](../evidencia/bugs.md), [`PREGUNTAS.md`](../PREGUNTAS.md), [`MEJORAS-PENDIENTES.md`](../MEJORAS-PENDIENTES.md)
y el código de `backend/src` (rama `master`, commit `c149616`).

Cómo usarlo: en cada fila escribir **APROBADA**, **MODIFICAR** o **RECHAZAR** en la columna "Estudiante" y, si hace
falta, el motivo en "Comentario". Una decisión MODIFICAR o RECHAZAR implica cambiar la SPEC (y probablemente el
código y las pruebas); no se hace en este documento.

Convención de la columna "¿Está implementada y probada?": "Sí" significa que el comportamiento existe en el código
citado y que la fila del AC en la matriz está en **Verde** (corrida de `junit.xml`: 2382 pasadas, 0 falladas, 0
omitidas). Las abreviaturas de archivos de prueba son las de la matriz; los archivos e2e son
`backend/tests/e2e/test_specNNN_e2e.py`.

## 1. Decisiones pendientes de aprobación (DEC-020 a DEC-098)

**Nota sobre DEC-020 a DEC-030 (marcadas con †).** En `00-contexto-y-decisiones.md` su texto empieza con
"Decisión del estudiante" y **no** dice "Pendiente de aprobación del estudiante". Se incluyen porque las SPEC que las
contienen (010, 011 y 015) siguen en "Borrador v0.2 — pendiente de aprobación humana", porque
[`PREGUNTAS.md`](../PREGUNTAS.md) (P10-11) dice "aprobación formal pendiente" y porque la matriz anota "aprobación
formal de DEC-024..030 pendiente". DEC-031 a DEC-098 dicen literalmente "Pendiente de aprobación del estudiante".
No se encontraron otras decisiones `DEC-` fuera de este rango marcadas como pendientes (DEC-001 a DEC-019 no lo
están). Las preguntas abiertas `SUG-0xx` de §15 de las SPEC y los supuestos `P..` de `PREGUNTAS.md` no son DEC; los
que afectan a lo implementado aparecen en la tabla 2.

| DEC | SPEC(s) | Decisión (resumen de una línea, fiel al texto) | AC que la usan | ¿Está implementada y probada? | Estudiante | Comentario |
|---|---|---|---|---|---|---|
| DEC-020 † | 015 | `/start` sin enlace con exactamente una membresía activa reconoce al usuario y muestra el menú de su rol; sin perfil, con varias o solo inactivas se pide el enlace. | AC-015-05 | Sí. U `test_start_sin_payload_con_una_membresia_activa_reconoce` (`tests/unit/test_identidad_acceso.py`); matriz AC-015-05 Verde. | | |
| DEC-021 † | 010, 012 | Servicio: descripción ≤ 1000 caracteres, duración entero > 0 y ≤ 1440 min, nombre ≤ 120. | AC-010-03 | Sí. `NOMBRE_MAX`, `DESCRIPCION_MAX`, `DURACION_MAX_MIN` en `backend/src/modules/catalogo/domain/modelo.py`; matriz AC-010-03 Verde (`test_spec010_e2e.py`). | | |
| DEC-022 † | 010, 011 | Se permiten servicios con nombres repetidos en un lavadero (sin unicidad). | AC-010-02, AC-010-04 | Sí (comportamiento): el esquema no tiene unicidad de nombre. Matriz AC-010-02/04 Verde, pero la deuda de SPEC-010 dice "nombres repetidos permitidos (P10-02) sin prueba propia". Ver OBS-14. | | |
| DEC-023 † | 010 | El nombre `-` es válido para un servicio; solo en la descripción `-` significa "borrar". | AC-010-03, AC-010-04 | Sí. E10 `test_e2e_guion_en_nombre_no_es_borrado_y_en_duracion_es_invalido`; matriz AC-010-03/04 Verde. Ver OBS-14. | | |
| DEC-024 † | 011 | Precio de tarifa: entero en COP, > 0 y ≤ 10.000.000. | AC-011-02, AC-011-03, AC-011-10 | Sí. `PRECIO_MAX = 10_000_000` en `catalogo/domain/modelo.py`; check `ck_tarifa_precio`; matriz AC-011-02/03/10 Verde (`test_spec011_e2e.py`). | | |
| DEC-025 † | 011 | Se permiten tipos de vehículo con nombres repetidos (coherente con DEC-022). | AC-011-04, AC-011-05 | Sí. Citada en `tests/integration/test_catalogo_tipos_sql.py` y `test_spec011_e2e.py`; matriz Verde. | | |
| DEC-026 † | 011 | Tarifas y tipos no se eliminan; para dejar de ofrecer un par se desactiva servicio o tipo. | AC-011-07 | Sí. No existe caso de uso de borrado en `catalogo/application`; citada en `test_spec011_e2e.py`; matriz AC-011-07 Verde. | | |
| DEC-027 † | 001, 011 | Editar una tarifa reemplaza el valor; las reservas ya hechas conservan su precio. | AC-011-08 | Sí. La reserva guarda `precio` propio (`reserva.precio`); citada en `test_spec011_e2e.py`; matriz AC-011-08 Verde. | | |
| DEC-028 † | 011 | Se puede definir o editar la tarifa de un servicio o tipo inactivo; el par no se ofrece mientras alguno esté inactivo. | AC-011-11 | Sí. Citada en `test_spec011_e2e.py`; matriz AC-011-11 Verde. | | |
| DEC-029 † | 011 | Los tipos de vehículo se pueden reactivar; activar y desactivar son idempotentes y reversibles. | AC-011-07 | Sí. `ActivarTipoVehiculo` / `DesactivarTipoVehiculo` en `catalogo/application`; matriz AC-011-07 Verde. | | |
| DEC-030 † | 011 | Nombre del tipo de vehículo obligatorio, ≤ 120 caracteres. | AC-011-04, AC-011-05 | Sí. Matriz AC-011-04/05 Verde (`test_spec011_e2e.py`). | | |
| DEC-031 | 003 | Idempotencia por token generado al mostrar la confirmación; el doble envío devuelve la misma reserva con "ya estaba registrada". | AC-003-02 | Sí. `PrepararReserva` genera el token (`uuid4().hex`) y `ConfirmarReserva` lo busca bajo el bloqueo (`backend/src/modules/reservas/application/casos_uso.py`); índice único `uq_reserva_idempotencia`; matriz AC-003-02 Verde (E y C `test_reservas_concurrencia.py`). | | |
| DEC-032 | 003 | Sin regla de duplicado por contenido: un cliente puede tener dos reservas a la misma hora. | AC-003-02 | Sí. Citada en `tests/integration/test_reservas_sql.py`; matriz AC-003-02 Verde. | | |
| DEC-033 | 003 | Anticipación inclusiva (inicio ≥ ahora + mínimo e ≤ ahora + máximo), configurable, en la zona del lavadero y con reloj inyectable. | AC-003-04 | Sí. `validar_inicio` en `reservas/domain/franjas.py`; citada en `tests/unit/test_reservas_dominio.py`; matriz AC-003-04 Verde. | | |
| DEC-034 | 003, 004, 006, 012 | La reserva guarda el precio y la duración vigentes al crear. | AC-003-11 | Sí. Columnas `reserva.precio` (0001) y `reserva.duracion_minutos` (0002); matriz AC-003-11 Verde. | | |
| DEC-035 | 002, 003, 004, 007 | Solo cuentan para la capacidad las reservas activas ("por ahora `confirmada`; SPEC-004 y SPEC-007 definirán el resto"). | AC-003-06 | Sí, en la forma ampliada por DEC-064: `ESTADOS_ACTIVOS = (confirmada, en atencion)` en `reservas/domain/estado.py`. El texto de DEC-035 ("por ahora `confirmada`") quedó desactualizado. Matriz AC-003-06 Verde. | | |
| DEC-036 | 003 | Observaciones opcionales, ≤ 300 caracteres. | AC-003-12 | Sí. `OBSERVACIONES_MAX = 300` en `reservas/domain/modelo.py`; matriz AC-003-12 Verde. | | |
| DEC-037 | 003 | Solo el rol cliente reserva, y solo para sí mismo (en la demo se usa `/demo_rol`). | AC-003-12 | Sí. `self._autz.exigir(ctx, Rol.CLIENTE)` en `PrepararReserva`/`ConfirmarReserva`; citada en `tests/unit/test_telegram_reservas.py`; matriz Verde. | | |
| DEC-038 | 002, 003 | El cálculo de franjas libres son funciones puras en `reservas/domain`, reutilizadas por SPEC-002. | AC-003-03, AC-003-06, AC-003-08 | Sí. `inicios_libres`, `hay_cupo`, `mas_cercanos` en `reservas/domain/franjas.py`, usadas por `casos_uso.py` y `casos_uso_disponibilidad.py`; matriz Verde. | | |
| DEC-039 | 003, 012 | SPEC-003 solo lee los puestos desde `configuracion`; cambiarlos desde Telegram es de SPEC-012. | AC-003-06, AC-012-03 | Sí. Lectura por `LecturaConfiguracionApi`. Ojo: la lectura ocurre antes del `FOR UPDATE` del lavadero (OBS-28, aceptada). Matriz AC-003-06 y AC-012-03 Verde. | | |
| DEC-040 | 003, 005 | SPEC-003 no emite evento "reserva creada" ni crea tabla de eventos; SPEC-005 lee la tabla `reserva`. | AC-003-01 | Sí. `ConfirmarReserva` no escribe `recordatorio`; el aviso lo pide el handler (DEC-079). Citada en `test_reservas_sql.py` y `test_spec003_e2e.py`. | | |
| DEC-041 | 003 | La reserva guarda `duracion_minutos` (migración aditiva) y `fin = inicio + franjas × 30 min`. | AC-003-11 | Sí. `backend/migrations/versions/0002_reserva_duracion_minutos.py`; `fin_de_reserva` en `reservas/domain/franjas.py`; matriz AC-003-11 Verde. Ver OBS-32. | | |
| DEC-042 | 012 | SPEC-012 reutiliza `EditarServicio` para la duración y añade el menú "Horarios y puestos" (`hp:*`) con Puestos, Horario y Duración. | AC-012-01, AC-012-02, AC-012-11 | Sí. `interfaces/telegram/handlers/horarios_puestos.py`; matriz AC-012-01/02 Verde y AC-012-11 "Verde (BUG-012-01 cerrado)". | | |
| DEC-043 | 012 | Puestos: entero de 1 a 50; la entrada es solo dígitos. | AC-012-04, AC-012-05 | Sí. `PUESTOS_MIN`/`PUESTOS_MAX = 50` en `configuracion/domain/modelo.py`; matriz Verde. | | |
| DEC-044 | 012 | El sobrecupo lo calcula `reservas` con `ConsultarSobrecupo`; se muestra antes y después de guardar, máximo 10 franjas más "y N más". | AC-012-03, AC-012-06 | Sí. `reservas/application/casos_uso_sobrecupo.py`; matriz Verde. | | |
| DEC-045 | 012 | `ConfigurarPuestos` toma `FOR UPDATE` del lavadero, es idempotente y solo la ejecuta el administrador; la interfaz orquesta ambos casos de uso. | AC-012-05, AC-012-07 | Sí. `configuracion/application/casos_uso.py`; C `test_puestos_concurrencia.py`, U `test_puestos_sobrecupo.py`; matriz Verde. | | |
| DEC-046 | 012 | El horario se edita con el flujo de SPEC-009; reducir el horario no cancela ni advierte reservas. | AC-012-12 | Sí. Matriz AC-012-12 Verde (`test_spec012_e2e.py`). | | |
| DEC-047 | 012 | Ante `ErrorGuardado` se informa, se conserva el valor anterior y el reintento repite la confirmación. | AC-012-09 | Sí. Matriz AC-012-09 Verde. | | |
| DEC-048 | 001 | SPEC-001 es de solo lectura sobre `ConsultarCatalogo` y exige rol cliente en el handler. | AC-001-10 | Sí. `handlers/consulta_tarifas.py`; matriz AC-001-10 Verde (`test_spec001_e2e.py`). | | |
| DEC-049 | 001 | Formatos: precio "$15.000", duración "45 min"/"1 h"/"1 h 30 min"; servicios por nombre, 10 por página. | AC-001-01, AC-001-02, AC-001-05 | Sí. Matriz Verde (`test_spec001_e2e.py`). | | |
| DEC-050 | 001 | Estados vacíos y de error con mensaje propio; el error ofrece Reintentar. | AC-001-04, AC-001-07, AC-001-13 | Sí. Matriz Verde. | | |
| DEC-051 | 001 | Navegación `tf:*` con el servicio en memoria; estado perdido pide reabrir; sin atajo a reservar. | AC-001-12, AC-001-14 | Sí. Citada en `tests/unit/test_telegram_consulta_tarifas.py`; matriz Verde. | | |
| DEC-052 | 006 | "Mis reservas" abre Próximas (confirmada/en atención no terminadas, inicio ascendente) e Historial (todas, solo lectura). | AC-006-06, AC-006-09 | Sí. `reservas/application/casos_uso_historial.py`, `handlers/mis_reservas.py`; matriz Verde (`test_spec006_e2e.py`). | | |
| DEC-053 | 006 | Historial por inicio descendente, 5 por página, filtro "Solo realizadas" (= finalizadas). | AC-006-01, AC-006-04, AC-006-05 | Sí. `TAMANO_PAGINA = 5` en `casos_uso_historial.py`; matriz Verde. | | |
| DEC-054 | 006 | Fechas en la zona del lavadero `dd/mm/aaaa HH:MM`; etiquetas de estado derivadas de `EstadoReserva`. | AC-006-04, AC-006-10 | Sí. Matriz Verde. | | |
| DEC-055 | 006 | `ObtenerMiReserva` exige rol cliente, membresía dueña y lavadero; devuelve los datos guardados, sin `historial_estado` ni UUID. | AC-006-07, AC-006-08, AC-006-11 | Sí. Matriz Verde. | | |
| DEC-056 | 004 | Límite de modificar/cancelar = `reglas.limite_cambio_horas` (2 por defecto), inclusivo, con reloj inyectable. | AC-004-04, AC-004-08 | Sí. Matriz Verde (`test_spec004_e2e.py`). | | |
| DEC-057 | 004 | Modificar cambia solo fecha y hora; se conservan servicio, tipo, precio, duración y observaciones. | AC-004-01, AC-004-16 | Sí. `actualizar_inicio` en `reservas/infrastructure/sql.py` solo toca `inicio`/`fin`; matriz Verde. | | |
| DEC-058 | 004 | Modificar en dos pasos; la confirmación toma `FOR UPDATE` del lavadero y luego de la reserva (orden lavadero → reserva) y revalida todo. | AC-004-01, AC-004-03, AC-004-11 | Sí. `reservas/application/casos_uso_cambios.py`; C4 `test_cambios_concurrencia.py`; matriz Verde. | | |
| DEC-059 | 004, 008 | Al validar el cupo de la nueva fecha se excluye la propia reserva. | AC-004-10 | Sí. `ocupaciones(..., excluir_reserva_id)` en `reservas/infrastructure/sql.py`; matriz Verde. | | |
| DEC-060 | 004, 008 | Idempotencia: "ya estaba cancelada" / "ya estaba modificada" sin error ni historial; preparar con la misma fecha es error. | AC-004-12 | Sí. Citada en `test_telegram_cambios_reservas.py`; matriz Verde. Ver OBS-41. | | |
| DEC-061 | 004 | Trazabilidad sin columnas nuevas: una fila de `historial_estado` por modificación (confirmada → confirmada) y por cancelación; la fecha anterior no se guarda. | AC-004-01, AC-004-06 | Sí. Matriz Verde. | | |
| DEC-062 | 004 | Botones de acción "Modificar fecha", "Cancelar esta reserva", "Sí, cancelar reserva"; "Cancelar" solo aborta; el backend decide. | AC-004-15, AC-004-18 | Sí. Matriz Verde (BUG-004-01 cerrado). | | |
| DEC-063 | 004 | SPEC-004 no envía mensajes: el handler llama a `NotificacionesApi` tras el éxito (no en "ya estaba …"); un fallo no revierte. | AC-004-19 | Sí. `pedir_aviso` en `handlers/mis_reservas.py`; TA `test_telegram_avisos.py`, I4 `test_cambios_sql.py`, E5; matriz AC-004-19 Verde. | | |
| DEC-064 | 004 | Cancelada y finalizada no ocupan cupo; confirmada y en atención sí; al cancelar el cupo se libera de inmediato. | AC-004-06, AC-004-10 | Sí. `ESTADOS_ACTIVOS` en `reservas/domain/estado.py`; matriz Verde. | | |
| DEC-065 | 004 | Modificar no exige servicio/tipo activos ni tarifa vigente; usa `duracion_minutos` y franjas guardados. | AC-004-16 | Sí. Matriz Verde. | | |
| DEC-066 | 007 | Agenda de una fecha (hoy por defecto) con Ayer/Mañana/Otra fecha/Actualizar; el administrador la ve en solo lectura y solo el empleado cambia estados. | AC-007-01, AC-007-09, AC-007-10 | Sí. `handlers/agenda.py`; matriz Verde (`test_spec007_e2e.py`). "Otra fecha" acepta 1900-2200 (decisión de telegram-dev, no en la SPEC). | | |
| DEC-067 | 007 | Agenda por inicio ascendente, 8 por página, línea "HH:MM-HH:MM · servicio · tipo · cliente · estado". | AC-007-01 | Sí. `TAMANO_AGENDA = 8` en `casos_uso_agenda.py`; matriz Verde. | | |
| DEC-068 | 007 | Detalle con cliente, tipo, servicio, horas, duración, precio, observaciones y estado; cancelada no se muestra; finalizada sin botones. | AC-007-02, AC-007-08 | Sí. Matriz Verde. | | |
| DEC-069 | 007 | Transiciones en el dominio de `reservas` (único Enum); sin confirmación extra; repetición responde "ya estaba …". | AC-007-03, AC-007-04, AC-007-05, AC-007-11 | Sí. `TRANSICIONES` en `reservas/domain/estado.py`; matriz Verde. | | |
| DEC-070 | 007 | Sin restricción horaria para iniciar o finalizar; no se retrocede ni se reabre. | AC-007-12 | Sí. Matriz Verde. | | |
| DEC-071 | 007 | Cambiar el estado toma `FOR UPDATE` **de la fila de la reserva (no del lavadero)**; orden global lavadero → reserva; historial con la membresía del empleado. | AC-007-03, AC-007-04, AC-007-13 | **No como está escrita.** `CambiarEstadoReserva` (`reservas/application/casos_uso_agenda.py`) bloquea primero el lavadero y luego la reserva para evitar un interbloqueo real (P07-07, OBS-43). Los AC están en Verde (C7 `test_agenda_concurrencia.py`). La SPEC no se actualizó. | | |
| DEC-072 | 007 | Agenda leída en vivo; sin refresco automático; "Actualizar" repite la consulta. | AC-007-01, AC-007-16 | Sí. Citada en `test_spec007_e2e.py`; matriz Verde. | | |
| DEC-073 | 008 | El administrador modifica o cancela desde el detalle de la Agenda; no hay pantalla de búsqueda aparte. | AC-008-01, AC-008-18 | Sí. Callbacks `ag:mod`, `ag:cx`, `ag:cok` en `handlers/agenda.py`; matriz Verde (`test_spec008_e2e.py`). | | |
| DEC-074 | 008 | Política de administrador: cualquier reserva `confirmada`, sin dueño ni límite de 2 h, nueva fecha futura sin ventana mínima ni máxima. | AC-008-02, AC-008-07, AC-008-08, AC-008-11 | Sí en backend (`POLITICA_ADMINISTRADOR`, citada en `test_gestion_negocio_sql.py`). En Telegram el administrador solo ve los próximos 60 días con atención (P08-06/P08-09, OBS-50). | | |
| DEC-075 | 008 | El administrador puede cancelar o mover una confirmada cuya hora ya pasó; "futura" aplica solo a la nueva fecha. | AC-008-07, AC-008-06 | Sí. Citada en `tests/unit/test_gestion_negocio_dominio.py`; matriz Verde. | | |
| DEC-076 | 008 | Como en SPEC-004 solo cambian fecha y hora; no hay campo "motivo". | AC-008-02 | Sí. Matriz Verde. | | |
| DEC-077 | 008 | Tras el éxito el handler pide el aviso al cliente; el administrador no recibe avisos; el fallo no revierte. | AC-008-17 | Sí. `pedir_aviso` en `handlers/agenda.py`; citada en `test_spec008_e2e.py`; matriz Verde. | | |
| DEC-078 | 005 | Outbox `recordatorio` y job repetitivo **del `JobQueue` de python-telegram-bot** cada 30 s dentro del proceso del bot. | AC-005-02, AC-005-15 | **Parcial.** Outbox, 30 s y mismo proceso: sí. No usa `JobQueue`: es un bucle `asyncio` (`ejecutar_periodicamente` en `notificaciones/application/bucle.py`) que `interfaces/telegram/avisos.py` arranca en `post_init` y cancela en `post_stop` (P05-05). Matriz Verde (B5 `test_notificaciones_bucle.py`, E5). | | |
| DEC-079 | 005 | Los handlers piden el aviso tras el commit de la reserva; `reservas` no depende de `notificaciones`; aviso de mejor esfuerzo, no atómico. | AC-005-01, AC-005-16 | Sí. `pedir_aviso` en `interfaces/telegram/avisos.py`; matriz Verde. Contradice ADR-003 de `ARQUITECTURA.md` ("misma transacción"). | | |
| DEC-080 | 005 | `recordatorio.tipo` ∈ confirmacion, recordatorio_1, recordatorio_2, cambio, cancelacion; estado ∈ pendiente, enviado, fallido, anulado; sin migración. | AC-005-17 | Sí. `TipoAviso`/`EstadoAviso` en `notificaciones/domain/modelo.py`; sin CHECK en BD; matriz Verde. | | |
| DEC-081 | 005 | `programado_para = inicio − aviso_N_horas` solo si es ahora o futuro; recordatorio exige reserva confirmada con cita futura y con > 15 min de retraso se anula; confirmación, cambio y cancelación se envían siempre. | AC-005-02, AC-005-05, AC-005-06, AC-005-07, AC-005-11 | Sí. `plan_recordatorios` y `debe_enviarse` (`RETRASO_MAXIMO_RECORDATORIO = 15 min`) en `notificaciones/domain/modelo.py`. Detalle no escrito en la DEC: la regla de 15 min solo se evalúa en el primer intento. Matriz Verde. | | |
| DEC-082 | 005 | Modificar anula `recordatorio_*` pendientes y crea nuevos más `cambio`; cancelar anula y crea `cancelacion`; todo en una transacción de `notificaciones`. | AC-005-03, AC-005-04 | Sí. `anular_pendientes` en `notificaciones/infrastructure/sql.py`, serializado con `pg_advisory_xact_lock` (P05-12, sin índice único parcial); matriz Verde. | | |
| DEC-083 | 005 | Puerto `EnviadorMensajes`, lotes de 20 con `FOR UPDATE SKIP LOCKED`, `intentos + 1` al reclamar; 3 intentos con 60 s; `Forbidden` → fallido; sin datos personales en el log. | AC-005-08, AC-005-09, AC-005-10, AC-005-12 | Sí. `LOTE`, `MAX_INTENTOS`, `ESPERA_REINTENTO` en `notificaciones/domain/modelo.py`; `EnviadorTelegram` en `interfaces/telegram/avisos.py`; citada en `test_spec005_e2e.py`. `BadRequest` se trata como transitorio (P05-16). | | |
| DEC-084 | 005 | Texto fijo en español sin UUID, compuesto al enviar con datos actuales; destinatario solo el cliente dueño. | AC-005-01, AC-005-03, AC-005-14 | Sí. `texto_aviso` en `interfaces/telegram/avisos.py`; matriz Verde. Ver OBS-47 y P05-17 (los dos recordatorios comparten texto). | | |
| DEC-085 | 005 | Cada fila lleva `lavadero_id`; el aviso se compone leyendo la reserva con ese `lavadero_id`; reserva ausente anula la fila. | AC-005-13 | Sí. Matriz Verde; el caso "reserva inexistente" solo se prueba en integración y dominio por la FK (OBS-52). | | |
| DEC-086 | 014 | Un reporte "Resumen" con cuatro secciones; periodo por botones o `dd/mm/aaaa dd/mm/aaaa`; fechas locales inclusivas, máximo 366 días, se admiten futuros. | AC-014-02, AC-014-04, AC-014-05, AC-014-15 | Sí. `MAX_DIAS_PERIODO = 366` en `consultas/domain/reportes.py`; matriz Verde (`test_spec014_e2e.py`). | | |
| DEC-087 | 014 | "Reservas por periodo" = total, desglose por estado y conteo por día. | AC-014-01, AC-014-06 | Sí. Matriz Verde. | | |
| DEC-088 | 014 | "Servicios más solicitados" = top 5 por reservas no canceladas, empate por nombre, con inactivos. | AC-014-07 | Sí. Matriz Verde. | | |
| DEC-089 | 014 | Ocupación = franjas no canceladas ÷ (franjas del horario × puestos vigentes) × 100, un decimal, sin tope, con horario y puestos actuales. | AC-014-08, AC-014-09 | Sí. Citada en `tests/unit/test_reportes_dominio.py`; matriz Verde. | | |
| DEC-090 | 014 | Cancelaciones = total, % y desglose cliente / negocio según el rol del responsable de la fila de `historial_estado` que pasó a `cancelada`. | AC-014-10 | Sí, con **BUG-014-01 abierto**: el código usa el rol **actual** de la membresía (`ReportesSql`, `consultas/infrastructure/sql.py`). Matriz AC-014-10 "Verde (con BUG-014-01 abierto)". | | |
| DEC-091 | 014 | `consultas` es solo lectura, SQL filtrado por `lavadero_id`, en vivo y sin caché, sin dinero; solo administrador. | AC-014-12, AC-014-13, AC-014-14 | Sí. Matriz Verde. | | |
| DEC-092 | 014 | Página 1 = resumen, siguientes = detalle por día; los botones llevan el periodo (`rp:r:...`); "Actualizar" repite. | AC-014-01, AC-014-14, AC-014-17 | Sí. `handlers/reportes.py`; matriz Verde. Ver OBS-45. | | |
| DEC-093 | 002 | "Ver disponibilidad" como consulta independiente (`dp:*`) además de los pasos de SPEC-003; no se modifica `ConsultarFranjasLibres`. | AC-002-01, AC-002-15 | Sí. `handlers/disponibilidad.py`, `casos_uso_disponibilidad.py`; citada en `test_spec002_e2e.py`. | | |
| DEC-094 | 002 | La disponibilidad depende de la duración del servicio, no del tipo: no pide tipo ni exige tarifa. | AC-002-09 | Sí. Citada en `test_spec002_e2e.py`; matriz Verde. | | |
| DEC-095 | 002 | Fechas ofrecidas = días con atención de la ventana; "otras fechas" = hasta 5 días con cupo, los más cercanos. | AC-002-02, AC-002-03, AC-002-06 | Sí. Citada en `tests/unit/test_disponibilidad_dominio.py`; matriz Verde. | | |
| DEC-096 | 002 | Consulta informativa: inicios en líneas de 6 horas (máx. 48 al día); "Reservar este servicio" abre SPEC-003 desde el principio. | AC-002-01, AC-002-15 | Sí. Matriz Verde. | | |
| DEC-097 | 002 | Se avisa que puede estar desactualizada; "Actualizar" relee; la reserva revalida al confirmar; sin caché ni bloqueo. | AC-002-12 | Sí. Matriz Verde. | | |
| DEC-098 | 002 | SPEC-002 reutiliza las funciones puras de `reservas/domain` y solo la consulta el cliente; coherencia con `preparar_reserva` probada para un par con tarifa. | AC-002-10, AC-002-14 | Sí. Matriz Verde. | | |

## 2. Estado de las 15 SPEC

Versión y estado copiados de la tabla de cabecera de cada SPEC (no se modificaron). "AC" = cubiertos / total según el
Resumen de la matriz. "Alineada" = la SPEC describe lo que hace el código; "No" = hay diferencias listadas en la
columna siguiente (fuente: matriz, `bugs.md`, `PREGUNTAS.md`, `MEJORAS-PENDIENTES.md` y el código).

| SPEC | Versión | Estado actual (literal) | AC | ¿Alineada con lo implementado? | AC o comportamientos implementados que no aparecen en la SPEC (o que difieren) |
|---|---|---|---|---|---|
| 001 | 0.2 | Borrador v0.2, pendiente de aprobación del estudiante | 14 / 14 | Sí | RNF-001-01 sin prueba de rendimiento propia (deuda, no comportamiento). |
| 002 | 0.2 | Borrador v0.2, pendiente de aprobación del estudiante | 15 / 15 | Sí | Las fechas de "Ver disponibilidad" las calcula la interfaz con la configuración (P02-07). |
| 003 | 0.2 | Borrador v0.2, pendiente de aprobación del estudiante | 12 / 12 | Parcial | DEC-035 dice "por ahora `confirmada`" pero el código cuenta `confirmada` y `en atencion` (DEC-064). "Cancelar" en el resumen sube a Observaciones (P03-29, OBS-24). Puestos leídos antes del bloqueo (OBS-28). Marcas de prueba `RNF-003-01`. |
| 004 | 0.2 | Borrador v0.2, pendiente de aprobación del estudiante | 19 / 19 | Parcial | "Cancelar" dentro de Modificar vuelve al detalle (P04-11); el literal "franja no disponible" se muestra como "Ese horario ya no está disponible." (OBS-40); la hora actual aparece en la lista de horas (OBS-41). |
| 005 | 0.2 | Borrador v0.2, pendiente de aprobación del estudiante | 17 / 17 | **No** | DEC-078 y §contexto dicen `JobQueue`; el código usa un bucle `asyncio` en `post_init` (P05-05). Unicidad de pendientes con `pg_advisory_xact_lock` (P05-12). `BadRequest` transitorio (P05-16). Mismo texto para los dos recordatorios (P05-17). La regla de 15 min solo en el primer intento. Aviso al dueño aunque su membresía esté desactivada (P05-14). La variable `RECORDATORIOS_POLL_SEGUNDOS` existe en `config.py` y `.env.example` pero el intervalo usado es la constante `INTERVALO_SEGUNDOS = 30.0`. |
| 006 | 0.2 | Borrador v0.2, pendiente de aprobación del estudiante | 14 / 14 | Sí | El caso de uso vive en `reservas` (`casos_uso_historial.py`), no en `consultas` como dice `ARQUITECTURA.md` (diferencia de arquitectura, no de la SPEC). |
| 007 | 0.2 | Borrador v0.2, pendiente de aprobación del estudiante | 17 / 17 | **No** | DEC-071 (bloqueo solo de la reserva) difiere del código (lavadero → reserva, P07-07, OBS-43). "Otra fecha" acepta 1900-2200 (`FECHA_MIN`/`FECHA_MAX`, BUG-007-01). Texto `AG_ERROR_GUARDADO` redactado por telegram-dev. La fachada `AtencionApi` no la consume Telegram (P07-10). |
| 008 | 0.2 | Borrador v0.2, pendiente de aprobación del estudiante | 18 / 18 | Parcial | Telegram ofrece solo los próximos 60 días con atención (`AG_DIAS_MODIFICAR = 60`, P08-06/P08-09, OBS-50) aunque DEC-019/DEC-074 permiten cualquier fecha futura. Literal de AC-008-14 sin tilde (OBS-51). |
| 009 | **0.1** | Borrador v0.1 — pendiente de aprobación humana | 4 / 4 | **No (v0.1)** | No tiene tabla de DEC propias. Implementado por supuestos de `PREGUNTAS.md`: todos los valores de reglas > 0 (P09-01); mínimo = máximo se rechaza (P09-02); varios tramos por día, día sin tramos = cerrado, la semana se reemplaza completa (P09-04); datos obligatorios = nombre y zona horaria IANA, sin dirección ni teléfono (P09-05); cambiar zona o reglas no toca reservas ni recordatorios (P09-08/09); lavadero activo de la sesión (P09-10, OBS-05); edición de un día por vez (P09-11); caché de `ExisteLavadero` (OBS-04). Marcas `RNF-009-01` y prueba de estrés de 10 administradores (P13-16). |
| 010 | 0.2 | Borrador v0.2 — pendiente de aprobación humana | 6 / 6 | Sí | Sin prueba propia de nombres repetidos (deuda). |
| 011 | 0.2 | Borrador v0.2 — pendiente de aprobación humana | 12 / 12 | Sí | La paginación de tipos no se hace en SQL (P11-18, mejora). |
| 012 | 0.2 | Borrador v0.2, pendiente de aprobación del estudiante | 12 / 12 | Parcial | El literal `HORARIO_CANCELADO` de AC-012-11 se muestra ahora con emoji y tilde (rama ui-emojis; las e2e lo comparan con `TextoVisible`). Carrera `ConfigurarPuestos` vs `ConfirmarReserva` aceptada (P12-02, OBS-28/36). |
| 013 | **0.1** | Borrador v0.1 — pendiente de aprobación humana | 4 / 4 | **No (v0.1)** | No tiene tabla de DEC propias; sus SUG-013 siguen "Pendiente". Implementado por supuestos: vincular un ID sin perfil con nombre opcional y marcador `Empleado <id>` (P13-01, OBS-10); cliente desactivado no se vincula (P13-03); vincular de nuevo reactiva a un empleado desactivado (P13-04); desactivar por `usuario_id`, el administrador no se desactiva a sí mismo (P13-05); listado con activos e inactivos, 10 por página (P13-07); doble vinculación concurrente (P13-09). Sin camino empleado → cliente. Marca `RNF-013-01`. |
| 014 | 0.2 | Borrador v0.2, pendiente de aprobación del estudiante | 17 / 17 | **No** | AC-014-10 / DEC-090: el código clasifica por el rol actual (BUG-014-01 abierto, P14-07). El detalle por día incluye días con cero (P14-06). |
| 015 | 0.2 | Borrador v0.2 — pendiente de aprobación humana | 5 / 5 | Parcial | `/demo_rol` (modo demo, [`DEMO.md`](../DEMO.md)) no está en ninguna SPEC. Nombre normalizado y global por usuario (P15-03). Marca `RF-015-01` (`/miid`) fuera de los AC. |

Transversal (rama `feat/ui-emojis`): los textos que citan las SPEC ahora llevan emoji de título y tildes; las e2e los
comparan con `tests/helpers_telegram.TextoVisible`. Si se exige el literal exacto, hay que actualizar los literales
de las SPEC ([`MEJORAS-PENDIENTES.md`](../MEJORAS-PENDIENTES.md)).

## 3. Hallazgos abiertos o aceptados de `bugs.md`

Solo los que siguen abiertos, fueron aceptados sin corrección o piden una decisión. Los cerrados (BUG-004-01,
BUG-006-01, BUG-007-01, BUG-007-02, BUG-009-01, BUG-011-01, BUG-012-01, BUG-012-02, OBS-01, OBS-17) no se listan.

| ID | SPEC / AC | Hallazgo (resumen) | Estado en `bugs.md` | Prueba que fija el comportamiento actual | Decisión del estudiante |
|---|---|---|---|---|---|
| BUG-014-01 | 014 / AC-014-10, DEC-090 | Una cancelación hecha por un cliente que luego pasa a empleado cuenta como "por el negocio" (se usa el rol actual de la membresía). Sugerencias registradas: comparar responsable con dueño (sin migración) o guardar el rol en `historial_estado` (con migración). | ABIERTO (severidad baja); `MEJORAS-PENDIENTES.md` lo da como "aceptado para el MVP" | `tests/e2e/test_spec014_e2e.py::test_e2e_bug_014_01_la_cancelacion_de_un_cliente_que_luego_pasa_a_empleado_cuenta_como_del_negocio` | |
| OBS-10 | 013 / P13-10 | Al vincular sin nombre el listado muestra `Empleado <telegram_id>` aunque el empleado ya abrió el bot; no hay caso de uso para actualizar el nombre (propuesta `ActualizarNombreUsuario`). | Abierta, pendiente de decisión | `test_e2e_vincular_sin_nombre_usa_marcador_p13_01` | |
| OBS-14 | 010 / P10-02, DEC-022, DEC-023 | El nombre `-` es válido y no hay unicidad de nombres por lavadero. | Abierta | `test_e2e_guion_en_nombre_no_es_borrado_y_en_duracion_es_invalido` | |
| OBS-28 | 003, 012 / P12-02 | `ConfirmarReserva` lee los puestos antes de `bloquear_lavadero`; una confirmación simultánea con `ConfigurarPuestos` puede quedar en sobrecupo. Mejora posible: releer los puestos dentro del bloqueo. | Limitación conocida aceptada | `test_configurar_puestos_espera_el_bloqueo_del_lavadero` (solo `ConfigurarPuestos`); sin e2e de la carrera (OBS-36) | |
| OBS-47 | 005 / DEC-081, DEC-084 | Si el cliente cancela antes del primer tick recibe juntos "confirmada" y "cancelada"; una confirmación atrasada muestra la fecha nueva. Se deja al estudiante decidir si anular la confirmación pendiente al cancelar. | Informativa; `MEJORAS-PENDIENTES.md`: "aceptado" | E5 (`test_spec005_e2e.py`) | |
| OBS-04 | 009, 015 / P09-07 | `ExisteLavadero` cachea para siempre las respuestas positivas; si algún día se dan de baja lavaderos habría que invalidar. | Observación | Sin prueba de invalidación (no existe) | |
| OBS-05 | 009 / P09-10 | Un administrador con dos membresías y sin `/start <lavadero_id>` en la sesión recibe "enlace no válido"; falta selector de lavadero. | Observación (fuera de SPEC-009) | `test_e2e_admin_de_dos_lavaderos...` | |
| OBS-11 | 013 / RNF-013-01 | Peor operación 0.84-0.95 s frente a 1.5 s: poco margen. `MEJORAS-PENDIENTES.md` registra además un ERROR intermitente en `test_rendimiento_spec013`. | Riesgo | `tests/integration/test_rendimiento_spec013.py` | |
| OBS-19 | 011 | En `crear_nombre` de un tipo nuevo no se verifica que exista el flujo en memoria; es inocuo. | Abierta (UX menor) | No se probó como requisito | |
| OBS-23 | 003 | Un botón de fecha forzado fuera de la ventana responde "No hay horas libres" en lugar de "Esa fecha no está permitida". | Abierta (UX menor; no viola un AC) | `test_e2e_fecha_forzada_fuera_de_ventana_se_rechaza_y_no_ofrece_horas` | |
| OBS-32 | 003, 006 / DEC-041 | Una reserva de 45 min muestra "Duración: 45 min" pero "Fin" 60 min después. | Informativa | `test_e2e_detalle_muestra_servicio_tipo_inicio_fin_duracion_precio_estado_y_observaciones` | |
| OBS-33 | transversal | Un botón viejo sin paso vigente no tiene handler: el bot no responde. | Informativa (UX) | Arnés `hay_handler(...)` falso | |
| OBS-40 / OBS-51 | 004 / AC-004-03; 008 / AC-008-14 | Los literales de la SPEC se muestran con otro texto ("Ese horario ya no está disponible.") o sin tilde; se aceptaron como equivalentes. | Aceptadas | Sin prueba del literal exacto | |
| OBS-41 | 004 / P04-07, P04-12 | La lista de horas de modificar incluye la hora actual; un callback forjado sobre una reserva no confirmada solo se rechaza al elegir la fecha. | Informativa | E4 | |
| OBS-43 | 007 / DEC-071 | El cambio de estado bloquea lavadero → reserva, no solo la reserva como dice DEC-071. | Informativa (decisión de backend-dev) | C7 `test_agenda_concurrencia.py` | |
| OBS-45 | 014 / DEC-092 | Las páginas de detalle del reporte miden ~3845-3850 caracteres (bajo 4096). | Informativa | E14 | |
| OBS-50 | 008 / P08-06 | Telegram limita al administrador a los próximos 60 días con atención; el backend acepta cualquier fecha futura. | Informativa | E8 (día 45 ofrecido y aceptado) | |

## 4. Lo que este checklist no pudo verificar

- No se ejecutó la suite de pruebas: las columnas de "probada" se basan en `matriz-AC-pruebas.md` y `junit.xml`
  (corrida del 2026-11-27 en `feat/ui-emojis`, 2382 pasadas) y en la lectura del código.
- No se consultó la base de datos (Docker no estaba en ejecución).
