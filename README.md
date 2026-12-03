# ReservaLavadero

Bot de Telegram para reservar turnos en lavaderos de vehículos. Proyecto final de Ingeniería de Software 3
(Universidad de Caldas), individual, desarrollado con Spec-Driven Development y agentes de IA (Claude Code).

- **Cliente:** consulta servicios, tarifas y disponibilidad; reserva (se confirma sola si hay cupo), modifica,
  cancela, ve su historial y recibe confirmaciones y recordatorios.
- **Empleado:** ve la agenda del día e inicia o finaliza la atención de las reservas.
- **Administrador:** configura el lavadero (datos, horario, reglas, puestos), servicios, tipos de vehículo,
  tarifas y empleados; gestiona reservas y consulta reportes.

Telegram es la única interfaz (BR-11). Cada lavadero tiene sus datos separados y no existe super-administrador
(BR-17). Arquitectura: monolito modular con hexagonal ligera, PostgreSQL y long polling (ver
[`docs/arquitectura/ARQUITECTURA-FINAL.md`](docs/arquitectura/ARQUITECTURA-FINAL.md)).

> Estado: las 15 SPEC y los ADR siguen en **borrador pendiente de aprobación del estudiante**
> (ver [`docs/decisiones/CHECKLIST-APROBACION.md`](docs/decisiones/CHECKLIST-APROBACION.md)).

## Cómo correr el programa (arranque rápido)

