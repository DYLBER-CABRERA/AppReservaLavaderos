# QA SPEC-013 Gestion de empleados

Rama `feat/spec-013`. PostgreSQL 16 real (docker compose, puerto 5433). Corrida completa (`cd backend && .venv/Scripts/python.exe -m pytest -q`): **299 pasadas, 1 xfail (BUG-009-01, previo), 0 falladas, 0 omitidas**. `ruff check .` limpio; `lint-imports`: 2 contratos kept, 0 broken.

## Pruebas anadidas por QA
- `backend/tests/e2e/test_spec013_e2e.py` (25 casos con parametrizacion): handler real de Empleados con Update falso, casos de uso reales y PostgreSQL real. Cubre AC-013-01 (vincular sin perfil, sin nombre, cliente a empleado con reserva previa, admin no vinculable, listado de 25 empleados en 3 paginas), AC-013-02 (confirmacion, cancelar, idempotencia, reactivacion, acceso perdido en la siguiente peticion con sesion en cache), AC-013-03 (ya vinculado sin duplicar, IDs invalidos con reintento), AC-013-04 (`/miid` por handler y flujo completo), roles equivocados y "otro lavadero" (P0-07).
- `backend/tests/integration/test_rendimiento_spec013.py`: RNF-013-01 con la carga RNF-05.

## Verificacion de que las pruebas detectan fallos (mutacion por monkeypatch, sin tocar `src/`)
| Mutacion | Pruebas rojas |
|---|---|
| `DesactivarEmpleado` no cambia el estado | 5 (E) |
| `ListarEmpleados` con 20 por pagina | 1 (E) |
| `Autorizacion.exigir` sin chequeo de rol | 3 (E) |

## Rendimiento (RNF-013-01, umbral 1.5 s)
50 hilos, 1 000 reservas, engine de produccion, 300 operaciones por corrida. Peor operacion en 3 corridas: 0.948 s, 0.889 s, 0.840 s (listados). Pasa en las 5+ corridas ejecutadas; margen estrecho.

## Huecos
Ver "Deuda de pruebas" en `matriz-AC-pruebas.md` y OBS-10..12 en `bugs.md`.
