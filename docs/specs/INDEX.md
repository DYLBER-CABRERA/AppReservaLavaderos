# Índice de SPEC de ReservaLavadero

> Contexto, decisiones, reglas y RNF transversales: [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

| SPEC | Funcionalidad | Actores | Prioridad | Historias | Depende de (SPEC) |
|------|---------------|---------|-----------|-----------|-------------------|
| [001](SPEC-001-consulta-de-servicios-y-tarifas.md) | Consulta de servicios y tarifas | Cliente | Imprescindible | HU-C01, HU-C02 | 010, 011, 012, 015 |
| [002](SPEC-002-consulta-de-disponibilidad.md) | Consulta de disponibilidad | Cliente | Imprescindible | HU-C03 | 009, 010, 012, 015 |
| [003](SPEC-003-creacion-de-reserva.md) | Creación de reserva | Cliente | Imprescindible | HU-C04 | 002, 009, 010, 011, 012, 015 |
| [004](SPEC-004-modificacion-y-cancelacion.md) | Modificación y cancelación de reservas | Cliente | Imprescindible | HU-C05, HU-C06 | 002, 003, 009, 015 |
| [005](SPEC-005-notificaciones.md) | Notificaciones | Cliente | Deseable | HU-C07 | 003, 004, 008, 009, 015 |
| [006](SPEC-006-historial-del-cliente.md) | Historial del cliente | Cliente | Deseable | HU-C08 | 003, 015 |
| [007](SPEC-007-agenda-y-atencion-del-servicio.md) | Agenda y atención del servicio | Empleado | Imprescindible | HU-E01, HU-E02, HU-E03 | 003, 013, 015 |
| [008](SPEC-008-gestion-de-reservas-por-el-negocio.md) | Gestión de reservas por el negocio | Administrador | Deseable | HU-A08 | 002, 003, 004, 009, 015 |
| [009](SPEC-009-configuracion-del-establecimiento.md) | Configuración del establecimiento | Administrador | Imprescindible | HU-A01, HU-A07 | 015 |
| [010](SPEC-010-catalogo-de-servicios.md) | Catálogo de servicios | Administrador | Imprescindible | HU-A02 | 015 |
| [011](SPEC-011-tipos-de-vehiculo-y-tarifas.md) | Tipos de vehículo y tarifas | Administrador | Imprescindible | HU-A03, HU-A04 | 010, 015 |
| [012](SPEC-012-duracion-y-capacidad.md) | Duración y capacidad | Administrador | Imprescindible | HU-A05, HU-A06 | 009, 010, 015 |
| [013](SPEC-013-gestion-de-empleados.md) | Gestión de empleados | Administrador | Imprescindible | HU-A09 | 015 |
| [014](SPEC-014-reportes.md) | Reportes | Administrador | Opcional | HU-A10 | 003, 004, 008, 012, 015 |
| [015](SPEC-015-identificacion-y-acceso-telegram.md) | Identificación y acceso por Telegram | Cliente, Empleado, Administrador | Imprescindible | HU-C09 | — |
