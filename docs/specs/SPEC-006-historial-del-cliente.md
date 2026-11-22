# SPEC-006 — Historial del cliente

| Campo | Valor |
|-------|-------|
| Versión | 0.2 |
| Estado | Borrador v0.2, pendiente de aprobación del estudiante |
| Funcionalidad | Historial del cliente |
| Actores | Cliente |
| Generado | 2026-11-14 (automático); v0.2 alineada el 2026-11-21 |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al cliente consultar sus reservas y los servicios realizados.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Historial del cliente: el cliente consulta sus reservas y servicios realizados; las listas largas se paginan (BR-21).

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Cliente**

## 5. Requisitos funcionales
- **RF-006-01** [HU-C08] Como cliente, quiero consultar el historial de mis reservas y servicios realizados, para revisar mis servicios pasados.
  - El botón "Mis reservas" (clave `mis_reservas`, hoy "próximamente") abre un menú con **Próximas** y **Historial** (DEC-052). Próximas es la puerta de entrada de SPEC-004 (modificar y cancelar); Historial es de solo lectura.
  - Nuevos casos de uso en `reservas`: `ListarMisReservas` y `ObtenerMiReserva` (DEC-053, DEC-055). SPEC-004 reutiliza ambos.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-006-01 | Rendimiento | La respuesta de la consulta del historial tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-01:** Cada cliente solo puede ver, modificar y cancelar sus propias reservas y su propio historial.
- **BR-21:** Las listas largas (historial, agenda, reportes) se paginan para respetar el límite de 4096 caracteres de un mensaje de Telegram.

## 8. Flujos principales
- **HU-C08:** el cliente toca "Mis reservas" → el sistema muestra "Próximas" e "Historial" → el cliente toca "Historial" → el sistema muestra la primera página (5 reservas, la más reciente primero) con su fecha, servicio, tipo de vehículo, estado y precio, y botones anterior/siguiente y el filtro "Solo realizadas" → el cliente toca una reserva → el sistema muestra su detalle.
- **HU-C08 (Próximas):** el cliente toca "Próximas" → el sistema lista sus reservas confirmadas o en atención que aún no terminaron, de la más cercana a la más lejana → tocar una reserva abre el detalle (donde SPEC-004 ofrece modificar y cancelar).

## 9. Flujos alternativos
- **HU-C08 (alternativo):** el cliente no tiene reservas previas → el sistema informa "Aún no tienes reservas" (en Próximas: "No tienes reservas próximas").
- **HU-C08 (alternativo 2):** el filtro "Solo realizadas" no tiene resultados → el sistema informa "Aún no tienes servicios realizados".
- **HU-C08 (alternativo 3):** el id de una reserva es de otro cliente u otro lavadero → el sistema responde "no encontrado".
- **HU-C08 (excepción):** error al recuperar el historial → el sistema informa el error y ofrece Reintentar.

