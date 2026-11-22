# SPEC-002 — Consulta de disponibilidad

| Campo | Valor |
|-------|-------|
| Versión | 0.2 |
| Estado | Borrador v0.2, pendiente de aprobación del estudiante |
| Funcionalidad | Consulta de disponibilidad |
| Actores | Cliente |
| Generado | 2026-11-14 (automático); v0.2 alineada el 2026-11-21 |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Mostrar al cliente las fechas y franjas libres considerando a la vez la duración del servicio y la capacidad real del lavadero.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Consulta de disponibilidad: fechas y franjas libres, considerando duración del servicio y capacidad real; una franja de inicio es válida solo si, en cada franja que el servicio ocuparía, las reservas activas son menos que los puestos y la reserva termina a la hora de cierre o antes (BR-22); los espacios reservados se bloquean.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Cliente**

## 5. Requisitos funcionales
- **RF-002-01** [HU-C03] Como cliente, quiero consultar fechas y franjas horarias disponibles para un servicio, para elegir un horario conveniente.
  - Las franjas libres ya se calculan en `reservas/domain` (SPEC-003, DEC-038); SPEC-002 añade la consulta independiente "Ver disponibilidad" (clave de menú `disponibilidad`, nueva) y la sugerencia de otras fechas (DEC-093). Los pasos fecha y hora del flujo de reservar (SPEC-003) siguen como están.
  - La disponibilidad depende del servicio (duración) y no del tipo de vehículo (DEC-094).

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-002-01 | Rendimiento | La respuesta de la consulta de disponibilidad tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |
| RNF-002-03 | Actualización | La información mostrada por la consulta de disponibilidad se actualiza como máximo cada 1 minuto | **1 minuto** (Modelo LLM (propuesta), 2026-11-14) |
| RNF-02 | Integridad | Dos solicitudes concurrentes sobre el mismo cupo nunca producen reservas superpuestas ni exceden la capacidad (bloqueo o control de concurrencia) | Fijo (aplica a esta SPEC) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

> La disponibilidad mostrada puede estar desactualizada; la reserva siempre se revalida al crear (RNF-02).

## 7. Reglas de negocio
- **BR-02:** La disponibilidad se calcula considerando **simultáneamente** la duración del servicio y la capacidad real del lavadero. No basta con que una hora esté libre: el sistema impide reservas que se superpongan o excedan los recursos disponibles.
- **BR-16:** La franja base es de 30 minutos. Un servicio ocupa `ceil(duración/30)` franjas consecutivas; la reserva es válida solo si en cada franja ocupada las reservas activas son menos que los puestos disponibles.
- **BR-22:** Una reserva debe terminar a la hora de cierre o antes: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día.

## 8. Flujos principales
- **HU-C03:** el cliente toca "Ver disponibilidad" → elige un servicio activo (paginado) → elige una fecha entre los días con atención de la ventana de reservar → el sistema muestra los inicios libres de ese día en líneas de 6 horas (por ejemplo `08:00  08:30  10:00 …`), la duración del servicio y el aviso "La disponibilidad puede cambiar; se confirma al reservar", con "Actualizar", "Otra fecha" y "Reservar este servicio" (abre el flujo de SPEC-003).

## 9. Flujos alternativos
- **HU-C03 (alternativo):** no hay ningún inicio con cupo en la fecha consultada → el sistema informa la falta de cupos y sugiere hasta 5 otras fechas con cupo de la ventana, las más cercanas a la consultada, como botones; si ningún día de la ventana tiene cupo informa "No hay disponibilidad en los próximos N días".
- **HU-C03 (alternativo 2):** el servicio se desactivó o no existe → el sistema informa que ya no está disponible y vuelve a la lista (DEC-016).
- **HU-C03 (alternativo 3):** el día no tiene horario de atención o la fecha queda fuera de la ventana → no se ofrece como fecha; si llega por un botón viejo se rechaza.
- **HU-C03 (excepción):** error al consultar disponibilidad en el backend → el sistema informa el error y ofrece Reintentar.

