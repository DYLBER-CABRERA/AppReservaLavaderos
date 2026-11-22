# SPEC-012 — Duración y capacidad

| Campo | Valor |
|-------|-------|
| Versión | 0.2 |
| Estado | Borrador v0.2, pendiente de aprobación del estudiante |
| Funcionalidad | Duración y capacidad |
| Actores | Administrador |
| Generado | 2026-11-14 (automático); v0.2 alineada el 2026-11-21 |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al administrador definir la duración de cada servicio y el número de puestos del lavadero (único, igual en todas las franjas).

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Duración y capacidad: tiempo estimado por servicio y número de puestos del lavadero (un único número, igual en todas las franjas, BR-23). La franja base es de 30 minutos y un servicio ocupa `ceil(duración/30)` franjas consecutivas.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Administrador**

## 5. Requisitos funcionales
- **RF-012-01** [HU-A05] Como administrador, quiero definir la duración estimada de cada servicio, para gestionar la capacidad de atención.
  - La duración se edita desde el flujo "Editar servicio" de SPEC-010 (`EditarServicio`, cotas DEC-021: entero de 1 a 1440 minutos); SPEC-012 no crea un caso de uso nuevo para ella (DEC-042).
- **RF-012-02** [HU-A06] Como administrador, quiero configurar el número de puestos del lavadero, para ajustar la capacidad operativa.
  - Nuevo caso de uso `ConfigurarPuestos` en `configuracion` (entero de 1 a 50, DEC-043) y consulta de sobrecupo en `reservas` (DEC-044, DEC-045).
- **RF-012-03** (alcance de interfaz, sin historia propia) El botón "Horarios y puestos" del menú del administrador agrupa en Telegram: puestos, horario de atención y atajo a la duración de los servicios (DEC-042, DEC-046). El horario sigue siendo el flujo de SPEC-009.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-012-01 | Rendimiento | La respuesta de la configuración de duración y capacidad tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-02:** La disponibilidad se calcula considerando **simultáneamente** la duración del servicio y la capacidad real del lavadero. No basta con que una hora esté libre: el sistema impide reservas que se superpongan o excedan los recursos disponibles.
- **BR-03:** Una reserva exige tipo de vehículo, servicio, fecha y franja; la tarifa se deriva del par servicio + tipo de vehículo y la duración del servicio. Desactivar un servicio o tipo de vehículo con reservas futuras no las cancela: se atienden normalmente y deja de ofrecerse para nuevas reservas (DEC-016).
- **BR-04:** Solo el administrador configura datos del lavadero, servicios, tarifas, duración, horarios, capacidad, reglas de reserva y empleados.
- **BR-16:** La franja base es de 30 minutos. Un servicio ocupa `ceil(duración/30)` franjas consecutivas; la reserva es válida solo si en cada franja ocupada las reservas activas son menos que los puestos disponibles.
- **BR-23:** La capacidad es un único número de puestos por lavadero, igual en todas las franjas. Reducirla no cancela reservas existentes: aplica a las nuevas reservas y se advierte al administrador de las franjas que quedan en sobrecupo.

## 8. Flujos principales
- **HU-A05:** el administrador abre "Horarios y puestos" → "Duración de servicios" → elige un servicio → escribe la duración en minutos → el sistema muestra el resumen y pide confirmar (flujo de edición de SPEC-010) → guarda el valor.
- **HU-A06:** el administrador abre "Horarios y puestos" → "Puestos" → el sistema muestra el valor vigente → escribe el nuevo número → el sistema consulta el sobrecupo con ese valor y muestra un resumen (con la advertencia si la hay) → el administrador confirma → el sistema guarda y muestra el resultado.
- **Horario:** "Horarios y puestos" → "Horario de atención" abre el flujo de SPEC-009 (`cfg:horario`) sin duplicar su lógica (DEC-046).