## 10. Casos límite
- **HU-C08:** el cliente no tiene reservas previas (AC-006-03).
- **HU-C08:** error al recuperar el historial (AC-006-13).
- Lista larga que supera 4096 caracteres: se pagina, 5 por página (AC-006-01, BR-21).
- Reserva con servicio o tipo desactivados después de reservar: se sigue mostrando con su nombre, precio y duración guardados (AC-006-11).
- Cliente con perfil en dos lavaderos: solo ve las reservas de la membresía del lavadero actual (DEC-018, AC-006-02).
- Confirmación del equipo de los casos límite: **pendiente** (SUG-006-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-006-01** [HU-C08.CA-1] Dado el cliente solicita su historial, cuando la lista es larga, entonces se muestra paginada de a 5 reservas con botones anterior/siguiente, ningún mensaje supera 4096 caracteres y pedir una página fuera de rango muestra la última.
- **AC-006-02** [HU-C08.CA-2] Dado el cliente solicita su historial, cuando el sistema lo consulta, entonces se muestran únicamente sus propias reservas (de su membresía en ese lavadero) y nunca las de otro cliente del mismo lavadero ni las de otro lavadero.
- **AC-006-03** (nuevo) Dado un cliente sin reservas, cuando pide el historial, entonces se informa "Aún no tienes reservas" y se ofrece volver.
- **AC-006-04** (nuevo, DEC-053) Dado el historial, cuando se muestra, entonces incluye reservas de todos los estados y las ordena por inicio descendente (la más reciente primero; empate por id), con fecha y hora en la zona del lavadero (`dd/mm/aaaa HH:MM`), servicio, tipo de vehículo, estado y precio.
- **AC-006-05** (nuevo, DEC-053) Dado el filtro "Solo realizadas", cuando el cliente lo activa, entonces solo se listan reservas `finalizada`; sin ellas se informa "Aún no tienes servicios realizados"; el botón "Ver todas" vuelve al historial completo.
- **AC-006-06** (nuevo, DEC-052) Dado "Próximas", cuando el cliente lo abre, entonces lista solo sus reservas `confirmada` o `en atención` cuyo `fin` es posterior a ahora, ordenadas por inicio ascendente; sin ellas informa "No tienes reservas próximas".
- **AC-006-07** (nuevo, DEC-055) Dado una reserva propia, cuando el cliente abre su detalle, entonces ve servicio, tipo de vehículo, fecha y hora de inicio y fin, duración, precio, estado y observaciones (si las hay), sin mostrar `historial_estado` ni UUID.
- **AC-006-08** (nuevo, P0-07, BR-01) Dado el id de una reserva de otro cliente o de otro lavadero (callback manipulado), cuando el cliente intenta ver el detalle, entonces responde "no encontrado" sin revelar su existencia.
- **AC-006-09** (nuevo, BR-05) Dado un empleado o un administrador, cuando intenta usar "Mis reservas" (incluso con un callback `mr:*` conocido), entonces el backend lo deniega; sin perfil en el lavadero se pide el enlace de inicio (SPEC-015).
- **AC-006-10** (nuevo, DEC-054) Dado los estados mostrados, cuando se imprimen, entonces se muestran como "Confirmada", "En atención", "Finalizada" y "Cancelada" derivados de `EstadoReserva` (sin cadenas de estado escritas a mano en la interfaz).
- **AC-006-11** (nuevo, DEC-034) Dado una reserva cuyo servicio o tipo se desactivó o cuyo precio o duración cambiaron después, cuando el cliente la consulta, entonces ve el precio y la duración guardados en la reserva y el nombre del servicio y del tipo.
- **AC-006-12** (nuevo) Dado cualquier pantalla de esta SPEC, cuando se muestra, entonces no contiene UUID y todo `callback_data` mide 64 bytes o menos (`mr:d:<id>` = 41; `mr:hist:r:12` = 12).
- **AC-006-13** (nuevo, excepciones) Dado un error del backend, cuando el cliente consulta, entonces recibe un mensaje claro (sin trazas) con Reintentar.
- **AC-006-14** (nuevo, P11-11) Dado cualquier pantalla de esta SPEC, cuando el cliente pulsa Cancelar, entonces sube un nivel (detalle → lista → menú "Mis reservas" → menú del cliente), sin cambiar datos.

## 12. Dependencias
**Construido (lectura del código, 2026-11-21):**

- `reservas`: tabla `reserva` con `ix_reserva_cliente` (`cliente_membresia_id`) y `ix_reserva_lavadero_inicio`; `EstadoReserva` y `ESTADOS_ACTIVOS`; `ReservaDto` (con nombres, zona, precio y `duracion_minutos`); `ReservaRepo` sin listado por cliente.
- `catalogo`: `ConsultarCatalogo.servicios_por_ids`, `tipo_vehiculo` (nombres de servicio y tipo, aunque estén inactivos).
- `identidad_acceso`: `Autorizacion.exigir(ctx, CLIENTE)` devuelve la membresía del cliente.
- `shared.paginacion`: `paginar` y `paginar_texto`. Telegram: menú del cliente con `mis_reservas` pendiente; navegación de Cancelar.

**Falta (backend-dev):** puerto `ReservaRepo.listar_por_cliente(lavadero, membresia, estados, solo_futuras, orden, offset, limit)` y `obtener(lavadero, reserva_id, bloquear)`; casos de uso `ListarMisReservas(ctx, vista, pagina, tamano=5)` y `ObtenerMiReserva(ctx, reserva_id)` (exigen rol cliente, filtran por membresía y lavadero); lectura por lote de tipos (`tipos_por_ids`) en `catalogo`; exponerlos en `ReservasApi`. Sin migración (los índices existen).
**Falta (telegram-dev):** `handlers/mis_reservas.py` (prefijo `mr:`), formato de fecha y etiquetas de estado, registrar `mr` en `navegacion` (padre: detalle → lista → `mr:menu` → principal) y conectar `mis_reservas` en `teclados.menu_por_rol`.

**Entre SPEC:**

- SPEC-003 Creación de reserva (las reservas que se listan)
- SPEC-004 Modificación y cancelación (acciones desde el detalle; comparte `ObtenerMiReserva`)
- SPEC-007 y SPEC-008 (cambian estados que aquí se ven)
- SPEC-015 Identificación y acceso por Telegram (membresía del cliente)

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
| DEC-052 | "Mis reservas" abre un menú con Próximas (reservas `confirmada` o `en atención` que aún no terminaron, por inicio ascendente; entrada de SPEC-004) e Historial (todas, de solo lectura). (pendiente de aprobación del estudiante) | AC-006-06, AC-006-09 |
| DEC-053 | El historial se ordena por inicio descendente, pagina de a 5 (paginación en SQL más `paginar_texto` como tope de 4096) y ofrece el filtro "Solo realizadas" (`finalizada`); "servicios realizados" = reservas finalizadas. (pendiente de aprobación del estudiante) | AC-006-01, AC-006-04, AC-006-05 |
| DEC-054 | Las fechas salen en la zona del lavadero con formato `dd/mm/aaaa HH:MM`; las etiquetas de estado se derivan de `EstadoReserva` (Confirmada, En atención, Finalizada, Cancelada). (pendiente de aprobación del estudiante) | AC-006-04, AC-006-10 |
| DEC-055 | `ObtenerMiReserva` exige rol cliente, la membresía dueña y el lavadero del contexto; devuelve los datos guardados en la reserva (precio y duración, DEC-034) y no expone `historial_estado` ni UUID al cliente; no hay filtro por fechas ni límite de antigüedad. (pendiente de aprobación del estudiante) | AC-006-07, AC-006-08, AC-006-11 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-006-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Historial del cliente. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Lista larga (historial, agenda, reporte) que supera los 4096 caracteres de un mensaje de Telegram: se pagina (BR-21).
- **SUG-006-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Historial del cliente. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: depende de las SPEC 003, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-C08 | RF-006-01 | AC-006-01, AC-006-02, AC-006-03, AC-006-04, AC-006-05, AC-006-06, AC-006-07, AC-006-08, AC-006-09, AC-006-10, AC-006-11, AC-006-12, AC-006-13, AC-006-14 | Consultar el historial de sus reservas y servicios realizados |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
| 0.2 | 2026-11-21 | Alineación previa a la implementación: AC-006-01 y AC-006-02 concretados (5 por página, solo propias); nuevos AC-006-03..14 (vacío, orden, filtro, próximas, detalle, aislamiento, permisos, snapshot, UUID/callback, errores, Cancelar); dependencias reales de §12; DEC-052..055; preguntas P06-01..04 | Pendiente (estudiante) |
