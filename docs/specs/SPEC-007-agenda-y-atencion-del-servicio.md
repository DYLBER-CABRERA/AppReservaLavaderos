# SPEC-007 — Agenda y atención del servicio

| Campo | Valor |
|-------|-------|
| Versión | 0.2 |
| Estado | Borrador v0.2, pendiente de aprobación del estudiante |
| Funcionalidad | Agenda y atención del servicio |
| Actores | Empleado |
| Generado | 2026-11-14 (automático); v0.2 alineada el 2026-11-21 |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al empleado consultar la agenda del día y el detalle de las reservas y actualizar el estado del servicio que atiende.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Agenda y atención del servicio: el empleado consulta la agenda del día (reservas confirmadas y en atención, BR-20), ve el detalle de cada reserva y actualiza el estado del servicio (confirmada → en atención → finalizada); cualquier empleado activo del lavadero puede hacerlo (BR-05).

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Empleado**

## 5. Requisitos funcionales
- **RF-007-01** [HU-E01] Como empleado, quiero consultar la agenda de reservas del día, para organizar mi trabajo diario.
  - La agenda es de una fecha (por defecto hoy en la zona del lavadero) con navegación día anterior/siguiente y "Otra fecha" (`dd/mm/aaaa`); la ven el empleado y el administrador (DEC-066).
- **RF-007-02** [HU-E02] Como empleado, quiero ver el detalle de una reserva (cliente, vehículo, servicio y observaciones), para conocer los requerimientos del servicio.
- **RF-007-03** [HU-E03] Como empleado, quiero actualizar el estado del servicio que está atendiendo hasta finalizarlo, para mantener el registro actualizado.
  - Solo el empleado cambia estados; el administrador consulta y gestiona con SPEC-008 (DEC-066).

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-007-01 | Rendimiento | La respuesta de la consulta de la agenda y la actualización de estados tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |
| RNF-007-03 | Actualización | La información mostrada por la consulta de la agenda y la actualización de estados se actualiza como máximo cada 1 minuto | **1 minuto** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-05:** El empleado solo consulta la agenda y el detalle de las reservas y actualiza el estado de los servicios que atiende; no crea ni modifica reservas, no ve reportes y no modifica configuración, tarifas ni reglas. Su rol es fijo: no hay permisos granulares. Cualquier empleado activo del lavadero puede cambiar el estado de cualquier reserva de ese lavadero (no hay asignación por empleado). Una reserva confirmada que no se atiende permanece confirmada; "no se presentó" queda fuera de alcance.
- **BR-07:** Cada reserva registra fechas, estado y responsable de cada cambio (trazabilidad).
- **BR-13:** Estados de la reserva: **confirmada, en atención, finalizada, cancelada**. Transiciones permitidas: confirmada → en atención → finalizada, y confirmada → cancelada. No existe el estado "pendiente".
- **BR-20:** La agenda del empleado muestra las reservas confirmadas y en atención del día.
- **BR-21:** Las listas largas (historial, agenda, reportes) se paginan para respetar el límite de 4096 caracteres de un mensaje de Telegram.

## 8. Flujos principales
- **HU-E01:** el empleado toca "Agenda del día" (o "Atender reservas") → el sistema muestra las reservas `confirmada` y `en atención` de hoy, ordenadas por hora de inicio, 8 por página, con botones de página, "Ayer", "Mañana", "Otra fecha" y "Actualizar" (cada consulta lee la base de datos, DEC-072).
- **HU-E02:** el empleado toca una reserva de la agenda → el sistema muestra el nombre del cliente, el tipo de vehículo, el servicio, la hora de inicio y fin, la duración, el precio, las observaciones y el estado.
- **HU-E03:** desde el detalle, el empleado toca "Iniciar atención" (reserva `confirmada`) o "Finalizar" (reserva `en atención`) → el sistema valida la transición (BR-13), bloquea la fila de la reserva, cambia el estado y registra en `historial_estado` la fecha y el responsable → el sistema muestra el nuevo estado.

