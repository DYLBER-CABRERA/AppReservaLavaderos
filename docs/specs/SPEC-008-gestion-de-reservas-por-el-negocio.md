# SPEC-008 — Gestión de reservas por el negocio

| Campo | Valor |
|-------|-------|
| Versión | 0.2 |
| Estado | Borrador v0.2, pendiente de aprobación del estudiante |
| Funcionalidad | Gestión de reservas por el negocio |
| Actores | Administrador |
| Generado | 2026-11-14 (automático); v0.2 alineada el 2026-11-21 |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al administrador modificar y cancelar reservas confirmadas del lavadero (la confirmación es automática), eligiendo al modificar cualquier fecha futura dentro del horario y con cupo.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Gestión de reservas por el negocio: modificación y cancelación de reservas confirmadas por el administrador, sin el límite de 2 h, con cupo si modifica, notificación al cliente y registro del responsable (BR-18); al modificar puede elegir cualquier fecha futura dentro del horario y con cupo; la confirmación es automática.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Administrador**

## 5. Requisitos funcionales
- **RF-008-01** [HU-A08] Como administrador, quiero modificar o cancelar reservas de la agenda del lavadero, para gestionar imprevistos.
  - Entrada: Agenda (SPEC-007) → detalle de una reserva `confirmada` → "Modificar fecha" o "Cancelar esta reserva" (DEC-073). Reutiliza el núcleo de SPEC-004 con la política de administrador (DEC-074).

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-008-01 | Rendimiento | La respuesta de la gestión de reservas por el negocio tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |
| RNF-02 | Integridad | Dos solicitudes concurrentes sobre el mismo cupo nunca producen reservas superpuestas ni exceden la capacidad (bloqueo o control de concurrencia) | Fijo (aplica a esta SPEC) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-04:** Solo el administrador configura datos del lavadero, servicios, tarifas, duración, horarios, capacidad, reglas de reserva y empleados.
- **BR-07:** Cada reserva registra fechas, estado y responsable de cada cambio (trazabilidad).
- **BR-09:** Modificar o cancelar una reserva libera el espacio ocupado y notifica a las partes afectadas.
- **BR-13:** Estados de la reserva: **confirmada, en atención, finalizada, cancelada**. Transiciones permitidas: confirmada → en atención → finalizada, y confirmada → cancelada. No existe el estado "pendiente".
- **BR-14:** Reglas de anticipación por defecto, configurables por el administrador: reservar con mínimo 2 horas y máximo 30 días de anticipación; modificar o cancelar con 2 horas o más de antelación a la cita (el límite es inclusivo). La ventana de anticipación se valida al crear y al modificar (sobre la nueva fecha).
- **BR-18:** El administrador puede modificar o cancelar reservas **confirmadas** sin el límite de 2 h (gestión de imprevistos). Modificar exige cupo (BR-16); siempre se notifica al cliente y se registra el responsable (BR-07). No puede modificar ni cancelar reservas en atención, finalizadas o canceladas (BR-13). Al modificar puede elegir cualquier fecha **futura** dentro del horario de atención y con cupo, sin el límite de 2 h ni el de 30 días (DEC-019).
- **BR-22:** Una reserva debe terminar a la hora de cierre o antes: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día.

## 8. Flujos principales
- **HU-A08 (cancelar):** el administrador abre el detalle de una reserva `confirmada` desde la agenda → toca "Cancelar esta reserva" → el sistema muestra el resumen (cliente, servicio, fecha) y pide confirmar → el administrador toca "Sí, cancelar reserva" → el sistema, con bloqueo del lavadero y luego de la reserva, pasa la reserva a `cancelada` (libera el cupo), registra el responsable en `historial_estado` y el handler solicita el aviso al cliente (SPEC-005).
- **HU-A08 (modificar):** el administrador toca "Modificar fecha" → elige la nueva fecha (cualquier día futuro con atención, sin el límite de 2 h ni el de 30 días, DEC-019) y una franja libre → el sistema muestra el resumen "antes → después" y pide confirmar → el administrador confirma → el sistema revalida (estado, futura, alineada, horario, cupo sin contar la propia reserva), actualiza, registra el responsable y el handler solicita el aviso al cliente.

