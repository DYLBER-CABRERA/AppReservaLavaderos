# Plan de pruebas de ReservaLavadero

> **Generado por IA (Claude, 2026-12-01) a partir de la evidencia existente; pendiente de revisión del estudiante.**
> Todas las cifras vienen de [`matriz-AC-pruebas.md`](../evidencia/matriz-AC-pruebas.md),
> [`junit.xml`](../evidencia/junit.xml), [`bugs.md`](../evidencia/bugs.md) y
> [`uso-agentes.md`](../evidencia/uso-agentes.md); para este documento **no se ejecutó** la suite de pytest.

## 1. Objetivo y alcance

Verificar que el bot cumple los criterios de aceptación (AC) de las 15 SPEC de [`docs/specs/`](../specs/INDEX.md),
las reglas de negocio de [`00-contexto-y-decisiones.md`](../specs/00-contexto-y-decisiones.md) (en especial BR-10,
BR-13, BR-16, BR-17, BR-22 y BR-23) y los RNF medibles (rendimiento con la carga RNF-05 e integridad bajo
concurrencia RNF-02), con evidencia trazable AC ↔ prueba.

Fuera de alcance: la API real de Telegram en pruebas automáticas (se simula), la disponibilidad RNF-06 (99,5 %) y el
cifrado en tránsito RNF-01 (lo da Telegram/HTTPS), que no se miden con pruebas.

## 2. Estrategia

- **Trazabilidad por marca.** Cada prueba lleva `@pytest.mark.ac("AC-0xx-yy")` (o `RNF-…`, `BR-…`, `BUG-…`,
  `RF-015-01`); la matriz se arma con esas marcas (skill `matriz-trazabilidad-pruebas`). Un AC cuenta como
  cubierto solo si una prueba verifica su comportamiento específico.
- **Pirámide con base de dominio puro.** Las reglas (franjas, ventana, transiciones, plan de recordatorios,
  reportes) se prueban sin base de datos con el reloj `RelojFalso` (`backend/src/shared/clock.py`).
- **Base de datos real.** Integración, concurrencia, rendimiento y e2e corren contra PostgreSQL 16 real (no
  dobles), porque los riesgos principales (sobrecupo, idempotencia, bloqueos) dependen del motor.
- **E2e por la interfaz.** Por cada AC hay al menos una prueba e2e que entra por los handlers reales de Telegram,
  usa los casos de uso reales y PostgreSQL real, con un arnés que imita el despacho de python-telegram-bot.
- **Prueba "otro lavadero" en cada SPEC** (P0-07): un usuario de un lavadero no ve ni modifica datos de otro.
- **Verificación por mutación** manual en una copia del repositorio para comprobar que las pruebas detectan
  cambios reales en el código.
- **Defectos con prueba.** Cada BUG abierto tiene una prueba que afirma el comportamiento actual; al corregirlo se
  invierte la aserción.

## 3. Niveles de prueba

Conteos tomados de `junit.xml` (corrida del 2026-11-27, 2382 casos) agrupando por el paquete de `classname`.