## 9. Flujos alternativos
- **HU-E01 (alternativo):** no hay reservas para el día → el sistema informa "No hay actividad para ese día".
- **HU-E01 (alternativo 2):** la fecha escrita no es válida (`31/02/2026`, texto) → el sistema pide el formato `dd/mm/aaaa`.
- **HU-E01 (excepción):** error al consultar la base de datos → el sistema informa el error y ofrece Reintentar.
- **HU-E02 (alternativo):** la reserva está `cancelada` → el sistema informa "La reserva ya no está activa" sin mostrar sus datos; si está `finalizada` muestra el detalle sin botones de acción (DEC-068).
- **HU-E02 (excepción):** error al obtener el detalle → el sistema informa el error y ofrece Reintentar.
- **HU-E03 (alternativo):** el empleado intenta una transición no permitida (confirmada → finalizada, o cualquier otra fuera de BR-13) → el sistema rechaza el cambio y el estado no cambia.
- **HU-E03 (alternativo 2):** doble toque (la reserva ya está en el estado pedido) → el sistema responde "La reserva ya estaba en atención" o "ya estaba finalizada" sin error ni fila nueva de historial (DEC-069).
- **HU-E03 (excepción):** error al actualizar el estado en el backend → el sistema informa el error y no modifica el estado.

