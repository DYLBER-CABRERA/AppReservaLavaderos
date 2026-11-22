# SPEC-001 — Consulta de servicios y tarifas

| Campo | Valor |
|-------|-------|
| Versión | 0.2 |
| Estado | Borrador v0.2, pendiente de aprobación del estudiante |
| Funcionalidad | Consulta de servicios y tarifas |
| Actores | Cliente |
| Generado | 2026-11-14 (automático); v0.2 alineada el 2026-11-21 |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al cliente consultar los servicios del lavadero con su precio y duración según el tipo de vehículo.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Consulta de servicios y tarifas: el cliente ve los servicios con su duración (que depende solo del servicio) y, al seleccionar el tipo de vehículo, el precio.

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Cliente**

## 5. Requisitos funcionales
- **RF-001-01** [HU-C01] Como cliente, quiero consultar el catálogo de servicios del lavadero con su descripción, para conocer las opciones de cuidado disponibles.
- **RF-001-02** [HU-C02] Como cliente, quiero ver la duración de un servicio y su precio según el tipo de vehículo, para evaluar el costo y tiempo del servicio.
  - Solo lectura: SPEC-001 reutiliza `ConsultarCatalogo` (servicios activos, tipos activos, `par`/`tarifa`) y no crea casos de uso nuevos (DEC-048). El botón "Ver servicios y tarifas" del menú del cliente (clave `tarifas`) hoy es "próximamente".

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-001-01 | Rendimiento | La respuesta de la consulta de servicios y tarifas tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-03:** Una reserva exige tipo de vehículo, servicio, fecha y franja; la tarifa se deriva del par servicio + tipo de vehículo y la duración del servicio. Desactivar un servicio o tipo de vehículo con reservas futuras no las cancela: se atienden normalmente y deja de ofrecerse para nuevas reservas (DEC-016).
- **BR-24:** Un par servicio + tipo de vehículo sin tarifa definida no se puede reservar.

## 8. Flujos principales
- **HU-C01:** el cliente toca "Ver servicios y tarifas" → el sistema muestra los servicios activos del lavadero (nombre y descripción), paginados de a 10, ordenados por nombre.
- **HU-C02:** el cliente toca un servicio → el sistema muestra su descripción, su duración y los tipos de vehículo activos como botones → el cliente toca un tipo → el sistema muestra la duración y el precio de ese par (ej.: "Lavado completo para Auto: 45 min, $15.000").

## 9. Flujos alternativos
- **HU-C01 (alternativo):** el lavadero no tiene servicios activos → el sistema informa "No hay servicios disponibles en este momento".
- **HU-C01 (excepción):** error de conexión con el backend → el sistema informa el fallo con un mensaje claro y un botón Reintentar.
- **HU-C02 (alternativo):** el par servicio + tipo no tiene tarifa → el sistema indica que el servicio no está disponible para ese tipo de vehículo y que no es posible reservarlo (BR-24); no muestra precio.
- **HU-C02 (alternativo 2):** el lavadero no tiene tipos de vehículo activos → el sistema informa "No hay tipos de vehículo disponibles en este momento".
- **HU-C02 (alternativo 3):** el servicio o el tipo se desactivó mientras el cliente navegaba → el sistema informa que ya no está disponible y vuelve a la lista (DEC-016).
- **HU-C02 (excepción):** error de comunicación con el backend → el sistema notifica el error y ofrece Reintentar.

