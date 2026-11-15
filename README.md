# ReservaLavadero — proyecto de implementación con agentes

Contiene el contexto (SPEC, informe de arquitectura), tres agentes y seis skills para implementar el bot con Claude Code.

## Puesta en marcha
```bash
docker compose up -d
cp .env.example .env            # poner TELEGRAM_BOT_TOKEN (de @BotFather)
cd backend && python -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"
cd .. && claude                 # abre Claude Code en la raíz
```

## Cómo lanzar los agentes (dentro de Claude Code)
Una SPEC por vez, siguiendo `docs/PLAN-MVP.md`. Ejemplo para SPEC-015:
1. `Usa el agente backend-dev para implementar SPEC-015 (docs/specs/SPEC-015-*.md).`
2. `Usa el agente telegram-dev para la interfaz de SPEC-015 usando los casos de uso que dejó backend-dev.`
3. `Usa el agente qa-engineer para probar SPEC-015 y actualizar la matriz AC↔prueba.`
4. Revisas, corriges y completas la columna "Validación del estudiante" en `docs/evidencia/uso-agentes.md`.

Para avanzar más rápido en SPEC independientes puedes pedir backend-dev de dos SPEC en paralelo **solo si tocan módulos distintos** (p. ej. SPEC-010 y SPEC-013).

## Antes de empezar (pendientes del estudiante)
- Aprobar y congelar las SPEC, y confirmar ADR-001..008 (sobre todo ADR-008, el stack).
- Los archivos en `docs/` son copia de las versiones corregidas; si regeneras con el agente de especificaciones, reemplázalos.

## Estructura
`CLAUDE.md` contexto global · `.claude/agents/` backend-dev, telegram-dev, qa-engineer · `.claude/skills/` implementar-spec, modulo-hexagonal, reserva-concurrencia, handlers-telegram, matriz-trazabilidad-pruebas, evidencia-ia · `docs/` SPEC, arquitectura, plan, evidencia · `backend/` esqueleto modular.
