# SPEC-003 — Creación de reserva

| Campo | Valor |
|-------|-------|
| Versión | 0.2 |
| Estado | Borrador v0.2, pendiente de aprobación del estudiante |
| Funcionalidad | Creación de reserva |
| Actores | Cliente |
| Generado | 2026-11-14 (automático); v0.2 alineada el 2026-11-20 |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al cliente reservar vehículo, servicio, fecha y franja, con confirmación automática si hay cupo y sin superposiciones ni duplicados.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Creación de reserva: el cliente elige vehículo, servicio, fecha y franja; el sistema valida capacidad, impide superposiciones y duplicados y registra la reserva **confirmada automáticamente** cuando hay cupo.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Cliente**

## 5. Requisitos funcionales
- **RF-003-01** [HU-C04] Como cliente, quiero solicitar una reserva eligiendo tipo de vehículo, servicio, fecha y franja, validando que la fecha esté entre 2 horas y 30 días de anticipación, y agregando observaciones opcionales, para asegurar mi cupo en el lavadero.
  - Solo el rol cliente puede reservar, y únicamente para sí mismo (DEC-037).
  - Esta SPEC incluye el cálculo de franjas libres (DEC-038), como funciones puras en `reservas/domain`, que SPEC-002 reutilizará.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-003-01 | Rendimiento | La respuesta de la creación de reservas tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |
| RNF-02 | Integridad | Dos solicitudes concurrentes sobre el mismo cupo nunca producen reservas superpuestas ni exceden la capacidad (bloqueo o control de concurrencia) | Fijo (aplica a esta SPEC) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-02:** La disponibilidad se calcula considerando **simultáneamente** la duración del servicio y la capacidad real del lavadero. No basta con que una hora esté libre: el sistema impide reservas que se superpongan o excedan los recursos disponibles.
- **BR-03:** Una reserva exige tipo de vehículo, servicio, fecha y franja; la tarifa se deriva del par servicio + tipo de vehículo y la duración del servicio. Desactivar un servicio o tipo de vehículo con reservas futuras no las cancela: se atienden normalmente y deja de ofrecerse para nuevas reservas (DEC-016).
- **BR-08:** Las operaciones importantes (reservar, modificar, cancelar) piden confirmación explícita al usuario antes de ejecutarse y muestran mensajes claros de resultado o error.
- **BR-10:** El sistema previene reservas duplicadas o inconsistentes (misma reserva enviada dos veces, dos reservas sobre el mismo cupo).
- **BR-12:** La reserva se **confirma automáticamente** si hay cupo en toda la duración del servicio; no existe confirmación manual. El administrador puede modificarla o cancelarla después.
- **BR-14:** Reglas de anticipación por defecto, configurables por el administrador: reservar con mínimo 2 horas y máximo 30 días de anticipación; modificar o cancelar con 2 horas o más de antelación a la cita (el límite es inclusivo). La ventana de anticipación se valida al crear y al modificar (sobre la nueva fecha).
- **BR-16:** La franja base es de 30 minutos. Un servicio ocupa `ceil(duración/30)` franjas consecutivas; la reserva es válida solo si en cada franja ocupada las reservas activas son menos que los puestos disponibles.
- **BR-22:** Una reserva debe terminar a la hora de cierre o antes: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día.
- **BR-24:** Un par servicio + tipo de vehículo sin tarifa definida no se puede reservar.

## 8. Flujos principales
- **HU-C04:** el cliente selecciona tipo de vehículo, servicio, fecha y franja → el sistema muestra un resumen (tipo de vehículo, servicio, fecha, hora, precio y duración) y genera un token de confirmación → el cliente confirma explícitamente → el sistema registra la reserva confirmada (no emite evento ni envía notificaciones: SPEC-005 las resolverá leyendo la tabla `reserva`, DEC-040). Mientras no confirme no se crea nada; Cancelar no crea nada (BR-08).