## 10. Casos límite
- **HU-C01:** el lavadero no tiene servicios activos (AC-001-04).
- **HU-C01:** más de 10 servicios o texto que supera 4096 caracteres: se pagina (AC-001-05).
- **HU-C01:** error de conexión con el backend (AC-001-13).
- **HU-C02:** el par servicio y tipo de vehículo no tiene tarifa definida (AC-001-03).
- **HU-C02:** servicio o tipo desactivado entre pantallas (AC-001-08).
- **HU-C02:** error de comunicación con el backend (AC-001-13).
- Confirmación del equipo de los casos límite: **pendiente** (SUG-001-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-001-01** [HU-C01.CA-1] Dado el cliente solicita el catálogo, cuando el sistema procesa la petición, entonces se despliega la lista de servicios activos de SU lavadero con nombre y descripción (sin descripción, solo el nombre), ordenados por nombre.
- **AC-001-02** [HU-C02.CA-1] Dado el cliente selecciona un servicio activo y un tipo de vehículo activo con tarifa, cuando el sistema consulta el catálogo, entonces se muestra la duración del servicio (formato "45 min", "1 h", "1 h 30 min") y el precio vigente del par (formato "$15.000", COP).
- **AC-001-03** [HU-C02.CA-2] Dado el par servicio y tipo de vehículo no tiene tarifa, cuando el cliente lo consulta, entonces el sistema informa que el servicio no está disponible para ese tipo de vehículo y que no es posible realizar la reserva, y no muestra ningún precio.
- **AC-001-04** (nuevo) Dado el lavadero sin servicios activos, cuando el cliente pide el catálogo, entonces se informa "No hay servicios disponibles en este momento" y se ofrece volver al menú.
- **AC-001-05** (nuevo, BR-21) Dado más de 10 servicios activos, cuando el cliente pide el catálogo, entonces se muestran páginas de 10 con botones anterior/siguiente, y ningún mensaje supera 4096 caracteres.
- **AC-001-06** (nuevo, DEC-016) Dado servicios inactivos o tipos inactivos, cuando el cliente consulta, entonces no aparecen en la lista de servicios ni de tipos.
- **AC-001-07** (nuevo) Dado el lavadero sin tipos de vehículo activos, cuando el cliente abre un servicio, entonces se informa "No hay tipos de vehículo disponibles en este momento".
- **AC-001-08** (nuevo, DEC-016) Dado un servicio o tipo desactivado después de mostrarse, cuando el cliente toca ese botón, entonces se informa que ya no está disponible y se vuelve a la lista, sin error técnico.
- **AC-001-09** (nuevo, DEC-027) Dado la tarifa de un par editada en SPEC-011, cuando el cliente consulta de nuevo, entonces ve el precio vigente.
- **AC-001-10** (nuevo, BR-05, DEC-048) Dado un empleado o un administrador (o un callback `tf:*` enviado por ellos), cuando intenta usar esta consulta, entonces el backend lo deniega; sin perfil en el lavadero se pide el enlace de inicio (SPEC-015).
- **AC-001-11** (nuevo, P0-07) Dado un servicio o un tipo de otro lavadero (id manipulado), cuando el cliente lo consulta, entonces responde "no encontrado" sin revelar su existencia, y el catálogo solo lista datos del lavadero del cliente.
- **AC-001-12** (nuevo) Dado cualquier pantalla de esta SPEC, cuando se muestra, entonces el texto no contiene UUID y todo `callback_data` mide 64 bytes o menos (`tf:s:<id>` = 41; `tf:t:<id>` = 41).
- **AC-001-13** (nuevo, excepciones) Dado un error del backend, cuando el cliente consulta, entonces recibe un mensaje claro (sin trazas) con un botón Reintentar que repite la misma consulta.
- **AC-001-14** (nuevo, P11-11) Dado el cliente en cualquier pantalla de esta SPEC, cuando pulsa Cancelar, entonces sube un nivel (resultado → tipos del servicio → lista de servicios → menú del cliente) sin cambiar datos; sin estado en memoria muestra el menú principal de su rol.

## 12. Dependencias
**Construido (lectura del código, 2026-11-21):**

- `catalogo`: `ConsultarCatalogo` (`servicios_activos`, `servicio`, `tipos_activos`, `tipo_vehiculo`, `par`, `tarifa`; `TarifaParDto.precio is None` = sin tarifa). No autoriza por rol (P03-30): el handler llama antes a `Autorizacion.exigir(ctx, CLIENTE)`.
- `shared.paginacion` (`paginar`, `paginar_texto`) y `Pagina`.
- Telegram: navegación de Cancelar (`navegacion.registrar`, `pantalla`, `padre`; P11-11..13), `mensajes.MENU` con la clave `tarifas` pendiente, formato de precio de SPEC-011 (P11-08).

**Falta (telegram-dev):** `handlers/consulta_tarifas.py` (prefijo `tf:`), formato de duración, registrar `tf` en `navegacion` y conectar `tarifas` en `teclados.menu_por_rol`. **Falta (backend-dev):** nada obligatorio; opcional `servicios_con_tarifa(lavadero, tipo)` para evitar N+1 (P03-30), no necesario aquí porque el tipo se elige después del servicio.

**Entre SPEC:**

- SPEC-010 Catálogo de servicios (servicios y descripciones)
- SPEC-011 Tipos de vehículo y tarifas (tipos y precios)
- SPEC-012 Duración y capacidad (la duración mostrada)
- SPEC-015 Identificación y acceso por Telegram (rol cliente y lavadero)
- SPEC-003 Creación de reserva (comparte la regla de oferta del par, BR-24)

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
| DEC-008 | La **duración** depende solo del servicio; la **tarifa** depende del par servicio + tipo de vehículo. | BR-03 |
| DEC-016 | Desactivar un servicio o tipo de vehículo con reservas futuras **no las cancela**: se atienden normalmente y deja de ofrecerse para nuevas. Un par servicio + tipo **sin tarifa no se puede reservar**. | BR-03, BR-24 |
| DEC-048 | SPEC-001 es de solo lectura: reutiliza `ConsultarCatalogo` sin casos de uso nuevos y exige el rol cliente en el handler con `Autorizacion.exigir` (patrón P03-30); empleado y administrador quedan denegados. (pendiente de aprobación del estudiante) | AC-001-10 |
| DEC-049 | Formatos: precio "$15.000" (COP, entero, igual a P11-08) y duración "45 min" / "1 h" / "1 h 30 min"; los servicios se listan por nombre, 10 por página. (pendiente de aprobación del estudiante) | AC-001-01, AC-001-02, AC-001-05 |
| DEC-050 | Estados vacíos y de error: sin servicios activos, sin tipos activos y error de backend dan mensaje propio; el error ofrece Reintentar que repite la consulta. (pendiente de aprobación del estudiante) | AC-001-04, AC-001-07, AC-001-13 |
| DEC-051 | Navegación: callbacks `tf:*` con el servicio en memoria (tipo elegido = `tf:t:<tipo_id>`); si el estado se perdió se pide abrir de nuevo la consulta; sin atajo a reservar (el cliente usa "Reservar turno"). (pendiente de aprobación del estudiante) | AC-001-12, AC-001-14 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-001-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Consulta de servicios y tarifas. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Tipo de vehículo sin tarifa definida para el servicio elegido: el par no se puede reservar (BR-24).
- **SUG-001-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Consulta de servicios y tarifas. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: depende de las SPEC 010, 011, 012, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-C01 | RF-001-01 | AC-001-01, AC-001-04, AC-001-05, AC-001-06, AC-001-10, AC-001-11, AC-001-12, AC-001-13, AC-001-14 | Consultar el catálogo de servicios del lavadero con su descripción |
| HU-C02 | RF-001-02 | AC-001-02, AC-001-03, AC-001-07, AC-001-08, AC-001-09, AC-001-10, AC-001-11, AC-001-12, AC-001-13, AC-001-14 | Ver la duración de un servicio y su precio según el tipo de vehículo |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
| 0.2 | 2026-11-21 | Alineación previa a la implementación: AC-001-01..03 concretados (formatos, orden, sin precio sin tarifa); nuevos AC-001-04..14 (vacíos, paginación, inactivos, permisos, aislamiento, UUID/callback, errores, Cancelar); dependencias reales de §12; DEC-048..051; preguntas P01-01..03 | Pendiente (estudiante) |
