# SPEC-005 — Notificaciones

| Campo | Valor |
|-------|-------|
| Versión | 0.2 |
| Estado | Borrador v0.2, pendiente de aprobación del estudiante |
| Funcionalidad | Notificaciones |
| Actores | Cliente |
| Generado | 2026-11-14 (automático); v0.2 alineada el 2026-11-21 |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Avisar al cliente por Telegram de la confirmación, los recordatorios y los cambios o cancelaciones de su reserva.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Notificaciones: por Telegram: confirmación, recordatorios (por defecto 24 horas y 1 hora antes de la cita, configurables), avisos de cambio y de cancelación.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Cliente**

## 5. Requisitos funcionales
- **RF-005-01** [HU-C07] Como cliente, quiero recibir por Telegram la confirmación, los recordatorios y los avisos de cambio o cancelación de la reserva, para estar informado sobre el estado de mi cita.
  - Mecanismo simple dentro del proceso del bot: tabla `recordatorio` como outbox y un job repetitivo del `JobQueue` de python-telegram-bot cada 30 segundos (DEC-078). Los handlers de reservar, modificar y cancelar programan los avisos con `NotificacionesApi` (DEC-079).

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-005-03 | Latencia | El mensaje se entrega como máximo 1 minuto después del evento o de la hora programada | **1 minuto** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-09:** Modificar o cancelar una reserva libera el espacio ocupado y notifica a las partes afectadas (en el MVP, el cliente dueño de la reserva, DEC-084).
- **BR-15:** Los recordatorios se envían por defecto 24 horas y 1 hora antes de la cita (configurable: `reglas.aviso_1_horas` y `aviso_2_horas`) y se reprograman o anulan si la reserva cambia o se cancela.
- **BR-17:** Todo dato lleva el `lavadero_id`; cada aviso se compone solo con datos del lavadero de su fila (DEC-085).

## 8. Flujos principales
- **Programación (síncrona, por el handler):** `confirmar_reserva` con `ya_registrada = False` → `NotificacionesApi.al_confirmar(reserva)` inserta `confirmacion` (programada para ahora) y `recordatorio_1` y `recordatorio_2` (cita − `aviso_N_horas`, solo si esa hora es ahora o futura). `confirmar_modificacion` → `al_modificar(reserva)` anula los `recordatorio_*` pendientes, inserta nuevos con el nuevo inicio y un `cambio`. `confirmar_cancelacion` → `al_cancelar(reserva)` anula los `recordatorio_*` pendientes e inserta `cancelacion`. Todo en una transacción corta de `notificaciones`.
- **Envío (job cada 30 s dentro del bot):** el job reclama hasta 20 filas `pendiente` con `programado_para <= ahora` (`FOR UPDATE SKIP LOCKED`, ADR-003) → para cada una lee la reserva por `ReservasApi`, comprueba que siga vigente (recordatorios) → compone el texto → lo envía al `telegram_id` del cliente con el puerto `EnviadorMensajes` → marca `enviado` (con `enviado_en`) y actualiza `intentos`.

## 9. Flujos alternativos
- **HU-C07 (alternativo):** el cliente bloqueó el bot (Telegram responde `Forbidden`) → el sistema marca la fila `fallido` sin reintentar, lo registra sin datos personales y sigue con las demás.
- **HU-C07 (excepción):** error de red o de la API de Telegram (`TimedOut`, `NetworkError`, `RetryAfter`, 5xx) → el sistema reintenta en 60 segundos, hasta 3 intentos en total; al tercer fallo marca `fallido`.
- **HU-C07 (alternativo 2):** la reserva ya no está vigente al enviar un recordatorio (cancelada, finalizada, en atención, inexistente, o su cita ya pasó) → la fila se marca `anulado` sin enviar.
- **HU-C07 (alternativo 3):** reinicio del bot con filas pendientes → siguen en la base de datos y el primer tick las procesa; un recordatorio con más de 15 minutos de retraso sobre su hora se marca `anulado` sin enviar; la confirmación, el cambio y la cancelación atrasados sí se envían (DEC-081).
- **HU-C07 (alternativo 4):** la cita está a menos de 24 horas (o del `aviso_1`) al reservar → el recordatorio cuya hora ya pasó no se programa; los demás sí.
- **HU-C07 (excepción 2):** falla la programación de avisos (error técnico) tras crear la reserva → la reserva se mantiene, el usuario ve el resultado exitoso y el fallo se registra (el aviso es de mejor esfuerzo, P05-02).

