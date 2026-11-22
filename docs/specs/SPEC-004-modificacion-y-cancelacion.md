# SPEC-004 — Modificación y cancelación de reservas

| Campo | Valor |
|-------|-------|
| Versión | 0.2 |
| Estado | Borrador v0.2, pendiente de aprobación del estudiante |
| Funcionalidad | Modificación y cancelación de reservas |
| Actores | Cliente |
| Generado | 2026-11-14 (automático); v0.2 alineada el 2026-11-21 |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al cliente modificar o cancelar sus reservas con confirmación previa, liberando el espacio ocupado y notificando el cambio.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Modificación y cancelación de reservas: por el cliente (sus reservas) con confirmación previa; libera el espacio ocupado y notifica.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Cliente**

## 5. Requisitos funcionales
- **RF-004-01** [HU-C05] Como cliente, quiero modificar la fecha u hora de una reserva existente, para ajustar mi cita a un nuevo horario.
  - Solo cambian fecha y hora: el servicio, el tipo de vehículo, el precio y la duración se conservan (DEC-057). Para otro servicio o tipo se cancela y se reserva de nuevo.
- **RF-004-02** [HU-C06] Como cliente, quiero cancelar una reserva, para liberar el cupo si no puedo asistir.
- La entrada es "Mis reservas → Próximas → detalle" de SPEC-006, con los botones "Modificar fecha" y "Cancelar esta reserva" solo si la reserva está `confirmada` (DEC-062).

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-004-01 | Rendimiento | La respuesta de la modificación y cancelación de reservas tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |
| RNF-02 | Integridad | Dos solicitudes concurrentes sobre el mismo cupo nunca producen reservas superpuestas ni exceden la capacidad (bloqueo o control de concurrencia) | Fijo (aplica a esta SPEC) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-01:** Cada cliente solo puede ver, modificar y cancelar sus propias reservas y su propio historial.
- **BR-07:** Cada reserva registra fechas, estado y responsable de cada cambio (trazabilidad).
- **BR-08:** Las operaciones importantes (reservar, modificar, cancelar) piden confirmación explícita al usuario antes de ejecutarse y muestran mensajes claros de resultado o error.
- **BR-09:** Modificar o cancelar una reserva libera el espacio ocupado y notifica a las partes afectadas.
- **BR-13:** Estados de la reserva: **confirmada, en atención, finalizada, cancelada**. Transiciones permitidas: confirmada → en atención → finalizada, y confirmada → cancelada. Solo una reserva `confirmada` se puede modificar o cancelar.
- **BR-14:** Reglas de anticipación por defecto, configurables por el administrador: reservar con mínimo 2 horas y máximo 30 días de anticipación; modificar o cancelar con 2 horas o más de antelación a la cita (el límite es inclusivo). La ventana de anticipación se valida al crear y al modificar (sobre la nueva fecha). El límite de cambio es `reglas.limite_cambio_horas` (DEC-056).
- **BR-16:** La franja base es de 30 minutos. Un servicio ocupa `ceil(duración/30)` franjas consecutivas; la reserva es válida solo si en cada franja ocupada las reservas activas son menos que los puestos disponibles.
- **BR-22:** Una reserva debe terminar a la hora de cierre o antes: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día.

## 8. Flujos principales
- **HU-C05:** el cliente abre el detalle de su reserva `confirmada` → toca "Modificar fecha" → elige la nueva fecha y hora entre las franjas libres (la propia reserva no ocupa cupo, DEC-059) → el sistema muestra el resumen "antes → después" y pide confirmar (`preparar_modificacion`, no persiste) → el cliente confirma → el sistema, en una transacción corta con bloqueo del lavadero y luego de la reserva (ADR-002), revalida todo y actualiza la reserva; registra el cambio en `historial_estado` con el responsable; el handler solicita el aviso de SPEC-005.
- **HU-C06:** el cliente abre el detalle de su reserva `confirmada` → toca "Cancelar esta reserva" → el sistema muestra el resumen y pide confirmar → el cliente toca "Sí, cancelar reserva" → el sistema, con el mismo bloqueo, pasa la reserva a `cancelada` (libera el cupo), registra el cambio y el handler solicita el aviso de SPEC-005. Pulsar "Cancelar" (navegación) en el resumen no cambia nada.