| Nivel | Carpeta | Casos en `junit.xml` | Qué cubre | Base de datos |
|---|---|---|---|---|
| Unitarias | `backend/tests/unit/` | 1234 | Dominio y casos de uso con repositorios en memoria; handlers de Telegram con `Update` simulado y casos de uso falsos (`test_telegram_*.py`); pruebas de presentación con marca `interfaz` (`test_telegram_ui_emojis.py`). | No |
| Integración con BD | `backend/tests/integration/` | 345 (incluye 11 de rendimiento) | Adaptadores SQL y casos de uso contra PostgreSQL: unicidades, checks, aislamiento por lavadero, migraciones y seed (`test_esquema_y_seed.py`). | Sí |
| Rendimiento (RNF-05) | `backend/tests/integration/test_rendimiento_spec0xx.py` | 11 (003, 006, 009 ×2, 010, 011, 012, 013, 015 ×3) | Peor operación con 50 usuarios concurrentes por lavadero y 1 000 reservas en la base, con el engine de producción; umbral de la SPEC (≤ 1 s en SPEC-015, ≤ 1,5 s en las demás medidas). | Sí |
| Concurrencia (RNF-02) | `backend/tests/concurrency/` | 20 | Hilos reales contra PostgreSQL: último cupo y doble envío (`test_reservas_concurrencia.py`, 6), modificar contra cancelar (`test_cambios_concurrencia.py`, 3), gestión del administrador (3), agenda (2), configuración (2), puestos (2) y reclamo de avisos con `SKIP LOCKED` (2). Marca `concurrency`. | Sí |
| E2e Telegram con arnés | `backend/tests/e2e/` | 783 | Handlers reales registrados en el mismo orden que `app.py`, casos de uso reales y PostgreSQL real. Arneses: `tests/helpers_telegram.py`, `tests/lote_a_helpers.py` (`Bot`), `tests/lote_b_helpers.py` (`BotB`), `tests/lote_c_helpers.py` (`BotC`, con `NotificacionesApi` y `ConsultasApi` reales). En SPEC-005 el job real procesa la outbox con un bot de Telegram falso que lanza `Forbidden`, `TimedOut` y `NetworkError`. | Sí |
| Mutación | copia del repositorio en un directorio temporal | — | Mutaciones manuales del código, ejecutando las pruebas de la SPEC afectada (ver §7). | Sí |
| Manual en Telegram | cliente de Telegram real | — | Flujos completos con el bot real (ver §9). | Sí |

Casos e2e por archivo en `junit.xml`: SPEC-001 57, 002 31, 003 41, 004 82, 005 29, 006 44, 007 84, 008 45, 009 12,
010 67, 011 115, 012 102, 013 25, 014 34, 015 8 y `test_ui_emojis_e2e.py` 7.

## 4. Herramientas

| Herramienta | Uso |
|---|---|
| `pytest` + `pytest-asyncio` | Ejecución; `asyncio_default_fixture_loop_scope = "function"` (`backend/pyproject.toml`). |
| Marca `ac(id)` y `--junitxml` | Trazabilidad y evidencia (`docs/evidencia/junit.xml`). |
| `RelojFalso` | Límites de 2 h, 30 días, cierre, recordatorios y tick de 30 s sin depender de la hora real. |
| Arneses e2e (`Bot`, `BotB`, `BotC`) | Despacho de updates simulados a los handlers reales. |
| `ruff` | Estilo y errores (`ruff check .`). |
| `import-linter` | Contratos de dependencias (`lint-imports`, `backend/.importlinter`). |
| `threading` / pool dedicado | Pruebas de concurrencia y de rendimiento con 50 usuarios. |
| `pytest-cov`, `testcontainers` | Están en las dependencias de desarrollo; no hay evidencia de su uso en `docs/evidencia` ni en las pruebas. |

## 5. Entorno

- Windows con Git Bash; Python 3.12.5 en `backend/.venv`; python-telegram-bot 22.8; SQLAlchemy 2.1.8; Alembic 1.20.1.
- PostgreSQL 16 en Docker (`docker-compose.yml`, puerto 5433), migrado con `alembic upgrade head`.
- Las pruebas leen `DATABASE_URL` del `.env` y usan esa misma base (con `127.0.0.1` en lugar de `localhost`); el
  sondeo de conexión se hace una vez por sesión (`backend/tests/conftest.py`) y, si falla, **omite** todas las
  pruebas que necesitan base de datos.
- Las pruebas de SPEC-005 usan un reloj en 2001 para no reclamar filas reales de la base de desarrollo
  ([`MEJORAS-PENDIENTES.md`](../MEJORAS-PENDIENTES.md)); conviene una base de pruebas separada.
- Comando de la corrida de evidencia (desde `backend/`): `pytest -q --junitxml=../docs/evidencia/junit.xml`, una sola
  corrida a la vez.