## 10. Casos límite
- **HU-E01:** no hay reservas para el día (AC-007-07).
- **HU-E01:** error al consultar la base de datos (AC-007-16).
- **HU-E02:** la reserva fue cancelada o ya finalizada (AC-007-08).
- **HU-E02:** error al obtener el detalle (AC-007-16).
- **HU-E03:** transición no permitida: saltar (confirmada → finalizada) o retroceder (AC-007-05).
- **HU-E03:** error al actualizar el estado en el backend (AC-007-16).
- Lista larga que supera 4096 caracteres: se pagina, 8 por página (AC-007-01).
- Empleado desactivado con una sesión activa en el bot: su siguiente acción se deniega (AC-007-06).
- Iniciar atención y cancelar simultáneos sobre la misma reserva (AC-007-13).
- Confirmación del equipo de los casos límite: **pendiente** (SUG-007-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-007-01** [HU-E01.CA-1] Dado el empleado solicita la agenda de una fecha, cuando existen reservas `confirmada` o `en atención` con `inicio` ese día en la zona del lavadero, entonces se listan ordenadas por inicio ascendente y paginadas de a 8 (cada mensaje ≤ 4096 caracteres); no aparecen canceladas, finalizadas, de otras fechas ni de otro lavadero (BR-20).
- **AC-007-02** [HU-E02.CA-1] Dado el empleado selecciona una reserva, cuando se consulta el detalle, entonces se visualizan el nombre del cliente, el tipo de vehículo, el servicio, hora de inicio y fin, duración, precio, observaciones y estado.
- **AC-007-03** [HU-E03.CA-1] Dado la reserva está `confirmada`, cuando el empleado cambia a `en atención`, entonces el estado cambia y se registra una fila en `historial_estado` (confirmada → en atención) con la fecha y el responsable (su membresía).
- **AC-007-04** [HU-E03.CA-2] Dado la reserva está `en atención`, cuando el empleado cambia a `finalizada`, entonces el estado cambia y se registra una fila (en atención → finalizada) con la fecha y el responsable.
- **AC-007-05** [HU-E03.CA-3] Dado el empleado intenta cambiar de `confirmada` a `finalizada`, o `en atención` a `confirmada`, o `finalizada`/`cancelada` a cualquier otro estado, cuando se solicita la acción, entonces el sistema rechaza el cambio, el estado no cambia y no se escribe historial.
- **AC-007-06** [HU-E03.CA-4] Dado un empleado desactivado o de otro lavadero, cuando intenta consultar la agenda o cambiar un estado, entonces el backend deniega el acceso; un empleado desactivado con la sesión abierta pierde el acceso en su siguiente acción.
- **AC-007-07** (nuevo) Dado un día sin reservas activas, cuando el empleado pide la agenda, entonces se informa "No hay actividad para ese día" y se ofrecen los botones de fecha.
- **AC-007-08** (nuevo, DEC-068) Dado una reserva `cancelada`, cuando se abre su detalle (por un botón viejo), entonces se informa "La reserva ya no está activa" sin mostrar datos; una `finalizada` se muestra sin botones de acción.
- **AC-007-09** (nuevo, DEC-066) Dado la navegación de fecha, cuando el empleado toca "Ayer", "Mañana" o escribe `dd/mm/aaaa`, entonces ve la agenda de esa fecha; una fecha inválida se rechaza pidiendo el formato y no cambia la pantalla.
- **AC-007-10** (nuevo, BR-05, DEC-066) Dado un cliente, o un administrador intentando cambiar un estado, cuando usa los callbacks de atención, entonces el backend lo deniega; el administrador sí puede ver la agenda y el detalle (solo lectura).
- **AC-007-11** (nuevo, DEC-069) Dado un doble toque, cuando el estado ya es el pedido (en atención o finalizada), entonces se responde "ya estaba …" (no es error) y hay una sola fila de historial.
- **AC-007-12** (nuevo, DEC-070) Dado la hora de la cita, cuando el empleado inicia o finaliza antes o después de la hora programada o en una fecha distinta, entonces se permite (sin restricción horaria); no se puede reabrir ni retroceder una reserva.
- **AC-007-13** (nuevo, RNF-02, DEC-071) Dado iniciar atención y cancelar simultáneos sobre la misma reserva (empleado y cliente o administrador), cuando se ejecutan a la vez, entonces se serializan por el bloqueo de la fila y el resultado es uno de dos estados válidos (en atención y la cancelación rechazada, o cancelada y el inicio rechazado), nunca un estado inválido.
- **AC-007-14** (nuevo, P0-07) Dado el id de una reserva de otro lavadero (callback manipulado), cuando el empleado consulta el detalle o cambia el estado, entonces responde "no encontrado" y no cambia nada.
- **AC-007-15** (nuevo, DEC-035) Dado el estado `finalizada` o `cancelada`, cuando se calcula la disponibilidad, entonces la reserva no ocupa cupo; `confirmada` y `en atención` sí (`ESTADOS_ACTIVOS`).
- **AC-007-16** (nuevo, excepciones) Dado un error técnico al consultar o actualizar, cuando el empleado actúa, entonces recibe un mensaje claro con Reintentar y el estado no cambia (transacción atómica).
- **AC-007-17** (nuevo, P11-11) Dado cualquier pantalla de esta SPEC, cuando se muestra, entonces el texto no contiene UUID y todo `callback_data` mide 64 bytes o menos (`ag:ver:<id>` = 43; `ag:d:AAAA-MM-DD:99` = 18); Cancelar sube un nivel (detalle → agenda → menú principal) y sin estado en memoria muestra el menú de su rol.

## 12. Dependencias
**Construido (lectura del código, 2026-11-21):**

- `reservas`: `EstadoReserva` y `ESTADOS_ACTIVOS` (única fuente de los nombres de estado), tabla `reserva` con `ix_reserva_lavadero_inicio` y `historial_estado` (anterior, nuevo, responsable, fecha), `ReservaDto`.
- `identidad_acceso`: `Autorizacion.exigir(ctx, rol)` valida rol, lavadero y membresía activa en cada operación (devuelve el id de la membresía); `ListarEmpleados`. Los nombres de los clientes (`usuario.nombre`) no tienen consulta por lote.
- `atencion`: paquete vacío (módulo previsto en la arquitectura). Telegram: el menú ya tiene "Agenda del día" y "Atender reservas" (empleado) y "Agenda del día" (administrador), hoy "próximamente".

**Falta (backend-dev):** transiciones en `reservas/domain/estado.py` (`TRANSICIONES`, `transicion_permitida`; un único lugar, sin cadenas a mano); puertos `ReservaRepo.listar_agenda(lavadero, desde, hasta, offset, limit)`, `obtener(lavadero, id, bloquear)` y `actualizar_estado`; casos de uso de lectura y cambio de estado en `reservas.application` (`ConsultarAgenda`, `ObtenerReservaDeAgenda`, `CambiarEstadoReserva`) y la fachada `AtencionApi` en `atencion` (valida rol empleado y delega); consulta por lote de nombres de clientes en `identidad_acceso` (`nombres_por_membresias`); errores `TransicionInvalida`.
**Falta (telegram-dev):** `handlers/agenda.py` (prefijo `ag:`), formato de líneas, botón "Otra fecha" con entrada de texto, registro en `navegacion` (detalle → agenda → principal) y conectar `agenda` y `atencion` en `teclados.menu_por_rol`.

**Entre SPEC:**

- SPEC-003 Creación de reserva (la reserva `confirmada` y su historial inicial)
- SPEC-004 y SPEC-008 (cancelaciones que compiten con el inicio de atención; orden de bloqueo lavadero → reserva)
- SPEC-013 Gestión de empleados (membresía activa del empleado)
- SPEC-015 Identificación y acceso por Telegram (roles)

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
| DEC-007 | El empleado solo consulta agenda y detalle y actualiza estados; no ve reportes ni crea reservas presenciales (mejora opcional futura). | BR-05 |
| DEC-012 | La agenda del empleado muestra las reservas **confirmadas y en atención** del día. | BR-20 |
| DEC-013 | Las listas largas (historial, agenda, reportes) se paginan por el límite de 4096 caracteres de un mensaje de Telegram. | BR-21 |
| DEC-017 | Cualquier **empleado activo** del lavadero puede cambiar el estado de cualquier reserva de ese lavadero (no hay asignación por empleado). Una reserva confirmada que no se atiende permanece confirmada; "no se presentó" queda fuera de alcance. | BR-05 |
| DEC-066 | La agenda es de una fecha (por defecto hoy en la zona del lavadero) con "Ayer", "Mañana", "Otra fecha" (`dd/mm/aaaa`) y "Actualizar"; "Agenda del día" y "Atender reservas" del empleado abren la misma pantalla; el administrador la ve en solo lectura y solo el empleado cambia estados (BR-05); una reserva pertenece al día de su `inicio` local. (pendiente de aprobación del estudiante) | AC-007-01, AC-007-09, AC-007-10 |
| DEC-067 | La agenda ordena por inicio ascendente, 8 por página (paginación en SQL más `paginar_texto` como tope de 4096) y muestra "HH:MM-HH:MM · servicio · tipo · cliente · estado"; los nombres de los clientes se leen por lote. (pendiente de aprobación del estudiante) | AC-007-01 |
| DEC-068 | El detalle muestra nombre del cliente (de Telegram), tipo de vehículo (no hay placa), servicio, horas, duración, precio, observaciones y estado; una reserva `cancelada` no se muestra ("ya no está activa") y una `finalizada` se muestra sin botones. (pendiente de aprobación del estudiante) | AC-007-02, AC-007-08 |
| DEC-069 | Las transiciones viven en el dominio de `reservas` (único Enum, BR-13); `atencion.application` valida el rol empleado y delega; no hay confirmación extra (BR-08 no la exige) y una transición repetida responde "ya estaba …" sin error ni historial. (pendiente de aprobación del estudiante) | AC-007-03, AC-007-04, AC-007-05, AC-007-11 |
| DEC-070 | Sin restricción horaria: se puede iniciar o finalizar antes o después de la hora de la cita y de cualquier fecha; no se retrocede ni se reabre (una confirmada que no se atiende queda confirmada, BR-05). (pendiente de aprobación del estudiante) | AC-007-12 |
| DEC-071 | Cambiar el estado toma `FOR UPDATE` de la fila de la reserva (no del lavadero); orden global de bloqueo lavadero → reserva (SPEC-004 y SPEC-008 lo respetan); cada cambio escribe `historial_estado` con la membresía del empleado y la fecha del reloj inyectable. (pendiente de aprobación del estudiante) | AC-007-03, AC-007-04, AC-007-13 |
| DEC-072 | La agenda se lee en vivo en cada consulta (cumple RNF-007-03: ≤ 1 minuto); no hay refresco automático: el botón "Actualizar" repite la consulta. (pendiente de aprobación del estudiante) | AC-007-01, AC-007-16 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-007-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Agenda y atención del servicio. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Intento de saltar o retroceder una transición de estado no permitida (BR-13); Lista larga (historial, agenda, reporte) que supera los 4096 caracteres de un mensaje de Telegram: se pagina (BR-21); Empleado desactivado con una sesión activa en el bot.
- **SUG-007-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Agenda y atención del servicio. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: depende de las SPEC 003, 013, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-E01 | RF-007-01 | AC-007-01, AC-007-06, AC-007-07, AC-007-09, AC-007-10, AC-007-14, AC-007-16, AC-007-17 | Consultar la agenda de reservas del día |
| HU-E02 | RF-007-02 | AC-007-02, AC-007-06, AC-007-08, AC-007-14, AC-007-16, AC-007-17 | Ver el detalle de una reserva |
| HU-E03 | RF-007-03 | AC-007-03, AC-007-04, AC-007-05, AC-007-06, AC-007-10, AC-007-11, AC-007-12, AC-007-13, AC-007-14, AC-007-15, AC-007-16, AC-007-17 | Actualizar el estado del servicio que se atiende hasta finalizarlo |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
| 0.2 | 2026-11-21 | Alineación previa a la implementación: AC-007-01..06 concretados (orden, páginas de 8, historial con responsable, transiciones prohibidas, empleado desactivado); nuevos AC-007-07..17 (vacío, cancelada/finalizada, navegación de fecha, permisos, idempotencia, sin restricción horaria, concurrencia, aislamiento, cupo, errores, UUID/callback/Cancelar); dependencias reales de §12; DEC-066..072; preguntas P07-01..06 | Pendiente (estudiante) |