## 9. Flujos alternativos
- **HU-C04 (alternativo):** la fecha está fuera del rango de 2 horas a 30 días → el sistema rechaza la reserva y pide una fecha válida
- **HU-C04 (alternativo 2):** el cliente envía la misma solicitud dos veces → el sistema devuelve la **misma** reserva con el aviso "ya estaba registrada" (no es un error) y mantiene una sola reserva
- **HU-C04 (excepción):** el cupo se ocupa por otro cliente antes de confirmar → el sistema informa "franja no disponible" y ofrece otras franjas
- **HU-C04 (alternativo 3):** el servicio o el tipo de vehículo está inactivo, o el par no tiene tarifa → el sistema no permite reservar ese par y las reservas existentes no cambian
- **HU-C04 (alternativo 4):** el inicio no está alineado a 30 min, está en el pasado o sus franjas pasan la hora de cierre → el sistema lo rechaza
- **HU-C04 (alternativo 5):** las observaciones superan 300 caracteres → el sistema las rechaza y pide acortarlas
- **HU-C04 (alternativo 6):** el servicio o el tipo pertenecen a otro lavadero → el sistema responde "no encontrado"

## 10. Casos límite
- **HU-C04:** la fecha está fuera del rango de 2 horas a 30 días
- **HU-C04:** el cliente envía la misma solicitud dos veces
- **HU-C04:** el cupo se ocupa por otro cliente antes de confirmar

**Casos límite de dominio (propuesta del agente, a validar por el equipo):**

- Concurrencia sobre el último cupo: dos solicitudes simultáneas para la misma franja (BR-10, BR-16)
- Reserva cuya duración cruza la hora de cierre del lavadero: solo se ofrecen inicios que terminan a la hora de cierre o antes (BR-22)
- Tipo de vehículo sin tarifa definida para el servicio elegido: el par no se puede reservar (BR-24)
- Reserva a menos de 2 horas o a más de 30 días de anticipación (BR-14)