## 10. Casos límite
- **HU-C07:** el cliente ha bloqueado el bot (AC-005-09).
- **HU-C07:** error en la API de Telegram (AC-005-10).
- Reinicio del servicio con recordatorios pendientes (AC-005-11).
- Cita muy próxima al reservar: no se programan recordatorios con hora pasada (AC-005-05).
- Modificar o cancelar mientras un recordatorio está siendo enviado: se verifica la vigencia al enviar (AC-005-07).
- Dos ticks simultáneos (AC-005-12).
- Confirmación del equipo de los casos límite: **pendiente** (SUG-005-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-005-01** [HU-C07.CA-1] Dado el cliente crea una reserva, cuando se confirma, entonces se inserta un aviso `confirmacion` y el job lo entrega al cliente dueño con servicio, tipo de vehículo, fecha y hora (zona del lavadero) y precio; un doble envío (`ya_registrada = True`) no genera un segundo aviso.
- **AC-005-02** [HU-C07.CA-2] Dado la reserva está confirmada, cuando se acercan `aviso_1_horas` (24 h) y `aviso_2_horas` (1 h) antes de la cita, entonces el cliente recibe un recordatorio en cada momento: se programan `recordatorio_1` y `recordatorio_2` con `programado_para = inicio − horas` y el job los envía en el primer tick con `programado_para <= ahora` (reloj inyectable), como máximo 60 segundos después de su hora (RNF-005-03).
- **AC-005-03** [HU-C07.CA-3] Dado la reserva es modificada o cancelada, cuando se ejecuta el cambio (por el cliente o por el administrador), entonces el cliente recibe un aviso `cambio` (con la nueva fecha y hora) o `cancelacion`; ambos se envían aunque lleguen con retraso.
- **AC-005-04** [HU-C07.CA-4] Dado la reserva se modifica o se cancela, cuando existen recordatorios pendientes, entonces al modificar se anulan y se crean nuevos con el nuevo inicio (nunca dos pendientes del mismo tipo para la misma reserva) y al cancelar se anulan todos; los ya `enviado` no se tocan.
- **AC-005-05** (nuevo) Dado una cita para dentro de 1 hora 30 minutos con avisos de 24 h y 1 h, cuando se confirma, entonces solo se programa el de 1 h; con la cita exactamente a 24 h se programa `recordatorio_1` con `programado_para = ahora` (inclusivo).
- **AC-005-06** (nuevo, DEC-081) Dado los avisos configurados (por ejemplo 48 h y 3 h), cuando se programa, entonces se usan esos valores; cambiar la configuración después no reprograma recordatorios ya existentes.
- **AC-005-07** (nuevo, DEC-081) Dado un recordatorio pendiente de una reserva ya cancelada, finalizada o en atención, o inexistente, o cuya cita ya pasó, cuando el job lo procesa, entonces se marca `anulado` y no se envía nada.
- **AC-005-08** (nuevo, DEC-083) Dado un envío correcto, cuando el job termina, entonces la fila queda `enviado` con `enviado_en` e `intentos` actualizados y no se vuelve a enviar.
- **AC-005-09** (nuevo, HU-C07 alternativo) Dado el cliente bloqueó el bot (`Forbidden`), cuando el job intenta enviar, entonces la fila queda `fallido` sin reintentos, el fallo se registra sin nombre ni `telegram_id` y la cola sigue con las demás filas.
- **AC-005-10** (nuevo, HU-C07 excepción) Dado un error transitorio de Telegram, cuando el job envía, entonces reintenta 60 segundos después hasta 3 intentos en total; si el segundo funciona se envía un solo mensaje y queda `enviado`; si los tres fallan queda `fallido`.
- **AC-005-11** (nuevo, DEC-081) Dado el bot se reinicia con filas pendientes, cuando arranca el job, entonces las procesa en el primer tick: un recordatorio con más de 15 minutos de retraso se marca `anulado` sin enviar y los avisos de confirmación, cambio y cancelación pendientes se envían.
- **AC-005-12** (nuevo, ADR-003) Dado dos ticks simultáneos sobre las mismas filas, cuando corren a la vez, entonces cada fila se envía una sola vez (`FOR UPDATE SKIP LOCKED`).
- **AC-005-13** (nuevo, P0-07) Dado una fila de otro lavadero o con una reserva inexistente, cuando el job la procesa, entonces compone el texto solo con datos del lavadero de la fila; si la reserva no existe en ese lavadero, la fila queda `anulado`.
- **AC-005-14** (nuevo, DEC-084) Dado cualquier aviso, cuando se compone, entonces no contiene UUID, usa la zona del lavadero, no supera 4096 caracteres y se envía solo al cliente dueño de la reserva (nunca al administrador ni a otro usuario).
- **AC-005-15** (nuevo, DEC-078) Dado el bot en marcha, cuando arranca la aplicación, entonces el job está registrado cada 30 segundos y un error inesperado dentro de un tick se captura y se registra sin detener los ticks siguientes.
- **AC-005-16** (nuevo, DEC-079, P05-02) Dado que falla la programación de avisos tras crear, modificar o cancelar una reserva, cuando el handler termina, entonces el cambio de la reserva se mantiene, el usuario ve el resultado exitoso y el fallo se registra.
- **AC-005-17** (nuevo, DEC-080) Dado las filas de `recordatorio`, cuando se crean, entonces `tipo` es uno de `confirmacion`, `recordatorio_1`, `recordatorio_2`, `cambio`, `cancelacion` y `estado` uno de `pendiente`, `enviado`, `fallido`, `anulado`, con `lavadero_id`, sin migración nueva.

## 12. Dependencias
**Construido (lectura del código, 2026-11-21):**

- Tabla `recordatorio` (migración 0001): `lavadero_id`, `reserva_id`, `tipo`, `programado_para`, `estado` (default `pendiente`), `intentos`, `enviado_en`, con índices `ix_recordatorio_pendientes (estado, programado_para)` y `ix_recordatorio_reserva`. Sin CHECK sobre `tipo` ni `estado`.
- `configuracion`: `ReglasDto.aviso_1_horas` (24) y `aviso_2_horas` (1). `Clock` inyectable. `ReservaDto`, `ReservasApi`. Telegram: `crear_aplicacion` sin `JobQueue` ni envío de mensajes fuera de las respuestas.
- `notificaciones`: paquete vacío (módulo previsto). SPEC-003 no escribe avisos (DEC-040).

**Falta (backend-dev):** módulo `notificaciones` con dominio (tipos, estados, plan de avisos como función pura), puertos `RecordatorioRepo` (con `reclamar_pendientes(ahora, limite)` por `FOR UPDATE SKIP LOCKED`, `anular_pendientes(reserva)`, `marcar_*`), `EnviadorMensajes` y lectura de la reserva para el aviso, casos de uso `AlConfirmar`, `AlModificar`, `AlCancelar` y `ProcesarPendientes(ahora)` y la fachada `NotificacionesApi`; `ReservasApi.obtener_para_aviso(lavadero, reserva_id)`; consulta del `telegram_id` del cliente dueño en `identidad_acceso`. Sin migración.
**Falta (telegram-dev):** adaptador `EnviadorTelegram` (puerto `EnviadorMensajes`), registro del job con `application.job_queue.run_repeating(..., interval=30, first=5)` en `crear_aplicacion`, textos en `mensajes.py` y las llamadas a `NotificacionesApi` en los handlers de SPEC-003, SPEC-004 y SPEC-008. Requiere el extra `python-telegram-bot[job-queue]` (APScheduler) en `pyproject` (P05-05).

**Entre SPEC:**

- SPEC-003 Creación de reserva (origen del aviso de confirmación)
- SPEC-004 y SPEC-008 (origen de avisos de cambio y cancelación)
- SPEC-009 Configuración (horas de aviso, zona horaria)
- SPEC-015 Identificación y acceso por Telegram (el `telegram_id` del cliente)

## 13. Restricciones
- No hay restricciones adicionales documentadas en el documento de alcance. Las restricciones técnicas (plataforma, APIs, base de datos, despliegue) se definen en la etapa de arquitectura (guía §2.10) y se agregan aquí cuando existan.

## 14. Fuera de alcance
- Pagos en línea, pasarelas de pago y cualquier manejo de dinero (solo se **muestran** tarifas).
- Facturación electrónica y contabilidad.
- Control de inventario de insumos y nómina del lavadero.
- Recogida o entrega del vehículo a domicilio.
- Integración obligatoria con otros aplicativos (cualquier integración es complementaria y no condiciona el funcionamiento básico).
- Aplicación móvil nativa o web independiente de Telegram.
- Definiciones tecnológicas (lenguaje, framework, base de datos, arquitectura) en este documento.

## 15. Preguntas abiertas
_El documento de contexto no tiene preguntas abiertas (OPEN-Q)._

**Decisiones tomadas que aplican a esta SPEC:**

| ID | Decisión | Se refleja en |
|----|----------|---------------|
| DEC-004 | Recordatorios 24 h y 1 h antes de la cita, configurables. | BR-15 |
| DEC-078 | Mecanismo simple: la tabla `recordatorio` es el outbox y un job repetitivo (`JobQueue` de python-telegram-bot, cada 30 s, dentro del proceso del bot) envía las filas vencidas; no hay proceso aparte (ADR-003 adaptado al prototipo). (pendiente de aprobación del estudiante) | AC-005-02, AC-005-15 |
| DEC-079 | Quién programa: los handlers de reservar, modificar y cancelar (SPEC-003, 004 y 008) llaman a `NotificacionesApi` tras el commit de la reserva; así `reservas` no depende de `notificaciones` y se conserva DEC-040. El aviso es de mejor esfuerzo: no es atómico con la reserva (P05-02) y no se genera en los resultados "ya estaba …". (pendiente de aprobación del estudiante) | AC-005-01, AC-005-16 |
| DEC-080 | Tipos de `recordatorio.tipo`: `confirmacion`, `recordatorio_1`, `recordatorio_2`, `cambio`, `cancelacion`; estados: `pendiente`, `enviado`, `fallido`, `anulado`; no hace falta migración. (pendiente de aprobación del estudiante) | AC-005-17 |
| DEC-081 | Recordatorios: `programado_para = inicio − aviso_N_horas` (valores de la configuración al programar, sin reprogramar al cambiarla), solo si es ahora o futuro; al enviar se exige reserva `confirmada` con cita futura, y uno con más de 15 minutos de retraso se anula sin enviar; la confirmación, el cambio y la cancelación se envían siempre, aunque lleguen tarde. (pendiente de aprobación del estudiante) | AC-005-02, AC-005-05, AC-005-06, AC-005-07, AC-005-11 |
| DEC-082 | Reprogramar o anular: modificar anula los `recordatorio_*` pendientes y crea nuevos más un `cambio`; cancelar anula los pendientes y crea `cancelacion`; los ya enviados no se tocan; todo en una transacción de `notificaciones`. (pendiente de aprobación del estudiante) | AC-005-03, AC-005-04 |
| DEC-083 | Envío: puerto `EnviadorMensajes` (adaptador de Telegram), lotes de 20 con `FOR UPDATE SKIP LOCKED`, reclamo con `intentos + 1` antes de enviar (entrega al menos una vez); error transitorio: 3 intentos con 60 s de espera y luego `fallido`; `Forbidden` (bot bloqueado): `fallido` sin reintentos; sin datos personales en el log. (pendiente de aprobación del estudiante) | AC-005-08, AC-005-09, AC-005-10, AC-005-12 |
| DEC-084 | Contenido: texto fijo en español, sin UUID, con lavadero, servicio, tipo, fecha y hora en la zona del lavadero y, en la confirmación, el precio; se compone al enviar con datos actuales de la reserva; el destinatario es solo el cliente dueño (el administrador no recibe avisos en el MVP) y el texto no distingue quién hizo el cambio. (pendiente de aprobación del estudiante) | AC-005-01, AC-005-03, AC-005-14 |
| DEC-085 | Aislamiento: cada fila lleva `lavadero_id` y el aviso se compone leyendo la reserva con ese `lavadero_id`; una reserva ausente anula la fila. (pendiente de aprobación del estudiante) | AC-005-13 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-005-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Notificaciones. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Bot bloqueado por el cliente: la notificación no se puede entregar; Reinicio del servicio con recordatorios pendientes de enviar (BR-15).
- **SUG-005-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Notificaciones. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: Telegram Bot API (interfaz principal del bot); Planificador de tareas para programar y reprogramar los recordatorios (BR-15); depende de las SPEC 003, 004, 008, 009, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-C07 | RF-005-01 | AC-005-01, AC-005-02, AC-005-03, AC-005-04, AC-005-05, AC-005-06, AC-005-07, AC-005-08, AC-005-09, AC-005-10, AC-005-11, AC-005-12, AC-005-13, AC-005-14, AC-005-15, AC-005-16, AC-005-17 | Recibir confirmación, recordatorios y avisos de cambio o cancelación por Telegram |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
| 0.2 | 2026-11-21 | Alineación previa a la implementación: AC-005-01..04 concretados (tipos de aviso, horas, reprogramar y anular, latencia con el job de 30 s); nuevos AC-005-05..17 (cita cercana, configuración, vigencia, éxito, bot bloqueado, reintentos, reinicio, concurrencia, aislamiento, contenido, job, aviso de mejor esfuerzo, tipos y estados); §7 con BR-17; dependencias reales de §12; DEC-078..085; preguntas P05-01..07 | Pendiente (estudiante) |