## 9. Flujos alternativos
- **HU-C05 (alternativo):** faltan menos de `limite_cambio_horas` (por defecto 2) para la cita original → el sistema impide la modificación (con exactamente el límite se permite).
- **HU-C05 (alternativo 2):** la reserva está `en atención`, `finalizada` o `cancelada` → el sistema impide la modificación.
- **HU-C05 (alternativo 3):** la nueva fecha no tiene cupo → el sistema responde "franja no disponible", ofrece hasta 5 franjas libres del mismo día y mantiene la reserva original.
- **HU-C05 (alternativo 4):** la nueva fecha está en el pasado, fuera de la ventana de 2 horas a 30 días, no está alineada a 30 min o sus franjas pasan la hora de cierre → el sistema la rechaza y mantiene la original.
- **HU-C05 (alternativo 5):** la nueva fecha es igual a la actual → el sistema responde "La nueva fecha es igual a la actual" al preparar; si al confirmar la reserva ya está en esa fecha (doble toque), responde "Tu reserva ya estaba modificada" (DEC-060).
- **HU-C05 (excepción):** error técnico → el sistema informa el error y la reserva original queda intacta, sin historial parcial.
- **HU-C06 (alternativo):** faltan menos del límite para la cita → el sistema impide la cancelación (con exactamente el límite se permite).
- **HU-C06 (alternativo 2):** la reserva está `en atención` o `finalizada` → el sistema impide la cancelación.
- **HU-C06 (alternativo 3):** la reserva ya estaba `cancelada` (doble toque) → el sistema responde "Tu reserva ya estaba cancelada" sin error ni nuevo historial (DEC-060).
- **HU-C06 (excepción):** error técnico → el sistema informa el error y no altera la reserva.