## 9. Flujos alternativos
- **HU-A08 (alternativo):** la reserva está `en atención`, `finalizada` o `cancelada` → el sistema impide la modificación o cancelación (los botones no se muestran y el backend rechaza).
- **HU-A08 (alternativo 2):** la nueva franja no tiene cupo → el sistema responde "franja no disponible", ofrece hasta 5 franjas libres del mismo día y mantiene la reserva original.
- **HU-A08 (alternativo 3):** la nueva fecha ya pasó o es ahora mismo → el sistema la rechaza; si no está alineada a 30 min o sus franjas pasan la hora de cierre, también.
- **HU-A08 (alternativo 4):** la reserva está `confirmada` pero su hora ya pasó sin atenderse → el administrador puede cancelarla o moverla a una fecha futura (DEC-075).
- **HU-A08 (alternativo 5):** doble toque → "ya estaba cancelada" / "ya estaba modificada" sin error (DEC-060 de SPEC-004).
- **HU-A08 (excepción):** error al procesar la reserva → el sistema informa el error y no altera la reserva.

## 10. Casos límite
- **HU-A08:** la reserva está en atención o finalizada (AC-008-03, AC-008-05).
- **HU-A08:** error al procesar la reserva (AC-008-16).
- Concurrencia sobre el último cupo y modificar/cancelar simultáneos (AC-008-11).
- La nueva franja cruza la hora de cierre: se rechaza y se conserva la original (AC-008-09).
- Cancelar o modificar a menos de 2 h de la cita o con la cita ya vencida: se permite al administrador (AC-008-01, AC-008-02, AC-008-07).
- Modificar a una fecha a más de 30 días: se permite si hay horario y cupo (AC-008-07).
- Confirmación del equipo de los casos límite: **pendiente** (SUG-008-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-008-01** [HU-A08.CA-1] Dado la reserva está `confirmada`, cuando el administrador cancela (incluso a menos de `limite_cambio_horas` de la cita), entonces pasa a `cancelada`, se libera el cupo, se registra `historial_estado` (confirmada → cancelada, responsable = membresía del administrador) y el handler solicita el aviso al cliente (se verifica con AC-008-17 y AC-005-03).
- **AC-008-02** [HU-A08.CA-2] Dado la reserva está `confirmada`, cuando el administrador modifica a una fecha futura con horario y cupo, entonces se actualizan `inicio` y `fin`, la reserva sigue `confirmada` con el mismo servicio, tipo, precio y duración, se registra el responsable y se solicita el aviso al cliente.
- **AC-008-03** [HU-A08.CA-3] Dado la reserva está `en atención`, cuando el administrador intenta modificar o cancelar, entonces se impide la acción y la reserva no cambia.
- **AC-008-07** (nuevo, DEC-019, DEC-075) Dado el administrador modifica, cuando la cita original está a menos de 2 h (o ya pasó sin atenderse) o la nueva fecha está a menos de 2 h o a más de 30 días de ahora, entonces se permite siempre que sea futura, alineada, dentro del horario y con cupo (DEC-019, DEC-075).
- **AC-008-05** [HU-A08.CA-5] Dado la reserva está `finalizada` o `cancelada`, cuando el administrador intenta modificarla o cancelarla, entonces se impide la acción (una `cancelada` ya cancelada responde "ya estaba cancelada" solo al cancelar, sin error).
- **AC-008-06** [HU-A08.CA-6] Dado la nueva fecha ya pasó o es igual a ahora, cuando el administrador modifica, entonces se rechaza la modificación y la reserva no cambia; con `inicio` un segundo después de ahora se acepta si hay cupo.
- **AC-008-04** [HU-A08.CA-4] (BR-16) Dado la nueva franja no tiene cupo, cuando el administrador modifica, entonces se responde "franja no disponible" con hasta 5 alternativas del mismo día, se mantiene la reserva original y no se escribe historial.
- **AC-008-08** (nuevo, DEC-059) Dado 1 puesto y la propia reserva en 10:00-11:00, cuando el administrador la mueve a 10:30-11:30, entonces se acepta (la propia reserva no cuenta); con un tercero en 11:00-11:30 se rechaza.
- **AC-008-09** (nuevo, BR-22) Dado la nueva fecha no alineada a 30 minutos o con franjas que pasan la hora de cierre o un día sin atención, cuando el administrador modifica, entonces se rechaza y se conserva la original.
- **AC-008-10** (nuevo, BR-06) Dado un cliente o un empleado, cuando intenta modificar o cancelar por esta vía (incluso con un callback conocido), entonces el backend lo deniega; un administrador desactivado o de otro lavadero también.
- **AC-008-11** (nuevo, RNF-02) Dado queda un solo cupo, cuando una modificación del administrador y una reserva o modificación de un cliente lo disputan a la vez, entonces exactamente una gana; y dado cancelar del administrador y cancelar o modificar del cliente simultáneos sobre la misma reserva, entonces se serializan y el resultado es consistente, con una sola fila de historial final.
- **AC-008-12** (nuevo, DEC-060 de SPEC-004) Dado cancelar dos veces o confirmar dos veces la misma modificación, entonces la segunda responde "ya estaba …" y no hay filas de historial extra.
- **AC-008-13** (nuevo, P0-07) Dado el id de una reserva de otro lavadero (callback manipulado), cuando el administrador intenta modificarla o cancelarla, entonces responde "no encontrado" y no cambia nada; las alternativas de cupo solo cuentan reservas del lavadero del administrador.
- **AC-008-14** (nuevo, BR-08) Dado el administrador elige modificar o cancelar, cuando el sistema muestra el resumen con el nombre del cliente, entonces no se cambia nada hasta que confirma; pulsar "Cancelar" (navegación) aborta con "Listo, no se hizo ningún cambio." y sube un nivel (P11-11).
- **AC-008-15** (nuevo, BR-01 no aplica al administrador) Dado una reserva de cualquier cliente del lavadero, cuando el administrador la abre desde la agenda, entonces puede gestionarla; los datos del cliente solo se muestran al personal autorizado (RNF-04).
- **AC-008-16** (nuevo, excepciones) Dado un fallo técnico, cuando el administrador confirma, entonces recibe un mensaje claro con Reintentar, la reserva original queda intacta y no hay historial parcial.
- **AC-008-17** (nuevo, DEC-077) Dado una modificación o cancelación confirmada con éxito, cuando el handler termina, entonces solicita el aviso al cliente a `NotificacionesApi` (SPEC-005), salvo en los resultados "ya estaba …"; si el cliente bloqueó el bot el cambio igualmente se mantiene.
- **AC-008-18** (nuevo) Dado cualquier pantalla de esta SPEC, cuando se muestra, entonces no contiene UUID y todo `callback_data` mide 64 bytes o menos (`ag:mod:<id>` = 43; `ag:cx:<id>` = 42; `ag:cok:<id>` = 43); los botones de acción solo aparecen en reservas `confirmada`.

## 12. Dependencias
**Construido (lectura del código, 2026-11-21):**

- `reservas`: validaciones y funciones puras de `domain/franjas.py` (`validar_inicio`, `hay_cupo`, `inicios_libres`, `mas_cercanos`), `SinCupo(alternativas)`, bloqueo del lavadero, `EstadoReserva`/`ESTADOS_ACTIVOS`. `configuracion`: horario, puestos y reglas.
- Telegram: pasos de fecha y hora de `rv:*`, navegación de Cancelar.

**Falta (backend-dev):** el núcleo de SPEC-004 (`PrepararModificacion`, `ConfirmarModificacion`, `CancelarReserva`, `ConsultarFranjasParaModificar`) parametrizado por política: política **administrador** = cualquier reserva `confirmada` del lavadero, sin `limite_cambio_horas`, sin dueño, nueva fecha futura (`inicio > ahora`), sin ventana mínima ni máxima, con alineación, horario y cupo (la reserva original puede estar vencida, DEC-075); `ReservasApi` con las variantes `*_negocio`. Sin migración.
**Falta (telegram-dev):** botones "Modificar fecha", "Cancelar esta reserva" y "Sí, cancelar reserva" (prefijos `ag:mod:`, `ag:cx:`, `ag:cok:`) en `handlers/agenda.py`, reutilizando los pasos de fecha y hora de `rv:*` con la ventana del administrador, y la llamada a `NotificacionesApi`.

**Entre SPEC:**

- SPEC-002 Consulta de disponibilidad (franjas libres)
- SPEC-003 Creación de reserva (validaciones y bloqueo)
- SPEC-004 Modificación y cancelación (núcleo compartido; política cliente)
- SPEC-005 Notificaciones (aviso al cliente)
- SPEC-007 Agenda y atención (pantalla de entrada y detalle; orden de bloqueo)
- SPEC-009 Configuración (horario, puestos)
- SPEC-015 Identificación y acceso por Telegram (rol administrador)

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
| DEC-002 | Estados: confirmada, en atención, finalizada, cancelada; sin "pendiente". | BR-13 |
| DEC-003 | Reservar con mínimo 2 h y máximo 30 días de anticipación; modificar o cancelar con 2 h o más de antelación; configurable. | BR-14 |
| DEC-009 | El administrador puede modificar o cancelar reservas **confirmadas** sin el límite de 2 h (gestión de imprevistos); modificar exige cupo (BR-16); siempre notifica al cliente y registra el responsable (BR-07). No puede tocar reservas en atención, finalizadas o canceladas (BR-13). | BR-18 |
| DEC-011 | La ventana de anticipación (mín. 2 h, máx. 30 días) se valida **al crear** y **al modificar** (sobre la nueva fecha). El límite de 2 h es **inclusivo**: se permite modificar o cancelar con 2 h o más. | BR-14 |
| DEC-014 | Una reserva debe **terminar a la hora de cierre o antes**: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día. | BR-22 |
| DEC-019 | Al modificar, el administrador puede elegir cualquier fecha **futura** dentro del horario y con cupo (sin el límite de 2 h ni el de 30 días). | BR-18 |
| DEC-073 | El administrador llega a modificar o cancelar desde la Agenda (SPEC-007): detalle de una reserva `confirmada` con los botones "Modificar fecha" y "Cancelar esta reserva"; no hay pantalla de búsqueda aparte. (pendiente de aprobación del estudiante) | AC-008-01, AC-008-18 |
| DEC-074 | SPEC-008 reutiliza el núcleo de SPEC-004 con una política de administrador: cualquier reserva `confirmada` del lavadero (sin dueño ni límite de 2 h), nueva fecha futura sin ventana mínima ni máxima, con alineación, horario, cupo propio excluido y las mismas idempotencia, bloqueo (lavadero → reserva) e historial. (pendiente de aprobación del estudiante) | AC-008-02, AC-008-07, AC-008-08, AC-008-11 |
| DEC-075 | El administrador puede cancelar o mover una reserva `confirmada` cuya hora ya pasó sin atenderse (imprevistos); "futura" significa `inicio > ahora` solo para la NUEVA fecha. (pendiente de aprobación del estudiante) | AC-008-07, AC-008-06 |
| DEC-076 | Como en SPEC-004 solo cambian fecha y hora (servicio, tipo, precio y duración se conservan); no hay campo "motivo" (fuera de alcance). (pendiente de aprobación del estudiante) | AC-008-02 |
| DEC-077 | Tras el éxito el handler solicita el aviso al cliente a `NotificacionesApi` (SPEC-005) con texto neutro; el administrador no recibe avisos y ve el resultado en pantalla; el aviso fallido no revierte el cambio. (pendiente de aprobación del estudiante) | AC-008-17 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-008-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Gestión de reservas por el negocio. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Concurrencia sobre el último cupo: dos solicitudes simultáneas para la misma franja (BR-10, BR-16); La nueva franja elegida cruzaría la hora de cierre del lavadero: se rechaza el cambio y se conserva la reserva original (BR-22); Modificación o cancelación exactamente en el límite de 2 horas antes de la cita: se permite, el límite es inclusivo (BR-14).
- **SUG-008-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Gestión de reservas por el negocio. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: Base de datos con transacciones o bloqueo para evitar superposiciones (RNF-02); depende de las SPEC 002, 003, 004, 009, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-A08 | RF-008-01 | AC-008-01, AC-008-02, AC-008-03, AC-008-04, AC-008-05, AC-008-06, AC-008-07, AC-008-08, AC-008-09, AC-008-10, AC-008-11, AC-008-12, AC-008-13, AC-008-14, AC-008-15, AC-008-16, AC-008-17, AC-008-18 | Modificar o cancelar reservas de la agenda del lavadero |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
| 0.2 | 2026-11-21 | Alineación previa a la implementación: AC-008-01..06 concretados (sin límite de 2 h, reserva vencida, fecha futura estricta, estados, historial con responsable); nuevos AC-008-07..18 (cupo, cupo propio, cierre, permisos, concurrencia, idempotencia, aislamiento, confirmación, errores, aviso, UUID/callback); dependencias reales de §12; DEC-073..077; preguntas P08-01..05 | Pendiente (estudiante) |