- Confirmación del equipo de los casos límite: **pendiente** (SUG-003-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-003-01** [HU-C04.CA-1] Dado la solicitud es válida y hay cupo, cuando el cliente confirma la reserva, entonces la reserva queda confirmada automáticamente.
- **AC-003-02** [HU-C04.CA-2] Dado que la solicitud se identifica con un token generado al mostrar la pantalla de confirmación, cuando el cliente envía dos veces esa misma confirmación, entonces el segundo envío devuelve la **misma** reserva con el aviso "ya estaba registrada" (no es un error) y existe una sola reserva (BR-10, DEC-031). El índice único `(lavadero_id, clave_idempotencia)` lo garantiza en la base de datos.
- **AC-003-03** [HU-C04.CA-3] Dado el cupo se ocupa antes de confirmar, cuando el cliente intenta reservar, entonces se rechaza y se ofrecen otras franjas.
- **AC-003-04** [HU-C04.CA-4] Dado la ventana de anticipación configurada (por defecto 2 horas y 30 días) y la zona horaria del lavadero, cuando el cliente intenta reservar, entonces se acepta solo si `inicio >= ahora + mínimo` e `inicio <= ahora + máximo` (ambos límites inclusivos); en otro caso se rechaza la solicitud. Los valores salen de la configuración del lavadero (BR-14) y `ahora` viene del reloj inyectable (DEC-033).
- **AC-003-05** [HU-C04.CA-5] Dado el par servicio y tipo de vehículo no tiene tarifa, cuando el cliente intenta reservar, entonces se impide la reserva.
- **AC-003-06** (nuevo, concurrencia, RNF-02) Dado queda un solo cupo en una franja, cuando N solicitudes simultáneas intentan reservarlo, entonces exactamente una queda confirmada y las demás se rechazan con "franja no disponible"; nunca se excede la capacidad ni se superponen reservas.
- **AC-003-07** (nuevo, BR-24, DEC-016) Dado un servicio o un tipo de vehículo inactivo, cuando el cliente intenta reservar ese par, entonces no se puede reservar, y las reservas existentes de ese servicio o tipo no cambian.
- **AC-003-08** (nuevo, BR-22, BR-16) Dado un inicio cuyas `ceil(duración/30)` franjas pasan la hora de cierre, o una franja en el pasado, o un inicio no alineado a 30 minutos, cuando el cliente intenta reservar, entonces se rechaza.
- **AC-003-09** (nuevo, BR-08) Dado el cliente eligió tipo de vehículo, servicio, fecha y franja, cuando el sistema muestra la confirmación, entonces presenta un resumen (tipo de vehículo, servicio, fecha, hora, precio y duración) y no se crea ninguna reserva hasta que el cliente confirma; si pulsa Cancelar, no se crea nada.
- **AC-003-10** (nuevo, P0-07) Dado un servicio o un tipo de vehículo de otro lavadero, cuando el cliente intenta reservar, entonces se trata como no encontrado y no se crea ni cambia nada.
- **AC-003-11** (nuevo, DEC-034) Dado una reserva creada, cuando después cambian el precio de la tarifa o la duración del servicio, entonces la reserva conserva el precio y la duración vigentes al momento de crearla.
- **AC-003-12** (nuevo, DEC-036, DEC-037) Dado las observaciones opcionales, cuando exceden 300 caracteres, entonces se rechazan; y solo el rol cliente puede reservar, para sí mismo (un empleado o administrador recibe acceso denegado).

## 12. Dependencias
**Externas (propuestas por el agente a partir del contexto, a confirmar):**

- Base de datos con transacciones o bloqueo para evitar superposiciones (RNF-02)
- Número de puestos del lavadero: SPEC-003 solo necesita **leerlo** desde `configuracion` (DEC-039). En la verificación del 2026-11-20 existe la columna `lavadero.puestos` (por defecto 1) pero `configuracion` no la expone en su modelo, DTO ni API de lectura: backend-dev añade esa lectura de solo lectura. Cambiarlo desde Telegram queda en SPEC-012 RF-012-02.
- Anticipación mínima y máxima (BR-14) y zona horaria del lavadero: existen en `configuracion` y se leen con `ConfiguracionApi.lectura.consultar(lavadero_id)` (`ConfiguracionDto`: `zona_horaria`, `reglas`, `horario`). Reloj inyectable: puerto `Clock` en `shared`.
- Cálculo de franjas libres (núcleo de SPEC-002): se implementa aquí como funciones puras en `reservas/domain` y SPEC-002 lo reutilizará después (DEC-038).
- Esquema: la reserva guarda `duracion_minutos` (columna nueva, migración aditiva) y `fin = inicio + franjas × 30 min` (DEC-041).

**Entre SPEC:**

- SPEC-002 Consulta de disponibilidad
- SPEC-009 Configuración del establecimiento
- SPEC-010 Catálogo de servicios
- SPEC-011 Tipos de vehículo y tarifas
- SPEC-012 Duración y capacidad
- SPEC-015 Identificación y acceso por Telegram

> **Pendiente:** dependencias técnicas concretas (lenguaje, framework, base de datos, despliegue): corresponden a la etapa de arquitectura, no definida en este documento.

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
| DEC-001 | La reserva se confirma automáticamente si hay cupo; el administrador puede modificarla o cancelarla después. | BR-12 |
| DEC-003 | Reservar con mínimo 2 h y máximo 30 días de anticipación; modificar o cancelar con 2 h o más de antelación; configurable. | BR-14 |
| DEC-006 | Franja base de 30 min; un servicio ocupa `ceil(duración/30)` franjas; válido si las reservas activas son menos que los puestos en cada franja. | BR-16 |
| DEC-008 | La **duración** depende solo del servicio; la **tarifa** depende del par servicio + tipo de vehículo. | BR-03 |
| DEC-011 | La ventana de anticipación (mín. 2 h, máx. 30 días) se valida **al crear** y **al modificar** (sobre la nueva fecha). El límite de 2 h es **inclusivo**: se permite modificar o cancelar con 2 h o más. | BR-14 |
| DEC-014 | Una reserva debe **terminar a la hora de cierre o antes**: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día. | BR-22 |
| DEC-016 | Desactivar un servicio o tipo de vehículo con reservas futuras **no las cancela**: se atienden normalmente y deja de ofrecerse para nuevas. Un par servicio + tipo **sin tarifa no se puede reservar**. | BR-03, BR-24 |
| DEC-031 | La solicitud se identifica con un token generado al mostrar la pantalla de confirmación; el doble envío devuelve la misma reserva con aviso. (pendiente de aprobación del estudiante) | AC-003-02 |
| DEC-032 | Sin regla extra de duplicado por contenido: un cliente puede tener dos reservas a la misma hora. (pendiente de aprobación del estudiante) | AC-003-02 |
| DEC-033 | Anticipación inclusiva, configurable, con zona horaria del lavadero y reloj inyectable. (pendiente de aprobación del estudiante) | AC-003-04 |
| DEC-034 | La reserva guarda el precio y la duración vigentes al crear. (pendiente de aprobación del estudiante) | AC-003-11 |
| DEC-035 | Solo cuentan para la capacidad las reservas activas (por ahora `confirmada`; SPEC-004 y SPEC-007 definirán el resto). (pendiente de aprobación del estudiante) | AC-003-06 |
| DEC-036 | Observaciones opcionales de máximo 300 caracteres. (pendiente de aprobación del estudiante) | AC-003-12 |
| DEC-037 | Solo el rol cliente reserva, para sí mismo (en la demo se usa `/demo_rol`). (pendiente de aprobación del estudiante) | AC-003-12 |
| DEC-038 | SPEC-003 incluye el cálculo de franjas libres, como funciones puras reutilizables por SPEC-002. (pendiente de aprobación del estudiante) | AC-003-03, AC-003-06, AC-003-08 |
| DEC-039 | SPEC-003 solo necesita leer los puestos desde `configuracion`; backend-dev añade esa lectura de solo lectura (columna con valor por defecto si no existe). Cambiarlos desde Telegram queda en SPEC-012. (pendiente de aprobación del estudiante) | AC-003-06 |
| DEC-040 | SPEC-003 no emite evento "reserva creada" ni crea tabla de eventos; SPEC-005 lo resolverá leyendo la tabla `reserva`. (pendiente de aprobación del estudiante) | AC-003-01 |
| DEC-041 | La reserva guarda `duracion_minutos` (columna nueva, migración aditiva) y `fin = inicio + franjas × 30 min`. (pendiente de aprobación del estudiante) | AC-003-11 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-003-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Creación de reserva. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Concurrencia sobre el último cupo: dos solicitudes simultáneas para la misma franja (BR-10, BR-16); Reserva cuya duración cruza la hora de cierre del lavadero: solo se ofrecen inicios que terminan a la hora de cierre o antes (BR-22); Tipo de vehículo sin tarifa definida para el servicio elegido: el par no se puede reservar (BR-24); Reserva a menos de 2 horas o a más de 30 días de anticipación (BR-14).
- **SUG-003-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Creación de reserva. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: Base de datos con transacciones o bloqueo para evitar superposiciones (RNF-02); depende de las SPEC 002, 009, 010, 011, 012, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-C04 | RF-003-01 | AC-003-01, AC-003-02, AC-003-03, AC-003-04, AC-003-05, AC-003-06, AC-003-07, AC-003-08, AC-003-09, AC-003-10, AC-003-11, AC-003-12 | Solicitar una reserva eligiendo tipo de vehículo, servicio, fecha y franja, validando que la fecha esté entre 2 horas y 30 días de anticipación, y agregando observaciones opcionales |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
| 0.2 | 2026-11-20 | Alineación previa a la implementación: AC-003-02 (token de confirmación y aviso "ya estaba registrada") y AC-003-04 (ventana inclusiva, configurable, zona horaria del lavadero) reescritos; AC-003-01, 03 y 05 se mantienen; nuevos AC-003-06..12; dependencias de §12 (puestos pendientes de SPEC-012, franjas libres, evento en el outbox); DEC-031..038 | Pendiente (estudiante) |
| 0.2.1 | 2026-11-20 | DEC-039..041: solo lectura de puestos, sin evento "reserva creada" (se quita de §8 y §12) y `duracion_minutos` con `fin = inicio + franjas × 30 min` | Pendiente (estudiante) |