## 10. Casos límite
- **HU-C03:** no hay disponibilidad para el servicio seleccionado (AC-002-02, AC-002-03).
- **HU-C03:** error al consultar disponibilidad en el backend (AC-002-13).
- Concurrencia sobre el último cupo: la consulta puede mostrar un cupo que otro cliente ocupa; la reserva revalida (AC-002-12, RNF-02).
- Reserva cuya duración cruza la hora de cierre: solo se ofrecen inicios que terminan al cierre o antes (AC-002-01).
- Servicio con duración no múltiplo de 30 (AC-002-04).
- Horario con apertura no alineada o con varios tramos (AC-002-05).
- Confirmación del equipo de los casos límite: **pendiente** (SUG-002-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-002-01** [HU-C03.CA-1] Dado el cliente consulta disponibilidad para un servicio, cuando el sistema calcula los cupos, entonces se muestran solo los inicios donde en cada una de las `ceil(duración/30)` franjas ocupadas las reservas activas son menos que los puestos y la reserva termina a la hora de cierre o antes. Ejemplo: horario 08:00-12:00, servicio de 60 min, 1 puesto y una reserva activa 09:00-10:00 → inicios libres 08:00, 10:00, 10:30 y 11:00 (08:30 a 09:30 solapan con la reserva; 11:30 terminaría a las 12:30); con 2 puestos son 08:00, 08:30, 09:00, 09:30, 10:00, 10:30 y 11:00.
- **AC-002-02** [HU-C03.CA-2] Dado no hay ningún inicio con cupo en la fecha consultada, cuando el cliente consulta, entonces se informa la falta de cupos y se sugieren hasta 5 otras fechas con cupo dentro de la ventana, las más cercanas a la consultada (empate: la más temprana), en orden cronológico y como botones que abren esa fecha.
- **AC-002-03** (nuevo) Dado ningún día de la ventana con cupo para el servicio, cuando el cliente consulta, entonces se informa "No hay disponibilidad en los próximos N días" (N = días de la ventana) sin botones de fecha.
- **AC-002-04** (nuevo, BR-16) Dado un servicio de 45 minutos, cuando se calcula, entonces ocupa 2 franjas (`ceil(45/30)`) y los inicios libres son los de 2 franjas libres consecutivas; con 30 minutos ocupa 1 y con 31 minutos ocupa 2.
- **AC-002-05** (nuevo, P03-16, P03-17) Dado un horario con apertura no alineada (08:10) o con dos tramos (08:00-12:00 y 14:00-18:00), cuando se calcula, entonces el primer inicio es 08:30, los inicios son hh:00 o hh:30 y una reserva no cruza el descanso del mediodía.
- **AC-002-06** (nuevo, BR-14) Dado la ventana de reserva configurada (por defecto mínimo 2 h y máximo 30 días), cuando se calcula, entonces no se ofrece un inicio anterior a `ahora + mínimo` ni posterior a `ahora + máximo` (ambos límites inclusivos, zona del lavadero, reloj inyectable) y una fecha fuera de la ventana se rechaza.
- **AC-002-07** (nuevo, DEC-035) Dado las reservas en distintos estados, cuando se calcula, entonces las `confirmada` y `en atención` ocupan cupo y las `cancelada` y `finalizada` no.
- **AC-002-08** (nuevo, BR-23) Dado los puestos configurados, cuando el administrador los reduce o aumenta (SPEC-012), entonces la siguiente consulta usa el valor vigente.
- **AC-002-09** (nuevo, DEC-094, DEC-016) Dado un servicio inactivo, inexistente o de otro lavadero, cuando el cliente consulta, entonces se informa que ya no está disponible o "no encontrado" respectivamente; la consulta no exige tipo de vehículo ni tarifa.
- **AC-002-10** (nuevo, BR-05) Dado un empleado o un administrador (o un callback `dp:*` enviado por ellos), cuando intenta usar esta consulta, entonces el backend lo deniega; sin perfil se pide el enlace de inicio (SPEC-015).
- **AC-002-11** (nuevo, P0-07) Dado reservas de otro lavadero, cuando se calcula, entonces no ocupan cupo del lavadero del cliente, y los puestos, el horario y la zona son los del lavadero del contexto.
- **AC-002-12** (nuevo, RNF-02, DEC-097) Dado un cupo mostrado como libre que otro cliente reserva después, cuando el cliente intenta reservarlo, entonces `confirmar_reserva` lo rechaza ("franja no disponible"); y dado que el cupo se ocupó, cuando el cliente pulsa "Actualizar", entonces ya no se ofrece (la consulta lee la base de datos en cada vez, RNF-002-03).
- **AC-002-13** (nuevo, excepciones) Dado un error del backend, cuando el cliente consulta, entonces recibe un mensaje claro (sin trazas) con Reintentar.
- **AC-002-14** (nuevo, DEC-098) Dado un servicio con tarifa para algún tipo, cuando se compara con SPEC-003, entonces todo inicio ofrecido por SPEC-002 es aceptado por `preparar_reserva` si nada cambió y todo inicio no ofrecido es rechazado (prueba de coherencia entre ambas, con la misma función pura de dominio).
- **AC-002-15** (nuevo) Dado cualquier pantalla de esta SPEC, cuando se muestra, entonces no contiene UUID, ningún mensaje supera 4096 caracteres, todo `callback_data` mide 64 bytes o menos (`dp:d:<servicio_id>:AAAA-MM-DD` = 52; `dp:f:<servicio_id>:<pág>` = 45) y Cancelar sube un nivel (franjas → fechas → servicios → menú del cliente).

## 12. Dependencias
**Construido (lectura del código, 2026-11-21):**

- `reservas/domain/franjas.py`: `franjas_ocupadas`, `fin_de_reserva`, `cabe_en_horario`, `ventana_valida`, `validar_inicio`, `inicios_del_dia`, `hay_cupo`, `inicios_libres(fecha, franjas, horario, zona, ocupaciones, puestos, ahora, min_horas, max_dias)`, `mas_cercanos`.
- `reservas.application`: `ConsultarFranjasLibres` (exige rol cliente, servicio, tipo **y tarifa**; devuelve `FranjasLibresDto`) y `ReservaRepo.ocupaciones(lavadero, desde, hasta)`; `ESTADOS_ACTIVOS`.
- `configuracion`: horario, `puestos`, reglas de ventana y zona (`ConfiguracionDto`). `catalogo`: `servicio`, `servicios_activos`.
- Telegram: pasos de fecha y hora de `rv:*` (con la ventana calculada en el borde, P03-31); menú del cliente sin "Ver disponibilidad".

**Falta (backend-dev):** casos de uso `ConsultarDisponibilidadServicio(servicio_id, fecha)` (sin tipo ni tarifa; solo servicio activo) y `SugerirFechasConCupo(servicio_id, fecha_referencia)` en `reservas.application` (una lectura de ocupaciones para toda la ventana y la función pura `inicios_libres` por día); DTOs `DisponibilidadDto` y `FechaConCupoDto`; exponerlos en `ReservasApi`. `ConsultarFranjasLibres` no cambia. Sin migración.
**Falta (telegram-dev):** `handlers/disponibilidad.py` (prefijo `dp:`), línea de horas de a 6, botón "Reservar este servicio" (abre `rv:menu`), registro en `navegacion` y botón "Ver disponibilidad" en `mensajes.MENU` y `teclados.menu_por_rol` del cliente.

**Entre SPEC:**

- SPEC-003 Creación de reserva (funciones puras, validaciones, revalidación al confirmar)
- SPEC-004 y SPEC-008 (modifican la ocupación; usan las mismas franjas)
- SPEC-009 Configuración (horario, ventana, zona)
- SPEC-010 Catálogo de servicios (servicio y duración)
- SPEC-012 Duración y capacidad (puestos y duración)
- SPEC-015 Identificación y acceso por Telegram (rol cliente)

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
| DEC-006 | Franja base de 30 min; un servicio ocupa `ceil(duración/30)` franjas; válido si las reservas activas son menos que los puestos en cada franja. | BR-16 |
| DEC-014 | Una reserva debe **terminar a la hora de cierre o antes**: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día. | BR-22 |
| DEC-093 | SPEC-002 se ofrece como consulta independiente "Ver disponibilidad" (clave `disponibilidad`, callbacks `dp:*` sin estado en memoria) además de los pasos fecha y hora que SPEC-003 ya implementa; no se modifica `ConsultarFranjasLibres`. (pendiente de aprobación del estudiante) | AC-002-01, AC-002-15 |
| DEC-094 | La disponibilidad depende de la duración del servicio y no del tipo de vehículo (DEC-008): la consulta no pide tipo ni exige tarifa (BR-24 se valida al reservar); solo se consulta un servicio activo. (pendiente de aprobación del estudiante) | AC-002-09 |
| DEC-095 | Las fechas ofrecidas son los días con atención entre `ahora + mínimo` y `ahora + máximo` (BR-14) en la zona del lavadero; "otras fechas" son hasta 5 días con al menos un inicio libre, los más cercanos a la consultada (empate: el más temprano), en orden cronológico. (pendiente de aprobación del estudiante) | AC-002-02, AC-002-03, AC-002-06 |
| DEC-096 | La consulta es informativa: los inicios libres se muestran como texto en líneas de 6 horas (máximo 48 al día, menos de 4096 caracteres) y "Reservar este servicio" abre el flujo de SPEC-003 desde el principio, sin preselección. (pendiente de aprobación del estudiante) | AC-002-01, AC-002-15 |
| DEC-097 | La información puede estar desactualizada: se avisa en pantalla, "Actualizar" relee la base de datos (RNF-002-03: ≤ 1 minuto) y la reserva siempre revalida al confirmar (RNF-02); no hay caché ni bloqueo en la consulta. (pendiente de aprobación del estudiante) | AC-002-12 |
| DEC-098 | SPEC-002 reutiliza las funciones puras de `reservas/domain` (DEC-038) y solo lo consulta el cliente (P03-26); la coherencia con `preparar_reserva` se prueba para un par con tarifa. (pendiente de aprobación del estudiante) | AC-002-10, AC-002-14 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-002-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Consulta de disponibilidad. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Concurrencia sobre el último cupo: dos solicitudes simultáneas para la misma franja (BR-10, BR-16); Reserva cuya duración cruza la hora de cierre del lavadero: solo se ofrecen inicios que terminan a la hora de cierre o antes (BR-22).
- **SUG-002-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Consulta de disponibilidad. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: Base de datos con transacciones o bloqueo para evitar superposiciones (RNF-02); depende de las SPEC 009, 010, 012, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-C03 | RF-002-01 | AC-002-01, AC-002-02, AC-002-03, AC-002-04, AC-002-05, AC-002-06, AC-002-07, AC-002-08, AC-002-09, AC-002-10, AC-002-11, AC-002-12, AC-002-13, AC-002-14, AC-002-15 | Consultar fechas y franjas horarias disponibles para un servicio |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
| 0.2 | 2026-11-21 | Alineación previa a la implementación: AC-002-01 y AC-002-02 concretados (ejemplo numérico, 5 fechas sugeridas); nuevos AC-002-03..15 (sin ventana con cupo, duración, horario, ventana, estados, puestos, servicio inactivo, permisos, aislamiento, desactualización, errores, coherencia con SPEC-003, UUID/callback); dependencias reales de §12; DEC-093..098; preguntas P02-01..04 | Pendiente (estudiante) |
