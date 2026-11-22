# Plan de implementación del MVP

Prioridad por valor y dependencias (el estudiante puede reordenar). Marcar `[x]` al cerrar con pruebas verdes.

## Fase 0 — Base
- [x] Entorno: `docker compose up -d`, `pip install -e backend[dev]`, migración inicial (Alembic) con el ER de `docs/ARQUITECTURA.md`.
- [x] `shared`: `Clock`, errores de dominio, contexto `lavadero_id`, paginación.
- [x] `backend/scripts/seed_lavadero.py`: lavadero + administrador inicial (BR-17, BR-19).

## Fase 1 — Identidad y configuración (bloquea todo lo demás)
- [x] SPEC-015 identificación y acceso por Telegram (`/start <lavadero_id>`, `/miid`)
- [x] SPEC-009 configuración del establecimiento (backend; falta interfaz Telegram y cierre QA)
- [x] SPEC-013 gestión de empleados (backend + interfaz Telegram; falta cierre QA)

## Fase 2 — Catálogo
- [x] SPEC-010 servicios (backend + interfaz Telegram + QA) · [x] SPEC-011 tipos de vehículo y tarifas (backend + interfaz Telegram + QA) · [~] SPEC-012 duración y puestos (backend listo en feat/lote-a; falta interfaz Telegram y QA e2e)
- [ ] SPEC-001 consulta de servicios y tarifas

## Fase 3 — Núcleo de reservas (el centro de la demo)
- [ ] SPEC-002 disponibilidad
- [x] SPEC-003 creación de reserva (+ prueba de concurrencia del último cupo + idempotencia) — backend + interfaz Telegram + QA e2e listos (rama feat/spec-003, 12/12 AC, 913 pruebas verdes)
- [ ] SPEC-004 modificación y cancelación

## Fase 4 — Operación
- [ ] SPEC-007 agenda y atención · SPEC-008 gestión por el negocio · SPEC-005 notificaciones

## Fase 5 — Consultas y cierre
- [~] SPEC-006 historial (backend listo en feat/lote-a; falta interfaz Telegram y QA e2e) · [ ] SPEC-014 reportes
- [ ] Manual corto de usuario, plan de pruebas, guion de demo, `docs/evidencia/uso-agentes.md` completo.

## Demo mínima si el tiempo aprieta
Fases 0–3 + recordatorio simple de SPEC-005. Documentar lo demás como "especificado, no implementado".