Cuando ya hiciste la [puesta en marcha](#puesta-en-marcha) una vez, desde la raíz del repositorio:

```bash
docker compose up -d              # PostgreSQL (Docker Desktop debe estar abierto)
cd backend
source .venv/Scripts/activate     # Git Bash en Windows
python -m src.bootstrap           # arranca el bot; se detiene con Ctrl + C
```

En PowerShell activa el entorno con `.venv\Scripts\Activate.ps1`; en CMD, con `.venv\Scripts\activate.bat`.
Después abre tu bot en Telegram y envía `/start`. Si cambias de rama o de código, detén el bot y vuelve a arrancarlo.

## Requisitos

- Python 3.12
- Docker con Docker Compose (para PostgreSQL 16)
- Una cuenta de Telegram y un bot creado con @BotFather (su token)
- Git; en Windows, los comandos de abajo están escritos para Git Bash

## Puesta en marcha

### 1. Base de datos (PostgreSQL 16 en Docker, puerto 5433)

```bash
docker compose up -d            # servicio "db": postgres:16, usuario/clave/base "lavadero", puerto 5433 -> 5432
```

### 2. Variables de entorno

```bash
cp .env.example .env
```

Edita `.env` (está en `.gitignore`; **nunca lo subas al repositorio**) y pon el token de tu bot en
`TELEGRAM_BOT_TOKEN`. Variables de `.env.example`:

| Variable | Valor en `.env.example` | Uso |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | (vacío) | Token del bot de @BotFather. Sin él el bot no arranca. |
| `DATABASE_URL` | `postgresql+psycopg://lavadero:lavadero@localhost:5433/lavadero` | Base de datos (la del `docker-compose.yml`). |
| `RECORDATORIOS_POLL_SEGUNDOS` | `30` | Se lee en la configuración pero hoy el job usa la constante de 30 s (ver `ARQUITECTURA-FINAL.md`). |
| `DEMO_MODE` / `DEMO_LAVADERO_ID` | `false` / comentado | Modo demo `/demo_rol` (ver [`docs/DEMO.md`](docs/DEMO.md)). No activar fuera de una demo. |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `20` / `30` | Pool de conexiones para 50 usuarios concurrentes (RNF-05). |

Si el token llegó a exponerse en algún momento, revócalo en @BotFather y genera otro.

### 3. Entorno virtual y dependencias

```bash
cd backend
python -m venv .venv
source .venv/Scripts/activate   # Git Bash en Windows; en Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
```

### 4. Migraciones

Desde `backend/` (Alembic lee `DATABASE_URL` del `.env` de la raíz):

```bash
alembic upgrade head            # crea el esquema: 0001 (esquema inicial) y 0002 (reserva.duracion_minutos)
```

### 5. Cargar el lavadero de demostración

`scripts/seed_lavadero.py` crea un lavadero con los valores por defecto (1 puesto, reservar con 2 h a 30 días,
cambios con 2 h, avisos 24 h y 1 h, zona `America/Bogota`) y su administrador inicial (BR-19):

```bash
python scripts/seed_lavadero.py --telegram-id <TU_ID_DE_TELEGRAM> --nombre "Lavadero Demo" --nombre-admin "Tu nombre"
```

El script imprime el id del lavadero y el enlace de inicio `https://t.me/<BOT>?start=<lavadero_id>` (cambia
`<BOT>` por el usuario de tu bot). Tu ID de Telegram lo puedes ver con el comando `/miid` del bot, que funciona sin
perfil. El script **no** carga horario, servicios, tipos de vehículo ni tarifas: configúralos desde el menú del
administrador en el bot (sin horario de atención no hay franjas para reservar).

Para probar los tres roles con una sola cuenta, pon `DEMO_MODE=true` y `DEMO_LAVADERO_ID=<lavadero_id>` en `.env`
y usa `/demo_rol` (muestra un botón por rol; también acepta `/demo_rol cliente|empleado|administrador`) ([`docs/DEMO.md`](docs/DEMO.md)).

### 6. Arrancar el bot

Desde `backend/`, con el entorno virtual activo:

```bash
python -m src.bootstrap
```

El bot usa long polling (no necesita URL pública) y arranca en el mismo proceso el job de avisos cada 30 s. Abre el
enlace de inicio del lavadero (`/start <lavadero_id>`) para registrarte como cliente.

## Calidad y pruebas

Todo se ejecuta desde `backend/` con el entorno virtual activo.

```bash
ruff check .                    # estilo y errores (configuración en pyproject.toml)
lint-imports                    # regla de dependencias entre capas y módulos (.importlinter)
pytest -q                       # suite completa: unitarias, integración, concurrencia y e2e
pytest -q --junitxml=../docs/evidencia/junit.xml   # corrida que se guarda como evidencia
pytest -q tests/unit            # solo unitarias (no necesitan PostgreSQL)
```

> **Aviso:** las pruebas de integración, concurrencia y e2e necesitan PostgreSQL. Si la base está caída se
> **omiten** (`skipped`) en lugar de fallar, y la corrida parece verde. Una corrida con pruebas omitidas **no es
> válida** como evidencia: revisa que el resumen diga `0 skipped`. Las pruebas usan la misma base de
> `DATABASE_URL` y dejan datos de prueba en ella; no las ejecutes contra una base que quieras conservar limpia.
> Ejecuta una sola corrida a la vez (las de rendimiento y concurrencia son sensibles a la carga).

Cada prueba lleva `@pytest.mark.ac("AC-0xx-yy")` con el criterio que cubre. La trazabilidad AC ↔ prueba está en
[`docs/evidencia/matriz-AC-pruebas.md`](docs/evidencia/matriz-AC-pruebas.md) y la estrategia en
[`docs/pruebas/PLAN-DE-PRUEBAS.md`](docs/pruebas/PLAN-DE-PRUEBAS.md).

## Estructura del repositorio

```text
.
├── CLAUDE.md                  contexto global para los agentes
├── .claude/
│   ├── agents/                backend-dev, telegram-dev, qa-engineer
│   └── skills/                implementar-spec, modulo-hexagonal, reserva-concurrencia, handlers-telegram,
│                              matriz-trazabilidad-pruebas, evidencia-ia
├── docker-compose.yml         PostgreSQL 16 (puerto 5433)
├── .env.example               plantilla de variables (sin secretos)
├── backend/
│   ├── pyproject.toml         dependencias, pytest y ruff
│   ├── .importlinter          contratos de dependencias
│   ├── alembic.ini
│   ├── migrations/versions/   0001_esquema_inicial, 0002_reserva_duracion_minutos
│   ├── scripts/seed_lavadero.py
│   ├── src/
│   │   ├── shared/            Clock, Contexto, errores, paginación
│   │   ├── modules/           identidad_acceso, configuracion, catalogo, reservas, atencion,
│   │   │                      notificaciones, consultas (cada uno con domain/application/infrastructure)
│   │   ├── interfaces/telegram/  handlers, mensajes, teclados, avisos (job y envío)
│   │   └── bootstrap/         configuración, composición y arranque (python -m src.bootstrap)
│   └── tests/                 unit/, integration/ (incluye rendimiento), concurrency/, e2e/ y arneses
└── docs/                      SPEC, arquitectura, decisiones, pruebas, evidencia
```

## Documentación

| Documento | Contenido |
|---|---|
| [`docs/specs/INDEX.md`](docs/specs/INDEX.md) | Índice de las 15 SPEC |
| [`docs/specs/00-contexto-y-decisiones.md`](docs/specs/00-contexto-y-decisiones.md) | Contexto, reglas BR-*, decisiones DEC-*, RNF transversales |
| [`docs/historias_usuario.txt`](docs/historias_usuario.txt) | 22 historias de usuario |
| [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md) | Informe del Architecture Agent con las correcciones del estudiante (ADR-001..008) |
| [`docs/arquitectura/ARQUITECTURA-FINAL.md`](docs/arquitectura/ARQUITECTURA-FINAL.md) | Arquitectura implementada: propuesto vs. implementado, módulos y secuencias |
| [`docs/arquitectura/MODELO-DE-DATOS.md`](docs/arquitectura/MODELO-DE-DATOS.md) | ER derivado de las migraciones, diccionario de datos y componentes |
| [`docs/decisiones/CHECKLIST-APROBACION.md`](docs/decisiones/CHECKLIST-APROBACION.md) | Decisiones, SPEC y hallazgos pendientes de la aprobación del estudiante |
| [`docs/pruebas/PLAN-DE-PRUEBAS.md`](docs/pruebas/PLAN-DE-PRUEBAS.md) | Plan de pruebas y resultados |
| [`docs/manual/manual-usuario.md`](docs/manual/manual-usuario.md) | Manual de usuario (se incorpora al integrar la rama `docs/manual-usuario`) |
| [`docs/evidencia/`](docs/evidencia/) | Matriz AC ↔ prueba, `junit.xml`, bugs y observaciones, uso de agentes de IA |
| [`docs/PLAN-MVP.md`](docs/PLAN-MVP.md) | Plan de implementación por fases |
| [`docs/PREGUNTAS.md`](docs/PREGUNTAS.md) | Preguntas y supuestos registrados durante la implementación |
| [`docs/MEJORAS-PENDIENTES.md`](docs/MEJORAS-PENDIENTES.md) | Deuda técnica y mejoras que no bloquean el MVP |
| [`docs/DEMO.md`](docs/DEMO.md) | Modo demo `/demo_rol` |

## Desarrollo con agentes (Claude Code)

El proyecto se construyó con tres agentes (`.claude/agents/`) y seis skills (`.claude/skills/`), una SPEC a la vez y
en una rama `feat/spec-0xx`, siguiendo [`docs/PLAN-MVP.md`](docs/PLAN-MVP.md). Ejemplo para una SPEC:

1. `Usa el agente backend-dev para implementar SPEC-015 (docs/specs/SPEC-015-*.md).`
2. `Usa el agente telegram-dev para la interfaz de SPEC-015 usando los casos de uso que dejó backend-dev.`
3. `Usa el agente qa-engineer para probar SPEC-015 y actualizar la matriz AC↔prueba.`
4. El estudiante revisa, corrige y completa la columna "Validación del estudiante" en
   [`docs/evidencia/uso-agentes.md`](docs/evidencia/uso-agentes.md).

Se pueden pedir dos SPEC de backend en paralelo **solo si tocan módulos distintos** (p. ej. SPEC-010 y SPEC-013).

## Pendientes del estudiante

- Aprobar y congelar las SPEC y confirmar ADR-001..008 (sobre todo ADR-008, el stack), usando
  [`docs/decisiones/CHECKLIST-APROBACION.md`](docs/decisiones/CHECKLIST-APROBACION.md).
- Completar la columna "Validación del estudiante" de [`docs/evidencia/uso-agentes.md`](docs/evidencia/uso-agentes.md).