## 6. Criterios de entrada y salida

**Entrada (para empezar a probar una SPEC):**

- SPEC en borrador con AC numerados y DEC registradas (las SPEC están en borrador pendiente de aprobación: ver
  [`CHECKLIST-APROBACION.md`](../decisiones/CHECKLIST-APROBACION.md)).
- Código de backend e interfaz de la SPEC en su rama, con `ruff` y `lint-imports` limpios.
- PostgreSQL arriba y migrado a la cabeza (`0002`).

**Salida (para cerrar una SPEC o la entrega):**

- Cada AC de la SPEC con al menos una prueba e2e y una de backend en Verde, y su fila en la matriz.
- Corrida completa con **0 falladas, 0 omitidas, 0 errores y sin xfail**; una corrida con omitidas no es válida.
- `ruff check .` limpio y `lint-imports` con todos los contratos *kept*.
- Prueba "otro lavadero" presente.
- Defectos abiertos registrados en `bugs.md` con severidad, pasos y una prueba que fija el comportamiento actual.
- Entrada en `uso-agentes.md` con la columna de validación del estudiante.

## 7. Resultados (tomados de `docs/evidencia`)

### 7.1 Última corrida completa

| Dato | Valor | Fuente |
|---|---|---|
| Fecha y rama | 2026-11-27, `feat/ui-emojis` (integrada en `master`) | `junit.xml` (`timestamp`), matriz |
| Casos | 2382 | `junit.xml` (`tests="2382"`) |
| Falladas / errores / omitidas | 0 / 0 / 0 | `junit.xml` |
| Duración | 451,587 s | `junit.xml` |
| Pruebas de presentación sin AC (marca `interfaz`) | 55 | matriz (encabezado) |
| `ruff` / `lint-imports` | limpio / 2 contratos *kept*, 0 *broken* | matriz; repetido el 2026-12-01 para este documento |

Corridas anteriores registradas en la matriz: lote C 2327 pasadas en 495 s; lote B 1786 (1802 tras corregir 3 bugs);
lote A 1354; SPEC-003 913.

### 7.2 Cobertura de AC

| SPEC | AC cubiertos / total | Notas de la matriz |
|---|---|---|
| 001 | 14 / 14 | RNF-001-01 sin prueba de rendimiento |
| 002 | 15 / 15 | 31 e2e, sin defectos |
| 003 | 12 / 12 | + RNF-003-01 y RNF-02 |
| 004 | 19 / 19 | BUG-004-01 cerrado |
| 005 | 17 / 17 | 29 e2e con el job real |
| 006 | 14 / 14 | + RNF-006-01; BUG-006-01 cerrado |
| 007 | 17 / 17 | BUG-007-01 y BUG-007-02 cerrados |
| 008 | 18 / 18 | 45 e2e, sin defectos |
| 009 | 4 / 4 | + RNF-009-01 (carga y estrés de 10 escritores) |
| 010 | 6 / 6 | + RNF-010-01 |
| 011 | 12 / 12 | + RNF-011-01 tras BUG-011-01 |
| 012 | 12 / 12 | + RNF-012-01; BUG-012-01 y BUG-012-02 cerrados |
| 013 | 4 / 4 | + RNF-013-01 |
| 014 | 17 / 17 | BUG-014-01 abierto (baja) |
| 015 | 5 / 5 | + RNF-015-01 |
| **Total** | **186 / 186 (100 %)** | 0 pruebas rojas |

### 7.3 Defectos

Según [`bugs.md`](../evidencia/bugs.md): 9 BUG registrados, 8 cerrados (BUG-004-01, BUG-006-01, BUG-007-01,
BUG-007-02, BUG-011-01, BUG-012-01, BUG-012-02 y BUG-009-01, este último por decisión del estudiante con el perfil
de estrés reducido, P13-16) y **1 abierto: BUG-014-01** (AC-014-10, severidad baja). Las observaciones abiertas o aceptadas
que requieren decisión están en [`CHECKLIST-APROBACION.md`](../decisiones/CHECKLIST-APROBACION.md) §3.

