# SPEC-014 — Reportes

| Campo | Valor |
|-------|-------|
| Versión | 0.2 |
| Estado | Borrador v0.2, pendiente de aprobación del estudiante |
| Funcionalidad | Reportes |
| Actores | Administrador |
| Generado | 2026-11-14 (automático); v0.2 alineada el 2026-11-21 |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Mostrar al administrador reportes de reservas por periodo, servicios más solicitados, ocupación y cancelaciones.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Reportes: reservas por periodo, servicios más solicitados, ocupación y cancelaciones.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Administrador**

## 5. Requisitos funcionales
- **RF-014-01** [HU-A10] Como administrador, quiero consultar reportes: reservas por periodo, servicios más solicitados, ocupación y cancelaciones, para tomar decisiones basadas en datos.
  - Un solo reporte "Resumen" con las cuatro secciones para un periodo elegido (DEC-086); el botón "Reportes" del menú del administrador (clave `reportes`) hoy es "próximamente".
  - Solo lectura en el módulo `consultas`; no maneja dinero (sin ingresos) (DEC-091).

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-014-01 | Rendimiento | La respuesta de la generación de reportes tarda como máximo 5 segundos bajo la carga de referencia RNF-05 | **5 s** (Modelo LLM (propuesta), 2026-11-14) |
| RNF-014-02 | Disponibilidad | El servicio que soporta la generación de reportes debe estar disponible al menos el 99% del tiempo (ventana mensual) | **99 %** (Modelo LLM (propuesta), 2026-11-14) |
| RNF-014-03 | Actualización | La información mostrada por la generación de reportes se actualiza como máximo cada 60 minutos | **60 minutos** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04 y RNF-05 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-04:** Solo el administrador configura datos del lavadero, servicios, tarifas, duración, horarios, capacidad, reglas de reserva y empleados.
- **BR-21:** Las listas largas (historial, agenda, reportes) se paginan para respetar el límite de 4096 caracteres de un mensaje de Telegram.

## 8. Flujos principales
- **HU-A10:** el administrador toca "Reportes" → el sistema ofrece el periodo: "Hoy", "Últimos 7 días", "Últimos 30 días", "Este mes" o "Rango de fechas" (escribe `dd/mm/aaaa dd/mm/aaaa`) → el sistema genera el Resumen con (1) reservas por periodo: total, desglose por estado y por día; (2) los 5 servicios más solicitados; (3) la ocupación en %; (4) las cancelaciones: total, % y por quién → muestra la página 1 (resumen) y, si el detalle por día es largo, botones anterior/siguiente (BR-21); "Actualizar" repite la consulta.

## 9. Flujos alternativos
- **HU-A10 (alternativo):** el periodo es inválido (fin anterior al inicio, fecha inexistente, texto, más de 366 días) → el sistema indica el motivo y solicita un rango de fechas correcto sin generar el reporte.
- **HU-A10 (alternativo 2):** el periodo no tiene reservas → el sistema muestra el Resumen con ceros y "Sin reservas en el periodo".
- **HU-A10 (alternativo 3):** el lavadero no tiene horario de atención en el periodo → la ocupación indica "sin horario de atención" (no divide por cero).
- **HU-A10 (excepción):** error al generar el reporte → el sistema informa el error y ofrece Reintentar.

