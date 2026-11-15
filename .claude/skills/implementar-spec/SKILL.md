---
name: implementar-spec
description: Flujo estándar para implementar una SPEC de ReservaLavadero de punta a punta con trazabilidad requisito→código→AC. Úsalo al empezar o cerrar cualquier SPEC.
---
# Implementar una SPEC

## Antes de escribir código
1. Abre `docs/specs/SPEC-0xx-*.md` y `docs/specs/00-contexto-y-decisiones.md`. Lista BR, RF, RNF y AC que aplican.
2. Busca el módulo en `docs/ARQUITECTURA.md` → "Componentes" y la matriz SPEC → módulo → ADR → pruebas.
3. Revisa §15 de la SPEC (SUG-*): si hay preguntas sin responder, usa el supuesto conservador y regístralo en `docs/PREGUNTAS.md`.
4. Crea rama `feat/spec-0xx`.

## Tabla de trazabilidad (obligatoria, en la descripción del PR o en `docs/evidencia/spec-0xx.md`)
| AC / BR | Caso de uso | Archivo | Prueba |
|---|---|---|---|

## Checklist de cierre
- [ ] Cada AC tiene caso de uso y prueba marcada `@pytest.mark.ac`
- [ ] Cada BR citada se valida en dominio o caso de uso (no solo en Telegram)
- [ ] `lavadero_id` en todo acceso a datos; autorización en el caso de uso
- [ ] `ruff` y `lint-imports` limpios; pruebas verdes
- [ ] Fila en `docs/evidencia/uso-agentes.md`
- [ ] `docs/PLAN-MVP.md` actualizado