### 7.4 Mutación

| Lote | Mutaciones | Resultado | Fuente |
|---|---|---|---|
| SPEC-009 | 4 | 4 detectadas | `uso-agentes.md` (cierre QA de SPEC-009) |
| Lote A (SPEC-012, 001, 006) | 21 | 21 detectadas por al menos una e2e | matriz, OBS-31 |
| Lote B (SPEC-004, 007) | 45 | 43 detectadas, 2 sobrevivientes equivalentes | matriz, OBS-37 |
| Lote C (SPEC-008, 005, 014, 002) | 62 | 48 detectadas de entrada, 6 que sobrevivían mueren con pruebas nuevas (una reveló BUG-014-01), 8 equivalentes | matriz, OBS-48 |

### 7.5 Rendimiento medido (RNF-05)

Valores que registra `bugs.md` (peor operación; el umbral de estas SPEC es 1,5 s):

| SPEC | Peor operación medida | Fuente |
|---|---|---|
| 013 | 0,84-0,95 s (luego 0,89-1,21 s en la suite completa) | OBS-11, OBS-21 |
| 010 | 0,39-0,57 s sola; 0,68-0,85 s en la suite (luego 0,79-1,06 s) | OBS-15, OBS-21 |
| 012 | `ConsultarSobrecupo` 0,82-1,07 s | OBS-30 |

Las mediciones son en proceso, sin la latencia de la red de Telegram.

## 8. Deuda de pruebas

Tomada de la sección "Deuda de pruebas" de la matriz y de [`MEJORAS-PENDIENTES.md`](../MEJORAS-PENDIENTES.md):

1. **Telegram simulado.** Todas las pruebas de interfaz usan `Update` simulados y arneses que imitan el despacho de
   python-telegram-bot, no una `Application` real ni la API de Telegram; el job de avisos se prueba con un bot falso.
2. **RNF sin prueba de rendimiento con la carga RNF-05:** RNF-001-01, RNF-002-01, RNF-004-01, RNF-007-01, RNF-007-03,
   RNF-008-01, RNF-014-01 (5 s) y RNF-005-03 (1 minuto, verificado solo con el reloj falso y el tick de 30 s).
3. **Carrera `ConfigurarPuestos` vs `ConfirmarReserva`** sin e2e (P12-02, OBS-28, OBS-36).
4. **AC-005-07 / AC-005-13 "reserva inexistente":** la FK lo impide en la base real; solo lo cubren integración y
   dominio (OBS-52).
5. **Zonas horarias:** probadas Bogotá y Ciudad de México (UTC-5 y UTC-6); ninguna al este de UTC.
6. **Concurrencia e2e** con 2 a 32 hilos; el doble toque simultáneo usa `user_data` compartido o uno por hilo (en
   Telegram real un chat serializa sus updates).
7. **Límite de 4096 caracteres** medido con `len()` en las comprobaciones transversales de los arneses, no en
   unidades UTF-16 como Telegram (las pruebas `interfaz` sí miden UTF-16).
8. **Intermitencias:** ERROR intermitente en el setup de `test_rendimiento_spec013` y fallos aislados de
   rendimiento de SPEC-011 y SPEC-013 en corridas lentas (pasan aisladas); sin investigar.
9. **Sin prueba propia:** nombres de servicio repetidos (P10-02), actualización del nombre marcador de un empleado
   (P13-10, no existe el caso de uso), cambio de zona horaria o de reglas con reservas existentes (P09-08/09).
10. **Base de pruebas compartida:** las pruebas escriben en la base de `DATABASE_URL` (la de desarrollo acumula
    lavaderos de prueba).
11. **Sin medición de cobertura de líneas** registrada en `docs/evidencia`.

