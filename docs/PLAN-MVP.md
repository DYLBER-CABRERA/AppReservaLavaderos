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
- [x] SPEC-010 servicios (backend + interfaz Telegram + QA) · [x] SPEC-011 tipos de vehículo y tarifas (backend + interfaz Telegram + QA) · [x] SPEC-012 duración y puestos (backend + interfaz Telegram + QA e2e; rama feat/lote-a, 12/12 AC, BUG-012-01 y BUG-012-02 cerrados)
- [x] SPEC-001 consulta de servicios y tarifas (interfaz Telegram + QA e2e; rama feat/lote-a, 14/14 AC)

## Fase 3 — Núcleo de reservas (el centro de la demo)
- [x] SPEC-002 disponibilidad (backend listo en rama feat/lote-c: 13/15 AC con prueba de backend; AC-002-13 y AC-002-15 son de Telegram; interfaz Telegram `dp:*` lista en feat/lote-c con pruebas unitarias de AC-002-13 y AC-002-15; QA e2e listo en feat/lote-c: 15/15 AC con prueba e2e, 31 pruebas e2e, sin defectos)
- [x] SPEC-003 creación de reserva (+ prueba de concurrencia del último cupo + idempotencia) — backend + interfaz Telegram + QA e2e listos (rama feat/spec-003, 12/12 AC, 913 pruebas verdes)
- [x] SPEC-004 modificación y cancelación (backend listo en rama feat/lote-b: 17/19 AC con prueba de backend, AC-004-18 es de Telegram y AC-004-19 queda pendiente de SPEC-005; interfaz Telegram lista en feat/lote-b salvo AC-004-19 (aviso de SPEC-005); QA e2e listo en feat/lote-b: 18/19 AC con prueba e2e de Telegram, AC-004-19 cerrado con las e2e de SPEC-005 en feat/lote-c (19/19); BUG-004-01 cerrado (baja); 82 pruebas e2e)

## Fase 4 — Operación
- [x] SPEC-007 agenda y atención (backend listo en rama feat/lote-b: 16/17 AC con prueba de backend, AC-007-17 cubierto por las pruebas de Telegram; interfaz Telegram lista en feat/lote-b; QA e2e listo: 17/17 AC con prueba e2e, 84 pruebas e2e; BUG-007-01 y BUG-007-02 cerrados (baja y media-baja))
- [x] SPEC-008 gestión por el negocio (backend listo en rama feat/lote-c: 18/18 AC con prueba de backend, de ellos AC-008-14, AC-008-16, AC-008-17 y AC-008-18 solo en su parte de backend; interfaz Telegram `ag:mod`/`ag:cx`/`ag:cok` y aviso al cliente listos en feat/lote-c con pruebas unitarias; QA e2e listo en feat/lote-c: 18/18 AC con prueba e2e, 45 pruebas e2e, sin defectos)
- [x] SPEC-005 notificaciones (backend listo en rama feat/lote-c: 17/17 AC con prueba de backend, AC-005-14, AC-005-15 y AC-005-16 solo en su parte de backend; en Telegram ya estan el adaptador `EnviadorTelegram`, el arranque del job en `post_init` (cierre en `post_stop`), los textos y las llamadas de los handlers, con pruebas unitarias de AC-004-19 y AC-008-17; QA e2e listo en feat/lote-c: 17/17 AC con prueba e2e y AC-004-19 cerrado, 29 pruebas e2e con el job real y un bot de Telegram falso, sin defectos)

## Fase 5 — Consultas y cierre
- [x] SPEC-006 historial (backend + interfaz Telegram + QA e2e; rama feat/lote-a, 14/14 AC, BUG-006-01 cerrado) · [x] SPEC-014 reportes (backend listo en rama feat/lote-c: 17/17 AC con prueba de backend, AC-014-01, AC-014-12, AC-014-16 y AC-014-17 solo en su parte de backend; `handlers/reportes.py` `rp:*` listo en feat/lote-c con pruebas unitarias; QA e2e listo en feat/lote-c: 17/17 AC con prueba e2e, 34 pruebas e2e, BUG-014-01 abierto (baja))
- [ ] Manual corto de usuario, plan de pruebas, guion de demo, `docs/evidencia/uso-agentes.md` completo.

## Demo mínima si el tiempo aprieta
Fases 0–3 + recordatorio simple de SPEC-005. Documentar lo demás como "especificado, no implementado".
