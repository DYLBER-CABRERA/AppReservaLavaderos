# Preguntas abiertas / supuestos tomados por los agentes

## Fase 0 (backend-dev)
- **P0-01 .env.example**: apuntaba al puerto 5432; `docker-compose.yml` publica 5433. Se corrigio a 5433 (supuesto: se usa el compose).
- **P0-02 Check de `reserva.estado`**: el ER no fija la grafia; se uso `'en atencion'` (sin tilde) en BD (`confirmada`, `en atencion`, `finalizada`, `cancelada`). El dominio de `reservas` debe mapear a ese valor.
- **P0-03 Valores de `recordatorio.tipo` y `recordatorio.estado`**: el ER no los enumera; sin CHECK en BD hasta SPEC-005 (estados previstos: pendiente, enviado, fallido, anulado).
- **P0-04 Defaults de `lavadero`**: puestos=1, anticipacion 2 h / 30 d, limite de cambio 2 h, avisos 24 h y 1 h (BR-14, BR-15); zona horaria por defecto America/Bogota (supuesto; SPEC-009 puede cambiarlo).
- **P0-05 `horario_atencion`**: sin unicidad (lavadero, dia) por si SPEC-009 admite varios tramos por dia; solo CHECK `apertura < cierre` y dia 0-6 (0 = lunes, supuesto).
- **P0-06 `historial_estado.responsable_membresia_id`** NOT NULL (BR-07); `estado_anterior` nullable (alta de la reserva).
- **P0-07 Integridad de lavadero entre tablas**: las FK no son compuestas con `lavadero_id`; los casos de uso deben garantizar que servicio/tipo/membresia pertenezcan al mismo lavadero (BR-17).
- **P0-08 `precio > 0` tambien en `reserva`** (copia de la tarifa, que ya exige > 0).
