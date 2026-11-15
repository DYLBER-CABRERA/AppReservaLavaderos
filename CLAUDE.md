# ReservaLavadero — Contexto del proyecto (leer siempre)

Bot de Telegram para reservar turnos en lavaderos de vehículos. Proyecto final de Ingeniería de Software 3 (Universidad de Caldas), individual, con Spec-Driven Development.

## Fuentes de verdad (en este orden)
1. `docs/specs/SPEC-0xx-*.md` + `docs/specs/00-contexto-y-decisiones.md` (qué construir, BR-*, AC-*, RNF-*)
2. `docs/ARQUITECTURA.md` (cómo construirlo: módulos, ADR-001..008, ER, secuencias)
3. `docs/historias_usuario.txt` (22 historias: 9 cliente, 3 empleado, 10 administrador)
Si algo contradice a una SPEC, **gana la SPEC**; si falta algo, **no inventes**: anótalo en `docs/PREGUNTAS.md` y sigue con el supuesto más conservador.

## Arquitectura en una pantalla
Monolito modular + hexagonal ligera. Módulos: `identidad_acceso`, `configuracion`, `catalogo`, `reservas` (núcleo), `atencion`, `notificaciones`, `consultas`; más `interfaces/telegram`, `shared`, `bootstrap`.
Regla de dependencias: `interfaces/telegram → application → domain`; `infrastructure` implementa puertos de `application`. Un módulo usa a otro solo por su `application`. Verificar con `import-linter` (`backend/.importlinter`).
- PostgreSQL. Concurrencia: `SELECT … FOR UPDATE` sobre la fila del lavadero en transacción corta (ADR-002).
- Idempotencia: índice único `(lavadero_id, clave_idempotencia)` (ADR-007).
- Recordatorios: outbox `recordatorio` + job cada 30 s con `FOR UPDATE SKIP LOCKED` (ADR-003).
- Telegram por long polling en el MVP (ADR-005). Paginación de listas > 4096 caracteres (ADR-006).
- Reloj como puerto `Clock` (para probar 2 h, 30 d y cierre).
- Stack propuesto (ADR-008, confirmar): Python 3.12, python-telegram-bot, SQLAlchemy 2 + Alembic, pytest.

## Reglas de negocio que más se rompen
BR-11 Telegram es la única interfaz · BR-12 autoconfirmación si hay capacidad · BR-13 estados confirmada→en atención→finalizada; confirmada→cancelada · BR-16 franjas de 30 min, `ceil(duración/30)` consecutivas, válida si activas < puestos en CADA franja · BR-22 debe terminar al cierre o antes · BR-23 bajar puestos no cancela, advierte · BR-24 par servicio+tipo sin tarifa no se reserva · BR-17 todo lleva `lavadero_id`, sin super-admin · BR-19 cliente se asocia con `/start <lavadero_id>` · DEC-018 un rol por usuario por lavadero · DEC-019 admin modifica sin límite 2 h/30 d. Anticipación por defecto: reservar ≥2 h y ≤30 d; modificar/cancelar ≥2 h (inclusivo).

## Equipo de agentes (en `.claude/agents/`)
| Agente | Alcance | No toca |
|---|---|---|
| `backend-dev` | `backend/src/modules/**`, `shared`, `bootstrap`, `migrations` | `interfaces/telegram`, `tests/` de otros |
| `telegram-dev` (el "frontend") | `backend/src/interfaces/telegram/**` | dominio, SQL |
| `qa-engineer` | `backend/tests/**`, `docs/evidencia/**`, matriz AC↔prueba | código de producción (reporta bugs, no los arregla) |

Orden recomendado: ver `docs/PLAN-MVP.md`. Cada agente trabaja **una SPEC a la vez**, en una rama `feat/spec-0xx`, y termina con el checklist de su skill.

## Convenciones
- Python tipado, `ruff` limpio. Dominio puro: sin SQLAlchemy ni telegram. Dinero con `Decimal`. Fechas en `timestamptz`, zona del lavadero.
- Cada prueba lleva `@pytest.mark.ac("AC-003-01")`; cada AC de una SPEC aprobada debe tener ≥1 prueba.
- Commits: `feat(spec-003): …`. Nunca commitear tokens (`.env`).
- Evidencia de IA: al cerrar cada SPEC, el agente agrega una entrada en `docs/evidencia/uso-agentes.md` (agente, tarea, contexto, resultado, validación del estudiante).

## Integridad entre lavaderos (P0-07)
Las FK no son compuestas: cada caso de uso que reciba ids de servicio, tipo de vehículo,
membresía o reserva debe verificar que pertenecen al `lavadero_id` del contexto, y devolver
"no encontrado" si no. qa-engineer incluye en cada SPEC una prueba "otro lavadero": un usuario
de A no ve ni modifica datos de B.
## Valores de estado
`reserva.estado` se guarda como confirmada | en atencion | finalizada | cancelada. Definir un único
Enum en el dominio de `reservas`; ningún otro módulo escribe esas cadenas a mano.