## 9. Flujos alternativos
- **HU-A05 (alternativo):** la duración no es múltiplo de 30 → el sistema guarda los minutos indicados y la reserva ocupa `ceil(duración/30)` franjas (45 min = 2 franjas; 60 min = 2; 61 min = 3).
- **HU-A05 (alternativo 2):** la duración es 0, negativa, no numérica, decimal o mayor que 1440 → el sistema la rechaza, conserva el valor anterior y vuelve a pedirla.
- **HU-A05 (excepción):** error al guardar la duración → el sistema informa el error, conserva el valor anterior y permite reintentar.
- **HU-A06 (alternativo):** la capacidad es reducida con reservas futuras → el sistema advierte las franjas en sobrecupo antes de guardar y las muestra de nuevo al guardar; no cancela ni modifica reservas (BR-23).
- **HU-A06 (alternativo 2):** la capacidad es igual o mayor que la vigente → el sistema guarda sin advertencia (igual: sin cambios).
- **HU-A06 (alternativo 3):** la capacidad es 0, negativa, decimal, no numérica o mayor que 50 → el sistema la rechaza y pide un entero positivo.
- **HU-A06 (excepción):** error al guardar la capacidad → el sistema informa el error, conserva el valor anterior y permite reintentar.

## 10. Casos límite
- **HU-A05:** la duración no es múltiplo de 30 (AC-012-01).
- **HU-A05:** error al guardar la duración (AC-012-09).
- **HU-A06:** la capacidad es reducida con reservas existentes (AC-012-03, AC-012-06).
- **HU-A06:** error al guardar la capacidad (AC-012-09).
- Cambiar la duración con reservas ya creadas: esas reservas conservan su duración y precio (DEC-034, AC-012-10).
- Reducir puestos mientras un cliente confirma una reserva: `ConfirmarReserva` lee los puestos antes de tomar el bloqueo del lavadero, así que una reserva simultánea puede entrar con el valor anterior; se acepta en el prototipo (P12-02).
- Confirmación del equipo de los casos límite: **pendiente** (SUG-012-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-012-01** [HU-A05.CA-1] Dado el administrador define la duración de un servicio, cuando es un entero de 1 a 1440 minutos, entonces se guarda y `ConsultarCatalogo.par(...).servicio.duracion_min` la devuelve; el cálculo de franjas usa `ceil(duración/30)` (45 → 2 franjas, 60 → 2, 61 → 3).
- **AC-012-02** [HU-A05.CA-2] Dado el administrador ingresa una duración cero, negativa, decimal, vacía, no numérica o mayor que 1440, cuando guarda, entonces se rechaza el valor, se conserva el anterior y se vuelve a pedir.
- **AC-012-03** [HU-A06.CA-1] Dado el administrador reduce la capacidad, cuando existen reservas futuras con más reservas activas que los nuevos puestos en alguna franja, entonces se advierte de esas franjas (con la hora y el número de reservas) antes y después de guardar, sin cancelar ni modificar reservas, y las reservas siguen `confirmada`.
- **AC-012-04** [HU-A06.CA-2] Dado el administrador ingresa una capacidad cero, negativa, decimal, vacía, no numérica o mayor que 50, cuando guarda, entonces se rechaza, se conserva el valor anterior y se pide un entero positivo.
- **AC-012-05** (nuevo) Dado el administrador guarda una capacidad igual o mayor que la vigente, cuando confirma, entonces se guarda sin advertencia (igual: "sin cambios") y `ConsultarConfiguracion.puestos` la refleja de inmediato para SPEC-003.
- **AC-012-06** (nuevo, BR-23, DEC-044) Dado la consulta de sobrecupo, cuando se evalúa, entonces cuenta solo reservas activas (`ESTADOS_ACTIVOS`) en franjas futuras de 30 minutos; una franja con exactamente tantas activas como puestos nuevos NO es sobrecupo (hay sobrecupo si activas > puestos nuevos); canceladas, finalizadas y franjas pasadas no cuentan; sin franjas en sobrecupo no hay advertencia.
- **AC-012-07** (nuevo, BR-04) Dado un empleado o un cliente, cuando intenta cambiar puestos o editar la duración de un servicio (incluso con un callback conocido), entonces el backend lo deniega y no cambia nada; "Horarios y puestos" solo aparece en el menú del administrador.
- **AC-012-08** (nuevo, P0-07) Dado un administrador del lavadero A, cuando cambia puestos, entonces solo cambian los de A y el sobrecupo cuenta solo reservas de A; editar la duración de un servicio de B responde "no encontrado".
- **AC-012-09** (nuevo, excepciones) Dado un fallo técnico al guardar duración o puestos (`ErrorGuardado`), cuando el administrador confirma, entonces recibe un mensaje claro con la opción de reintentar y el valor anterior se conserva.
- **AC-012-10** (nuevo, DEC-034) Dado reservas ya creadas, cuando cambia la duración de su servicio o los puestos, entonces esas reservas conservan su `duracion_minutos`, `fin` y precio; el cambio aplica solo a nuevas reservas.
- **AC-012-11** (nuevo, P11-11) Dado cualquier paso de entrada o confirmación de duración, puestos u horario, cuando el administrador pulsa Cancelar, entonces no se guarda nada, aparece "Listo, no se hizo ningún cambio." y vuelve a la pantalla de origen; desde el menú "Horarios y puestos" sube al menú principal. Los mensajes no muestran UUID y todo `callback_data` mide 64 bytes o menos.
- **AC-012-12** (nuevo, DEC-046) Dado "Horarios y puestos → Horario de atención", cuando el administrador lo usa, entonces abre y guarda con el flujo de SPEC-009 (mismas reglas y pruebas de SPEC-009), sin lógica duplicada.

## 12. Dependencias
**Construido (lectura del código, 2026-11-21):**

- `catalogo`: `EditarServicio`/`EditarServicioCmd` (nombre, `duracion_min`, descripción; cotas DEC-021) y `ConsultarCatalogo.par`. La duración ya se edita; falta solo el atajo de menú.
- `configuracion`: `ConfiguracionDto.puestos` y `ConsultarConfiguracion.puestos` (solo lectura, DEC-039); `ConfigurarHorario` (SPEC-009). Columna `lavadero.puestos` (default 1, `CHECK puestos > 0`); sin migración nueva.
- `reservas`: `ESTADOS_ACTIVOS`, `Ocupacion` y `ReservaRepo.ocupaciones(lavadero, desde, hasta)`.
- Telegram: `cfg:*` (SPEC-009), `srv:ed:*` (SPEC-010), navegación de Cancelar (P11-11..13); en `mensajes.MENU` la clave `horarios` ("Horarios y puestos") hoy es "próximamente".

**Falta (backend-dev):** `ConfigurarPuestos` + puerto `guardar_puestos` en `configuracion` (con `FOR UPDATE` del lavadero); `ConsultarSobrecupo(ctx, puestos_nuevos)` en `reservas` y su exposición en `ReservasApi`; `ErrorGuardado` ante fallo técnico.
**Falta (telegram-dev):** `handlers/horarios_puestos.py` (prefijo `hp:`), registro en `navegacion` (padre de `hp:*` = principal; clave `hp_flujo` en `FLUJOS`) y conectar `horarios` en `teclados.menu_por_rol`.

**Entre SPEC:**

- SPEC-009 Configuración del establecimiento (horario y lectura de configuración)
- SPEC-010 Catálogo de servicios (edición de la duración)
- SPEC-003 Creación de reserva (consumidor de puestos y duración; `ESTADOS_ACTIVOS`)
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
| DEC-006 | Franja base de 30 min; un servicio ocupa `ceil(duración/30)` franjas; válido si las reservas activas son menos que los puestos en cada franja. | BR-16 |
| DEC-008 | La **duración** depende solo del servicio; la **tarifa** depende del par servicio + tipo de vehículo. | BR-03 |
| DEC-015 | La capacidad es **un único número de puestos por lavadero**, igual en todas las franjas. Reducirla **no cancela** reservas existentes: aplica a nuevas reservas y el administrador recibe una advertencia con las franjas que quedan en sobrecupo. | BR-23 |
| DEC-016 | Desactivar un servicio o tipo de vehículo con reservas futuras **no las cancela**: se atienden normalmente y deja de ofrecerse para nuevas. Un par servicio + tipo **sin tarifa no se puede reservar**. | BR-03, BR-24 |
| DEC-042 | SPEC-012 reutiliza `EditarServicio` (SPEC-010, cotas DEC-021) para la duración y añade el menú "Horarios y puestos" (clave `horarios`, callbacks `hp:*`) con tres entradas: Puestos, Horario de atención y Duración de servicios (atajo a la lista de servicios). (pendiente de aprobación del estudiante) | AC-012-01, AC-012-02, AC-012-11 |
| DEC-043 | Los puestos son un entero de 1 a 50 (cota conservadora no fijada por la SPEC); la entrada es solo dígitos. (pendiente de aprobación del estudiante) | AC-012-04, AC-012-05 |
| DEC-044 | El sobrecupo lo calcula `reservas` (dueño de la tabla `reserva`) con `ConsultarSobrecupo(ctx, puestos_nuevos)`: franjas de 30 min futuras con activas > puestos nuevos; la interfaz lo muestra en la pantalla de confirmación y tras guardar, y lista como máximo 10 franjas más "y N más" (BR-21). (pendiente de aprobación del estudiante) | AC-012-03, AC-012-06 |
| DEC-045 | `ConfigurarPuestos` toma `FOR UPDATE` del lavadero, es idempotente (mismo valor = sin cambios) y solo la ejecuta el administrador; `configuracion` no lee `reserva`: la interfaz orquesta ambos casos de uso. (pendiente de aprobación del estudiante) | AC-012-05, AC-012-07 |
| DEC-046 | El horario de atención se edita con el flujo de SPEC-009 (`cfg:horario`); "Horarios y puestos" solo lo enlaza. Reducir el horario no cancela ni advierte reservas (fuera de alcance, P12-03). (pendiente de aprobación del estudiante) | AC-012-12 |
| DEC-047 | Ante `ErrorGuardado` se informa y se conserva el valor anterior; el reintento repite la confirmación sin pedir de nuevo el dato. (pendiente de aprobación del estudiante) | AC-012-09 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-012-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Duración y capacidad. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Reducción del número de puestos con reservas ya hechas: no se cancelan, aplica a nuevas reservas y se advierte al administrador de las franjas en sobrecupo (BR-23).
- **SUG-012-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Duración y capacidad. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: depende de las SPEC 009, 010, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-A05 | RF-012-01 | AC-012-01, AC-012-02, AC-012-07, AC-012-08, AC-012-09, AC-012-10, AC-012-11 | Definir la duración estimada de cada servicio |
| HU-A06 | RF-012-02 | AC-012-03, AC-012-04, AC-012-05, AC-012-06, AC-012-07, AC-012-08, AC-012-09, AC-012-10, AC-012-11 | Configurar el número de puestos del lavadero |
| (interfaz) | RF-012-03 | AC-012-11, AC-012-12 | Menú "Horarios y puestos" y horario de atención |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
| 0.2 | 2026-11-21 | Alineación previa a la implementación: AC-012-01..04 concretados (rangos, rechazos, advertencia de sobrecupo); nuevos AC-012-05..12; RF-012-03 (menú "Horarios y puestos"); dependencias reales de §12; DEC-042..047; preguntas P12-01..04 | Pendiente (estudiante) |
