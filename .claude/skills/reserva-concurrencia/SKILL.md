---
name: reserva-concurrencia
description: Patrón e pruebas para crear, modificar y cancelar reservas sin sobrecupo ni duplicados (ADR-002, ADR-007, BR-10, BR-16, BR-22). Úsalo en SPEC-002/003/004/008 y al escribir pruebas de concurrencia.
---
# Reserva sin sobrecupo

## Algoritmo (dentro de UNA transacción corta)
1. `SELECT … FROM lavadero WHERE id=:id FOR UPDATE` (serializa por lavadero; sin SERIALIZABLE).
2. Idempotencia: si existe reserva con `(lavadero_id, clave_idempotencia)`, devolverla sin crear otra.
3. Validar: horario y cierre (BR-22), ventana 2 h–30 d vía `Clock` (BR-14), tarifa del par servicio+tipo (BR-24), servicio/tipo activos.
4. `franjas = ceil(duracion_min / 30)`. Para cada franja contar reservas activas (`confirmada`, `en atención`) solapadas; válida solo si **cada** conteo < `puestos` (BR-16).
5. Insertar reserva (estado `confirmada`, BR-12) + `historial_estado` + `recordatorio` (24 h y 1 h) en la misma transacción. Commit. Si algo falla: rollback.
- Modificar/cancelar: mismo bloqueo; al modificar, la reserva original se excluye del conteo; reprogramar/anular recordatorios en la misma transacción. Si no hay cupo, la original se conserva intacta.
- La ocupación NO se guarda: se calcula.

## Pruebas obligatorias (PostgreSQL real)
- N hilos piden el último cupo de la misma franja → exactamente 1 éxito, N−1 rechazos limpios.
- Mismo `clave_idempotencia` enviada 2+ veces en paralelo → 1 sola reserva.
- Servicio de 2 franjas con la segunda franja llena → rechazado.
- Termina exactamente al cierre → válido; 1 franja después → rechazado.
- Exactamente 2 h de anticipación → permitido; 1 min menos → rechazado (reloj falso).
- Bajar `puestos` con reservas existentes → no cancela, advierte (BR-23).