## 10. Casos límite
- **HU-A10:** el periodo es inválido (AC-014-02, AC-014-04).
- **HU-A10:** error al generar el reporte (AC-014-16).
- Periodo sin reservas (AC-014-11) y sin horario (AC-014-09).
- Reservas en el borde del periodo, a las 00:00 y a las 23:59 de la zona del lavadero (AC-014-05).
- Lista larga que supera 4096 caracteres: se pagina (AC-014-01).
- Confirmación del equipo de los casos límite: **pendiente** (SUG-014-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-014-01** [HU-A10.CA-1] Dado el administrador solicita un reporte, cuando la lista es larga (detalle por día de un periodo de hasta 366 días), entonces se muestra paginada con `paginar_texto` y botones anterior/siguiente, y ningún mensaje supera 4096 caracteres.
- **AC-014-02** [HU-A10.CA-2] Dado el administrador indica un periodo cuyo fin es anterior al inicio, cuando solicita el reporte, entonces se pide corregir las fechas y no se genera nada.
- **AC-014-03** [HU-A10.CA-3] Dado el administrador solicita un reporte, cuando se genera, entonces incluye las cuatro secciones: reservas por periodo, servicios más solicitados, ocupación y cancelaciones.
- **AC-014-04** (nuevo) Dado un periodo con fecha inexistente (`31/02/2026`), con formato inválido o de más de 366 días, cuando se solicita, entonces se rechaza con el motivo y se pide el formato `dd/mm/aaaa dd/mm/aaaa`; un periodo de un solo día (`desde = hasta`) es válido.
- **AC-014-05** (nuevo, DEC-086) Dado un periodo `[desde, hasta]`, cuando se cuentan las reservas, entonces entran las de `inicio >= desde 00:00` e `inicio < (hasta + 1 día) 00:00` en la zona del lavadero: una reserva a las 00:00 del primer día y otra a las 23:30 del último entran; una a las 00:00 del día siguiente no.
- **AC-014-06** (nuevo, DEC-087) Dado reservas en varios estados, cuando se genera "Reservas por periodo", entonces muestra el total, el desglose por estado (confirmada, en atención, finalizada, cancelada) y el conteo por día, y la suma del desglose es igual al total.
- **AC-014-07** (nuevo, DEC-088) Dado "Servicios más solicitados", cuando se genera, entonces lista hasta 5 servicios por número de reservas no canceladas (confirmada, en atención o finalizada), de mayor a menor, empate por nombre ascendente, incluyendo servicios hoy inactivos; con menos de 5 muestra los que hay y sin reservas indica "Sin reservas".
- **AC-014-08** (nuevo, DEC-089) Dado 1 puesto, un día con horario 08:00-10:00 (4 franjas) y una reserva no cancelada de 60 minutos (2 franjas), cuando se genera la ocupación, entonces es 50,0 %; con 2 puestos es 25,0 %; la ocupación suma las `franjas` de reservas no canceladas y divide por las franjas disponibles del periodo (suma de `floor((cierre − apertura) / 30 min)` por tramo y día, por los puestos vigentes), con un decimal y sin tope de 100 %.
- **AC-014-09** (nuevo, DEC-089) Dado un periodo sin horario de atención (franjas disponibles = 0), cuando se genera la ocupación, entonces indica "sin horario de atención" sin error; las reservas canceladas nunca cuentan como ocupadas.
- **AC-014-10** (nuevo, DEC-090) Dado reservas canceladas en el periodo, cuando se genera "Cancelaciones", entonces muestra el total, el porcentaje sobre el total de reservas del periodo (un decimal; 0 si no hay reservas) y cuántas canceló el cliente y cuántas el negocio (administrador), según el rol del responsable de la fila `historial_estado` que las pasó a `cancelada`.
- **AC-014-11** (nuevo) Dado un periodo sin reservas, cuando se genera, entonces muestra las cuatro secciones con ceros y "Sin reservas en el periodo", sin error.
- **AC-014-12** (nuevo, BR-04) Dado un empleado o un cliente, cuando intenta generar un reporte (incluso con un callback `rp:*` conocido), entonces el backend lo deniega; "Reportes" solo aparece en el menú del administrador.
- **AC-014-13** (nuevo, P0-07) Dado reservas de otro lavadero, cuando se genera el reporte, entonces no se cuentan en ningún total, servicio, ocupación ni cancelación; tampoco sus servicios ni sus responsables.
- **AC-014-14** (nuevo, DEC-091) Dado el reporte generado, cuando después ocurre una cancelación y el administrador pulsa "Actualizar", entonces el nuevo resultado la incluye (lectura en vivo, sin caché, dentro de los 60 minutos de RNF-014-03).
- **AC-014-15** (nuevo, DEC-086) Dado los botones de periodo, cuando el administrador elige "Hoy", "Últimos 7 días", "Últimos 30 días" o "Este mes", entonces el periodo se calcula con la fecha local del lavadero (reloj inyectable): 7 días = hoy y los 6 anteriores; 30 días = hoy y los 29 anteriores; mes = del día 1 a hoy.
- **AC-014-16** (nuevo, excepciones) Dado un error técnico, cuando el administrador solicita el reporte, entonces recibe un mensaje claro con Reintentar y no se muestran datos parciales.
- **AC-014-17** (nuevo, P11-11) Dado cualquier pantalla de esta SPEC, cuando se muestra, entonces no contiene UUID y todo `callback_data` mide 64 bytes o menos (`rp:r:AAAAMMDD:AAAAMMDD:<pág>` ≈ 27); Cancelar sube un nivel (reporte → elegir periodo → menú principal) y la entrada de texto cancelada no genera nada.

## 12. Dependencias
**Construido (lectura del código, 2026-11-21):**

- Esquema: `reserva` (`estado`, `inicio`, `franjas`, `servicio_id`, `precio`) con `ix_reserva_lavadero_inicio`, `historial_estado` (`estado_nuevo`, `responsable_membresia_id`), `servicio`, `membresia` (`rol`).
- `configuracion`: horario por día (`HorarioDto`), `puestos`, zona horaria, vía `ConsultarConfiguracion`. `Clock`, `shared.paginacion.paginar_texto`.
- `consultas`: paquete vacío (módulo de lectura previsto). Telegram: menú del administrador con `reportes` pendiente; navegación de Cancelar.

**Falta (backend-dev):** casos de uso `GenerarReporte(ctx, desde, hasta)` en `consultas` (solo administrador, periodo validado, un conteo agregado por sección con índices existentes) y `ConsultasApi`; `consultas.infrastructure` con SQL de solo lectura sobre `reserva`, `historial_estado`, `servicio` y `membresia`, siempre filtrado por `lavadero_id` (lectura transversal aceptada para el módulo de lectura, P14-01); cálculo puro de franjas disponibles desde el horario. Sin migración.
**Falta (telegram-dev):** `handlers/reportes.py` (prefijo `rp:`), parseo de `dd/mm/aaaa dd/mm/aaaa`, formato del resumen y páginas, registro en `navegacion` y conectar `reportes` en `teclados.menu_por_rol`.

**Entre SPEC:**

- SPEC-003, SPEC-004 y SPEC-008 (reservas y cancelaciones que se cuentan; responsable del cambio a cancelada)
- SPEC-007 (reservas finalizadas y en atención)
- SPEC-009 y SPEC-012 (horario, puestos, zona horaria)
- SPEC-010 (nombres de servicios)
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
| DEC-013 | Las listas largas (historial, agenda, reportes) se paginan por el límite de 4096 caracteres de un mensaje de Telegram. | BR-21 |
| DEC-086 | Un solo reporte "Resumen" con cuatro secciones; el periodo se elige con botones (hoy, últimos 7 días, últimos 30 días, este mes) o se escribe `dd/mm/aaaa dd/mm/aaaa`; fechas locales inclusivas del lavadero, reservas contadas por su `inicio`, máximo 366 días, se admiten periodos futuros. (pendiente de aprobación del estudiante) | AC-014-02, AC-014-04, AC-014-05, AC-014-15 |
| DEC-087 | "Reservas por periodo" = total, desglose por estado y conteo por día (el detalle por día es la lista que se pagina). (pendiente de aprobación del estudiante) | AC-014-01, AC-014-06 |
| DEC-088 | "Servicios más solicitados" = top 5 por reservas no canceladas, empate por nombre ascendente, con el nombre actual del servicio e incluyendo los inactivos. (pendiente de aprobación del estudiante) | AC-014-07 |
| DEC-089 | Ocupación = franjas de reservas no canceladas del periodo ÷ (franjas del horario × puestos vigentes) × 100, con un decimal, sin tope de 100 % y usando el horario y los puestos actuales (no históricos); sin horario, "sin horario de atención". (pendiente de aprobación del estudiante) | AC-014-08, AC-014-09 |
| DEC-090 | Cancelaciones = total, % del total de reservas del periodo y desglose cliente / negocio según el rol del responsable de la fila de `historial_estado` que pasó la reserva a `cancelada`. (pendiente de aprobación del estudiante) | AC-014-10 |
| DEC-091 | `consultas` es un módulo de lectura: SQL de solo lectura filtrado por `lavadero_id`, en vivo y sin caché (cumple RNF-014-03), sin ingresos ni dinero; solo el administrador. (pendiente de aprobación del estudiante) | AC-014-12, AC-014-13, AC-014-14 |
| DEC-092 | Presentación: la página 1 es el resumen y las siguientes el detalle por día con `paginar_texto`; los botones llevan el periodo (`rp:r:AAAAMMDD:AAAAMMDD:<pág>`) para no depender del estado en memoria; "Actualizar" repite la consulta. (pendiente de aprobación del estudiante) | AC-014-01, AC-014-14, AC-014-17 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-014-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Reportes. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Lista larga (historial, agenda, reporte) que supera los 4096 caracteres de un mensaje de Telegram: se pagina (BR-21).
- **SUG-014-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Reportes. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: depende de las SPEC 003, 004, 008, 012, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-A10 | RF-014-01 | AC-014-01, AC-014-02, AC-014-03, AC-014-04, AC-014-05, AC-014-06, AC-014-07, AC-014-08, AC-014-09, AC-014-10, AC-014-11, AC-014-12, AC-014-13, AC-014-14, AC-014-15, AC-014-16, AC-014-17 | Consultar reportes: reservas por periodo, servicios más solicitados, ocupación y cancelaciones |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
| 0.2 | 2026-11-21 | Alineación previa a la implementación: AC-014-01..03 concretados (páginas, rango inválido, cuatro secciones); nuevos AC-014-04..17 (formato y límite del periodo, bordes, desglose, top 5, fórmula de ocupación, cancelaciones por responsable, periodo vacío, permisos, aislamiento, lectura en vivo, periodos rápidos, errores, UUID/callback/Cancelar); dependencias reales de §12; DEC-086..092; preguntas P14-01..05 | Pendiente (estudiante) |