## 10. Casos límite
- **HU-C05 / HU-C06:** faltan menos del límite, exactamente el límite y un segundo menos (AC-004-04, AC-004-08).
- **HU-C05:** error de comunicación con el backend (AC-004-17).
- **HU-C06:** error de comunicación con el backend (AC-004-17).
- Concurrencia sobre el último cupo, y modificar/cancelar simultáneos de la misma reserva (AC-004-11).
- La nueva franja cruza la hora de cierre: se rechaza y se conserva la original (AC-004-09).
- Mover la reserva a una franja que solapa la suya con 1 puesto: se permite porque la propia reserva no cuenta (AC-004-10).
- Servicio o tipo desactivado después de reservar: se puede modificar (DEC-016, DEC-065; AC-004-16).
- Confirmación del equipo de los casos límite: **pendiente** (SUG-004-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-004-01** [HU-C05.CA-1] Dado la reserva está `confirmada` y faltan `limite_cambio_horas` o más, cuando el cliente modifica la fecha a una franja válida con cupo, entonces se actualizan `inicio` y `fin` (`fin = inicio + franjas × 30 min`), la reserva sigue `confirmada` con el mismo servicio, tipo, precio y `duracion_minutos`, se registra una fila en `historial_estado` (confirmada → confirmada, responsable = su membresía, fecha) y se libera el cupo anterior. El aviso se verifica con AC-004-19 y AC-005-03.
- **AC-004-02** [HU-C05.CA-2] Dado la reserva está `en atención`, `finalizada` o `cancelada`, cuando el cliente intenta modificar, entonces se impide la acción y la reserva no cambia.
- **AC-004-03** [HU-C05.CA-3] Dado la nueva fecha no tiene cupo, cuando el cliente intenta modificar, entonces se responde "franja no disponible" con hasta 5 alternativas del mismo día, se mantiene la reserva original y no se escribe historial.
- **AC-004-04** [HU-C05.CA-4] Dado faltan menos de `limite_cambio_horas` para la cita original, cuando el cliente intenta modificar, entonces se rechaza; con exactamente el límite se permite (inclusivo) y con el límite menos un segundo se rechaza (reloj inyectable).
- **AC-004-05** [HU-C05.CA-5] Dado la nueva fecha, cuando está en el pasado, antes de `ahora + mínimo` o después de `ahora + máximo` (límites inclusivos, zona del lavadero), entonces se rechaza y la reserva no cambia; con exactamente el mínimo o el máximo se acepta.
- **AC-004-06** [HU-C06.CA-1] Dado la reserva está `confirmada` y faltan `limite_cambio_horas` o más, cuando el cliente cancela, entonces pasa a `cancelada`, se registra `historial_estado` (confirmada → cancelada, responsable = su membresía), el cupo queda libre (una reserva nueva en esa franja con 1 puesto se acepta) y el aviso se verifica con AC-004-19 y AC-005-03.
- **AC-004-07** [HU-C06.CA-2] Dado la reserva está `en atención` o `finalizada`, cuando el cliente intenta cancelar, entonces se impide la acción y la reserva no cambia.
- **AC-004-08** [HU-C06.CA-3] Dado faltan menos de `limite_cambio_horas` para la cita, cuando el cliente intenta cancelar, entonces se rechaza; con exactamente el límite se permite (inclusivo) y con el límite menos un segundo se rechaza.
- **AC-004-09** (nuevo, BR-22, BR-16) Dado la nueva fecha no alineada a 30 minutos o con franjas que pasan la hora de cierre, cuando el cliente intenta modificar, entonces se rechaza y la reserva original se conserva.
- **AC-004-10** (nuevo, DEC-059) Dado 1 puesto y la propia reserva en 10:00-11:00, cuando el cliente la mueve a 10:30-11:30, entonces se acepta (la propia reserva no cuenta como ocupación); con un tercero ocupando 11:00-11:30 se rechaza.
- **AC-004-11** (nuevo, RNF-02) Dado queda un solo cupo, cuando N modificaciones o reservas simultáneas lo disputan, entonces exactamente una gana y las demás reciben "franja no disponible"; y dado modificar y cancelar simultáneos de la misma reserva, entonces se serializan (bloqueo del lavadero y luego de la fila) y el resultado es consistente: nunca una reserva cancelada con franjas ocupadas ni dos filas de historial contradictorias.
- **AC-004-12** (nuevo, DEC-060) Dado cancelar dos veces la misma reserva, entonces la segunda responde "ya estaba cancelada" (no es error) y hay una sola fila de historial; dado confirmar dos veces la misma modificación, entonces la segunda responde "ya estaba modificada" y hay una sola fila; preparar una modificación a la misma fecha responde "La nueva fecha es igual a la actual".
- **AC-004-13** (nuevo, BR-01, P0-07) Dado una reserva de otro cliente del mismo lavadero o de otro lavadero (id manipulado), cuando el cliente intenta modificarla o cancelarla, entonces responde "no encontrado" y no cambia ni revela nada.
- **AC-004-14** (nuevo, BR-05, BR-18) Dado un empleado o un administrador, cuando intenta usar estos casos de uso del cliente, entonces el backend lo deniega (el administrador usa SPEC-008).
- **AC-004-15** (nuevo, BR-08) Dado el cliente elige modificar o cancelar, cuando el sistema muestra el resumen (modificar: fecha anterior y nueva; cancelar: servicio y fecha), entonces no se cambia nada hasta que confirma; pulsar "Cancelar" (navegación) aborta con "Listo, no se hizo ningún cambio." y sube un nivel (P11-11).
- **AC-004-16** (nuevo, DEC-034, DEC-065) Dado el precio de la tarifa o la duración del servicio cambiaron, o el servicio o el tipo se desactivaron, cuando el cliente modifica la fecha, entonces se permite, se conservan el precio y la duración guardados y no se exige tarifa ni servicio activo.
- **AC-004-17** (nuevo, excepciones) Dado un fallo técnico (`ErrorGuardado`), cuando el cliente confirma modificar o cancelar, entonces recibe un mensaje claro con Reintentar, la reserva original queda intacta y no hay historial parcial (transacción atómica).
- **AC-004-18** (nuevo) Dado cualquier pantalla de esta SPEC, cuando se muestra, entonces no contiene UUID, los botones "Modificar fecha" y "Cancelar esta reserva" solo aparecen en reservas `confirmada` (el backend decide de todos modos, BR-11) y todo `callback_data` mide 64 bytes o menos (`mr:mod:<id>` = 43; `mr:cx:<id>` = 42; `mr:h:HHMM`).
- **AC-004-19** (nuevo, DEC-063) Dado una modificación o cancelación confirmada con éxito, cuando el handler termina, entonces solicita el aviso a `NotificacionesApi` (SPEC-005) solo si el resultado no es "ya estaba …" y un fallo del aviso no revierte el cambio.

## 12. Dependencias
**Construido (lectura del código, 2026-11-21):**

- `reservas`: `ConfirmarReserva` y `PrepararReserva` (bloqueo del lavadero, revalidación, idempotencia), `ConsultarFranjasLibres`, funciones puras de `domain/franjas.py` (`validar_inicio`, `hay_cupo`, `inicios_libres`, `mas_cercanos`, `fin_de_reserva`), `EstadoReserva`/`ESTADOS_ACTIVOS`, `SinCupo(alternativas)`, `ReservaRepo.ocupaciones/bloquear_lavadero/insertar` (esta última escribe el primer `historial_estado`).
- `configuracion`: `ConsultarConfiguracion` con `reglas.limite_cambio_horas` (default 2), `min_anticipacion_horas`, `max_anticipacion_dias`, `puestos`, horario y zona.
- Esquema: `reserva` (`estado`, `inicio`, `fin`, `franjas`, `duracion_minutos`, `precio`), `historial_estado` (anterior, nuevo, responsable, fecha); sin migración nueva.
- Telegram: flujo de reservar (`rv:*`) con pasos de fecha y hora reutilizables; navegación de Cancelar.

**Falta (backend-dev):** puerto `ReservaRepo.obtener(lavadero, reserva_id, bloquear)`, `actualizar_inicio(...)`, `actualizar_estado(...)`, `registrar_historial(...)` y `ocupaciones(..., excluir_reserva_id)`; funciones de dominio `puede_cambiar(estado)` y `cambio_en_plazo(inicio, ahora, limite_horas)`; casos de uso `ConsultarFranjasParaModificar`, `PrepararModificacion`, `ConfirmarModificacion`, `PrepararCancelacion`/`ConfirmarCancelacion` (o una sola `CancelarReserva`) con política "cliente" reutilizable por SPEC-008; errores `ReservaNoModificable`, `FueraDeLimiteCambio`, `SinCambios`; exponerlos en `ReservasApi`. Orden global de bloqueo: lavadero → reserva.
**Falta (telegram-dev):** pasos `mr:mod:*`, `mr:cx:*`, `mr:cok:*` en `handlers/mis_reservas.py` (reutilizar los pasos de fecha y hora de `rv:*`) y la llamada a `NotificacionesApi` tras el éxito.

**Entre SPEC:**

- SPEC-002 Consulta de disponibilidad (franjas libres, ahora con exclusión de la propia reserva)
- SPEC-003 Creación de reserva (validaciones, bloqueo, idempotencia, `SinCupo`)
- SPEC-006 Historial del cliente (listado y detalle de la reserva)
- SPEC-005 Notificaciones (aviso de cambio y cancelación; reprogramación de recordatorios)
- SPEC-008 Gestión por el negocio (reutiliza el núcleo con la política de administrador)
- SPEC-009 Configuración (límite de cambio, ventana y horario)
- SPEC-015 Identificación y acceso por Telegram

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
| DEC-003 | Reservar con mínimo 2 h y máximo 30 días de anticipación; modificar o cancelar con 2 h o más de antelación; configurable. | BR-14 |
| DEC-011 | La ventana de anticipación (mín. 2 h, máx. 30 días) se valida **al crear** y **al modificar** (sobre la nueva fecha). El límite de 2 h es **inclusivo**: se permite modificar o cancelar con 2 h o más. | BR-14 |
| DEC-014 | Una reserva debe **terminar a la hora de cierre o antes**: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día. | BR-22 |
| DEC-056 | El límite de modificar o cancelar es `reglas.limite_cambio_horas` (por defecto 2, ya en configuración): se permite si `inicio − ahora >= límite` (inclusivo), con reloj inyectable y zona del lavadero. (pendiente de aprobación del estudiante) | AC-004-04, AC-004-08 |
| DEC-057 | Modificar cambia solo fecha y hora; se conservan servicio, tipo, precio, duración y observaciones (DEC-034). Para otro servicio o tipo se cancela y se reserva de nuevo. (pendiente de aprobación del estudiante) | AC-004-01, AC-004-16 |
| DEC-058 | Modificar es en dos pasos como reservar: `preparar_modificacion` valida sin persistir y devuelve el resumen; `confirmar_modificacion` abre una transacción corta con `FOR UPDATE` del lavadero y luego de la fila de la reserva (orden global lavadero → reserva) y revalida estado, límite sobre la original, ventana, alineación, horario y cupo sobre la nueva. (pendiente de aprobación del estudiante) | AC-004-01, AC-004-03, AC-004-11 |
| DEC-059 | Al validar el cupo de la nueva fecha se excluye la propia reserva de las ocupaciones; las franjas anteriores quedan libres al cambiar (BR-09). (pendiente de aprobación del estudiante) | AC-004-10 |
| DEC-060 | Idempotencia: cancelar una reserva ya cancelada responde "ya estaba cancelada" (sin error ni nueva fila de historial); confirmar una modificación cuyo inicio nuevo ya es el inicio vigente responde "ya estaba modificada"; preparar con la misma fecha es un error de validación. (pendiente de aprobación del estudiante) | AC-004-12 |
| DEC-061 | Trazabilidad sin columnas nuevas: cada modificación inserta en `historial_estado` una fila (confirmada → confirmada) y cada cancelación otra (confirmada → cancelada), con responsable y fecha; la fecha anterior no se guarda (P04-01). (pendiente de aprobación del estudiante) | AC-004-01, AC-004-06 |
| DEC-062 | Confirmación explícita (BR-08) con botones de acción "Modificar fecha", "Cancelar esta reserva" y "Sí, cancelar reserva"; el botón de navegación sigue siendo "Cancelar" (P11-11) y solo aborta; los botones de acción solo se muestran en reservas `confirmada`, pero el backend decide. (pendiente de aprobación del estudiante) | AC-004-15, AC-004-18 |
| DEC-063 | SPEC-004 no envía mensajes: tras el éxito el handler llama a `NotificacionesApi` (SPEC-005) salvo en los resultados "ya estaba …"; un fallo del aviso no revierte el cambio. (pendiente de aprobación del estudiante) | AC-004-19 |
| DEC-064 | Cancelada y finalizada no ocupan cupo y confirmada y en atención sí (`ESTADOS_ACTIVOS`, DEC-035 y P03-18); al cancelar el cupo queda libre de inmediato. (pendiente de aprobación del estudiante) | AC-004-06, AC-004-10 |
| DEC-065 | Modificar no exige servicio ni tipo activos ni tarifa vigente: la reserva ya existe y se atiende normalmente (DEC-016); usa el `duracion_minutos` y las franjas guardados. (pendiente de aprobación del estudiante) | AC-004-16 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-004-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Modificación y cancelación de reservas. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Concurrencia sobre el último cupo: dos solicitudes simultáneas para la misma franja (BR-10, BR-16); La nueva franja elegida cruzaría la hora de cierre del lavadero: se rechaza el cambio y se conserva la reserva original (BR-22); Modificación o cancelación exactamente en el límite de 2 horas antes de la cita: se permite, el límite es inclusivo (BR-14).
- **SUG-004-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Modificación y cancelación de reservas. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: Base de datos con transacciones o bloqueo para evitar superposiciones (RNF-02); depende de las SPEC 002, 003, 009, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-C05 | RF-004-01 | AC-004-01, AC-004-02, AC-004-03, AC-004-04, AC-004-05, AC-004-09, AC-004-10, AC-004-11, AC-004-12, AC-004-13, AC-004-14, AC-004-15, AC-004-16, AC-004-17, AC-004-18, AC-004-19 | Modificar la fecha u hora de una reserva existente |
| HU-C06 | RF-004-02 | AC-004-06, AC-004-07, AC-004-08, AC-004-11, AC-004-12, AC-004-13, AC-004-14, AC-004-15, AC-004-17, AC-004-18, AC-004-19 | Cancelar una reserva |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
| 0.2 | 2026-11-21 | Alineación previa a la implementación: AC-004-01..08 concretados (límite inclusivo con reloj, ventana, historial, cupo liberado); nuevos AC-004-09..19 (alineación y cierre, cupo propio, concurrencia, idempotencia, aislamiento, permisos, confirmación, snapshot, errores, UUID/callback, aviso); §7 con BR-07, BR-13, BR-16; dependencias reales de §12; DEC-056..065; preguntas P04-01..06 | Pendiente (estudiante) |