## 9. Pruebas manuales en Telegram

`bugs.md` registra "prueba manual del estudiante" al revalidar BUG-012-01, BUG-012-02, BUG-006-01, BUG-004-01,
BUG-007-01 y BUG-007-02; no hay un registro detallado de otras pruebas manuales en `docs/evidencia`. La lista
siguiente es el guion propuesto para la demo; las columnas de resultado quedan **vacías** para que el estudiante
las complete al ejecutarlas.

Preparación: base migrada, lavadero creado con `scripts/seed_lavadero.py`, bot arrancado con
`python -m src.bootstrap`, una segunda cuenta de Telegram (o `DEMO_MODE=true` y `/demo_rol`).

| # | Rol | Paso | Resultado esperado | SPEC / AC | Resultado obtenido | Fecha |
|---|---|---|---|---|---|---|
| M01 | Sin perfil | `/miid` | El bot muestra el ID de Telegram. | 013 / AC-013-04 | | |
| M02 | Nuevo | Abrir `/start <lavadero_id>` y escribir el nombre | Queda registrado como cliente y ve el menú de cliente. | 015 / AC-015-01 | | |
| M03 | Nuevo | `/start` con un id que no existe | Pide el enlace correcto y no crea nada. | 015 / AC-015-02 | | |
| M04 | Administrador | Configurar datos, horario (un día con dos tramos) y reglas | Se guarda; cierre ≤ apertura se rechaza. | 009 / AC-009-01..04 | | |
| M05 | Administrador | Crear un servicio de 45 min, un tipo y su tarifa | Aparecen en los listados; el cliente los ve con precio y duración. | 010, 011, 001 | | |
| M06 | Administrador | Puestos = 1 | Se guarda; si hay sobrecupo se advierte sin cancelar. | 012 / AC-012-03..06 | | |
| M07 | Cliente | Ver disponibilidad del servicio | Muestra días y horas libres dentro de la ventana 2 h-30 d. | 002 | | |
| M08 | Cliente | Reservar y tocar "Confirmar" dos veces | Una sola reserva; el segundo toque dice "ya estaba registrada". | 003 / AC-003-02 | | |
| M09 | Cliente (otra cuenta) | Intentar la misma franja con 1 puesto | "Ese horario ya no está disponible" con alternativas. | 003 / AC-003-06 | | |
| M10 | Cliente | Esperar el primer tick (≤ 1 min) | Llega el aviso de confirmación. | 005 / AC-005-01 | | |
| M11 | Cliente | Modificar la fecha con ≥ 2 h de antelación | Cambia la fecha y llega el aviso de cambio. | 004, 005 | | |
| M12 | Cliente | Cancelar una reserva | Queda cancelada, se libera el cupo y llega el aviso. | 004, 005 | | |
| M13 | Cliente | Mis reservas → Historial | Lista paginada, fechas en la zona del lavadero. | 006 | | |
| M14 | Administrador | Empleados → Vincular por ID | El usuario pasa a empleado conservando su historial. | 013 / AC-013-01 | | |
| M15 | Empleado | Agenda del día → Iniciar y luego Finalizar | Estados en atención y finalizada; no se puede retroceder. | 007 | | |
| M16 | Administrador | Desde la Agenda, mover o cancelar una reserva confirmada | Se aplica sin el límite de 2 h y el cliente recibe aviso. | 008 | | |
| M17 | Administrador | Reportes → últimos 7 días | Resumen con reservas, servicios más solicitados, ocupación y cancelaciones. | 014 | | |
| M18 | Administrador | Desactivar al empleado y que este use el bot | Pierde el acceso de inmediato. | 013 / AC-013-02 | | |
| M19 | Cualquiera | Usar un enlace de otro lavadero | No ve datos del primer lavadero. | P0-07 | | |
| M20 | Cliente | Bloquear el bot y provocar un aviso | El aviso queda `fallido` y la reserva no cambia. | 005 / AC-005-09 | | |
