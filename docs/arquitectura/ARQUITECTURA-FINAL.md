# Arquitectura final (as-built) de ReservaLavadero

> **Addendum generado por IA (Claude, 2026-12-01) a partir de la lectura del código; pendiente de revisión del
> estudiante.** No reemplaza ni modifica el documento de origen.

- **Documento de origen:** [`docs/ARQUITECTURA.md`](../ARQUITECTURA.md), informe del Architecture Agent del
  2026-11-14 con el registro de 12 correcciones del estudiante. Sus ADR-001..008 siguen en estado "propuesta".
- **Código revisado:** rama `master`, commit `c149616` (`backend/src`, `backend/migrations`, `backend/.importlinter`,
  `backend/tests`).
- **Regla de este documento:** solo se afirma lo que se verificó en el código; cada diferencia cita el archivo y,
  si existe, la decisión (`DEC-`) o el supuesto (`P..`) que la explica. Las decisiones siguen pendientes de
  aprobación (ver [`CHECKLIST-APROBACION.md`](../decisiones/CHECKLIST-APROBACION.md)).
- Modelo de datos y componentes en detalle: [`MODELO-DE-DATOS.md`](MODELO-DE-DATOS.md).

## 1. Resumen

El estilo propuesto se conservó: **monolito modular con hexagonal ligera** (ADR-001), un solo proceso de Python que
atiende Telegram por **long polling** (ADR-005) y usa **PostgreSQL** (ADR-002). La regla de dependencias se verifica
con `import-linter` (2 contratos, ambos *kept* al 2026-12-01). Las diferencias principales con el informe son:

1. El job de avisos es un **bucle `asyncio`** arrancado en `post_init`, no `JobQueue` (como dice DEC-078) ni un
   componente de `bootstrap` (como dice el informe).
2. Los avisos se programan **después** del commit de la reserva, en otra transacción y como mejor esfuerzo (DEC-079),
   no "en la misma transacción" como dice ADR-003 del informe.
3. Las dependencias entre módulos cambiaron: `notificaciones` depende de `reservas` (no al revés), el historial del
   cliente vive en `reservas` (no en `consultas`) y `atencion` es una fachada sin infraestructura que Telegram no usa.
4. El esquema añade `reserva.duracion_minutos` (migración 0002) y la reserva guarda precio y duración propios.
5. El orden de bloqueo es **lavadero → reserva** en todas las escrituras sobre reservas, incluido el cambio de estado
   (DEC-071 decía "solo la reserva").

## 2. Propuesto vs. implementado

| # | Tema | Propuesto (informe `ARQUITECTURA.md` o DEC) | Implementado (verificado) | Evidencia en el código | DEC / supuesto |
|---|---|---|---|---|---|
| 1 | Job de recordatorios (ADR-003) | Informe: "job cada 30 s" en `bootstrap` ("arranque del job de recordatorios"). DEC-078: "job repetitivo del `JobQueue` de python-telegram-bot, cada 30 s, dentro del proceso del bot". | Bucle `asyncio` propio: `ejecutar_periodicamente(tarea, 30.0, primera_espera=5.0)`. Lo arranca `iniciar_avisos` con `asyncio.create_task` desde el `post_init` de la `Application` y lo cancela `detener_avisos` en `post_stop`. No usa `JobQueue` ni APScheduler. Mismo proceso que el bot: sí. Intervalo 30 s: sí (constante). | `backend/src/modules/notificaciones/application/bucle.py` (`INTERVALO_SEGUNDOS = 30.0`, `PRIMERA_ESPERA_SEGUNDOS = 5.0`); `backend/src/interfaces/telegram/avisos.py` (`iniciar_avisos`, `detener_avisos`); `backend/src/interfaces/telegram/app.py` (`al_iniciar`, `al_detener`) | DEC-078 (texto desalineado), P05-05 |
| 2 | Intervalo configurable | `.env.example` define `RECORDATORIOS_POLL_SEGUNDOS=30`. | `Config.recordatorios_poll_segundos` existe pero **no se usa**: `iniciar_avisos` recibe el valor por defecto `INTERVALO_SEGUNDOS`. | `backend/src/bootstrap/config.py`; búsqueda de `recordatorios_poll` en `backend/src` (solo aparece en `config.py`) | — (hallazgo de esta revisión) |
| 3 | Programación de avisos (ADR-003) | Informe: "se programan, reprograman o anulan en la **misma transacción** que modifica o cancela la reserva". | Los handlers de reservar, modificar y cancelar llaman a `NotificacionesApi.al_confirmar` / `al_modificar` / `al_cancelar` **después** del commit de la reserva y de responder al usuario, solo si hubo cambio real. Cada llamada es una transacción corta de `notificaciones`; un fallo se registra y **no revierte** la reserva (`avisar_sin_fallar`). | `backend/src/interfaces/telegram/avisos.py` (`pedir_aviso`); `handlers/reservas.py` (línea con `notificaciones.al_confirmar`), `handlers/mis_reservas.py`, `handlers/agenda.py`; `backend/src/modules/notificaciones/application/casos_uso.py` (`AlConfirmar`, `AlModificar`, `AlCancelar`, `avisar_sin_fallar`) | DEC-079, DEC-040, DEC-082, P05-02 |
| 4 | Envío de la outbox | Informe: `FOR UPDATE SKIP LOCKED`, bot bloqueado → `fallido`. | Igual, con más detalle: lote de 20, reclamo con `intentos + 1` y `programado_para = ahora + 60 s` antes de enviar (al menos una vez), 3 intentos, `Forbidden` → `fallido` sin reintento, cualquier otro `TelegramError` (incluido `BadRequest`) → transitorio. | `notificaciones/infrastructure/sql.py` (`reclamar` con `FOR UPDATE SKIP LOCKED`); `notificaciones/domain/modelo.py` (`LOTE`, `MAX_INTENTOS`, `ESPERA_REINTENTO`, `estado_tras_envio`); `interfaces/telegram/avisos.py` (`EnviadorTelegram`) | DEC-083, P05-16 |
| 5 | Recordatorios atrasados | Informe: no lo trata. | Un `recordatorio_1`/`recordatorio_2` con **más de 15 min** de retraso sobre su hora se marca `anulado` sin enviar, solo en su **primer intento**; también se anula si la reserva ya no está `confirmada` o la cita pasó. Confirmación, cambio y cancelación se envían siempre. | `notificaciones/domain/modelo.py` (`RETRASO_MAXIMO_RECORDATORIO = timedelta(minutes=15)`, `debe_enviarse`) | DEC-081 |
| 6 | Unicidad de avisos pendientes | Informe: no lo trata. | Sin índice único parcial; la programación de una reserva se serializa con `pg_advisory_xact_lock(hashtextextended('recordatorio:<lavadero>:<reserva>', 0))`. | `notificaciones/infrastructure/sql.py` (`bloquear_reserva`) | P05-12 |
| 7 | Idempotencia (ADR-007) | Clave de solicitud generada al mostrar la confirmación + índice único `(lavadero_id, clave_idempotencia)`. | Igual. El token es `uuid4().hex`, lo genera `PrepararReserva` y se guarda en `user_data`; `ConfirmarReserva` busca el token **después** de bloquear el lavadero y, si existe, devuelve la misma reserva con `ya_registrada=True`. Un reenvío tardío que ya no valida también devuelve la reserva previa. | `reservas/application/casos_uso.py` (`_token_nuevo`, `ConfirmarReserva`); `reservas/infrastructure/sql.py` (`por_clave`); migración 0001 (`uq_reserva_idempotencia`) | DEC-031 |
| 8 | Duración en la reserva | ER del informe: `RESERVA` con `franjas`, sin duración. | Columna nueva `reserva.duracion_minutos` (nullable, migración aditiva 0002) con check `(franjas - 1) * 30 < duracion_minutos <= franjas * 30`; la lectura usa `COALESCE(duracion_minutos, franjas * 30)`; `fin = inicio + franjas × 30 min`. | `backend/migrations/versions/0002_reserva_duracion_minutos.py`; `reservas/infrastructure/sql.py` (`_COLS`); `reservas/domain/franjas.py` (`fin_de_reserva`) | DEC-041 |
| 9 | Precio y duración guardados | Informe: `RESERVA.precio` sin explicar si es copia. | La reserva copia el precio de la tarifa y la duración del servicio al crear; editar la tarifa o la duración después no la altera; modificar solo cambia `inicio`/`fin`. | `reservas/domain/modelo.py` (`construir_reserva`); `reservas/infrastructure/sql.py` (`insertar`, `actualizar_inicio`) | DEC-034, DEC-027, DEC-057 |
| 10 | Concurrencia (ADR-002) | `SELECT … FOR UPDATE` de la fila del lavadero, contar activas por franja, insertar. | Igual para crear, modificar y cancelar (cliente y administrador). La reserva y su primera fila de `historial_estado` se insertan en una sola sentencia (CTE). | `reservas/infrastructure/sql.py` (`bloquear_lavadero`, `insertar`); `reservas/application/casos_uso.py`, `casos_uso_cambios.py` | DEC-058, DEC-074 |
| 11 | Orden de bloqueo | DEC-071: el cambio de estado toma `FOR UPDATE` **solo de la reserva**, con orden global lavadero → reserva. | `CambiarEstadoReserva` bloquea **lavadero y luego reserva**, igual que modificar y cancelar. Motivo documentado en el código: el `INSERT` en `historial_estado` toma `FOR KEY SHARE` del lavadero (FK) y producía un interbloqueo real con una cancelación simultánea. Consecuencia: los cambios de estado de un lavadero se serializan. | `reservas/application/casos_uso_agenda.py` (`CambiarEstadoReserva`, docstring); `casos_uso_cambios.py` (líneas con `bloquear_lavadero` seguidas de `bloquear=True`) | DEC-071 (texto desalineado), P07-07, OBS-43 |
| 12 | Lectura de puestos | Informe: contar bajo el bloqueo. | El cupo se cuenta bajo el bloqueo, pero los **puestos** (y el resto de la configuración) se leen **antes** de `bloquear_lavadero`; una confirmación simultánea con `ConfigurarPuestos` puede usar el valor anterior. | `reservas/application/casos_uso.py` (`_resolver_par` se llama antes del `with self._uow()` que bloquea) | P12-02, OBS-28 (aceptada) |
| 13 | Estados que ocupan cupo | BR-16: "reservas activas". | `ESTADOS_ACTIVOS = (confirmada, en atencion)`; único Enum `EstadoReserva` con los valores `confirmada`, `en atencion`, `finalizada`, `cancelada` y la tabla `TRANSICIONES`. | `reservas/domain/estado.py` | DEC-035 (texto "por ahora confirmada" superado), DEC-064, DEC-069 |
| 14 | Dependencias entre módulos | Diagrama del informe: `RES → NOT`, `CON → RES`, `ATE → RES`, `RES → CFG`, `RES → CAT`. | `reservas` **no** depende de `notificaciones`; es `notificaciones` la que usa `reservas.application` (`ObtenerReservaParaAviso`, `EstadoReserva`). `consultas` usa `reservas.application` solo para `EstadoReserva`. `configuracion`, `catalogo`, `reservas`, `notificaciones` y `consultas` usan `identidad_acceso.application` (`Autorizacion`); `atencion` solo usa `reservas`. Ver §3. | Imports `from src.modules...` en cada módulo (§3) | DEC-079, DEC-040 |
| 15 | Historial del cliente (SPEC-006) | Informe: módulo `consultas` (SPEC-006 y 014). | `ListarMisReservas` y `ObtenerMiReserva` viven en `reservas`; `consultas` solo tiene reportes (SPEC-014). | `reservas/application/casos_uso_historial.py`; `consultas/application/reportes.py` | DEC-052..055 |
| 16 | Módulo `atencion` | Informe: agenda y cambio de estado del empleado, con su propia infraestructura. | Fachada de `reservas.application` (`IniciarAtencion`, `FinalizarAtencion`, `AtencionApi`); `domain` e `infrastructure` vacíos. `bootstrap` compone `AtencionApi`, pero `__main__.py` no la pasa a Telegram y los handlers de agenda llaman a `ReservasApi.cambiar_estado_reserva`. | `backend/src/modules/atencion/application/__init__.py`; `bootstrap/container.py` (`componer_atencion`); `interfaces/telegram/handlers/agenda.py` | DEC-069, P07-10 |
| 17 | Interfaz → dominio de otro módulo | Regla: "un módulo usa a otro solo por su `application`". | `interfaces/telegram` importa dos veces `identidad_acceso.domain` directamente (`errores_demo` en `handlers/demo.py`; `normalizar_nombre`, `parsear_telegram_id` en `handlers/empleados.py`). `import-linter` no lo detecta: sus contratos solo prohíben `infrastructure` desde la interfaz y frameworks desde el dominio. | `backend/.importlinter`; `handlers/demo.py`, `handlers/empleados.py` | — (hallazgo de esta revisión) |
| 18 | Lecturas SQL entre módulos | Informe: cada módulo accede a la BD con sus adaptadores. | `reservas` bloquea la fila de `lavadero` (tabla de `configuracion`); `consultas` lee `reserva`, `historial_estado`, `membresia` y `servicio` con SQL de solo lectura. | `reservas/infrastructure/sql.py` (`bloquear_lavadero`); `consultas/infrastructure/sql.py` | P03-24, P14-01 (aceptado) |
| 19 | Paginación (ADR-006) | Lotes con botones anterior/siguiente para listas > 4096 caracteres. | `Pagina[T]` y `paginar_texto` (límite 4096) en `shared`; paginación en SQL para historial (5), agenda (8) y listados de administración (10). | `backend/src/shared/paginacion.py`; `casos_uso_historial.py` (`TAMANO_PAGINA = 5`); `casos_uso_agenda.py` (`TAMANO_AGENDA = 8`) | DEC-053, DEC-067 |
| 20 | Stack (ADR-008) | Python 3.12, `python-telegram-bot` o `aiogram`, SQLAlchemy 2 + Alembic, PostgreSQL, pytest, import-linter, Docker Compose. | Python 3.12; `python-telegram-bot` 22.8 (no aiogram); SQLAlchemy 2.1 **Core con SQL textual** (`text(...)`), sin ORM ni modelos declarativos; Alembic 1.20; psycopg 3; pydantic-settings para `.env`; PostgreSQL 16 en Docker Compose (puerto 5433); pytest + pytest-asyncio; ruff; import-linter. `testcontainers` figura en las dependencias de desarrollo pero ninguna prueba lo usa. | `backend/pyproject.toml`; `docker-compose.yml`; versiones del entorno virtual de `backend/.venv` | ADR-008 (sin aprobar) |
| 21 | Pool de conexiones | No especificado. | `pool_size=20`, `max_overflow=30` (50 = carga RNF-05), `pool_pre_ping=True`. | `bootstrap/config.py`; `bootstrap/container.py` (`crear_engine`) | P13-13 |
| 22 | Reloj (puerto `Clock`) | Puerto `Clock` para probar 2 h, 30 d y cierre. | `Clock` (Protocol), `RelojSistema` y `RelojFalso` en `shared`; se inyecta en todos los casos de uso con tiempo y en el job. | `backend/src/shared/clock.py` | — |
| 23 | Composición | Inyección de dependencias manual. | Igual: `componer()` arma las APIs por módulo (`IdentidadApi`, `ConfiguracionApi`, `CatalogoApi`, `ReservasApi`, `AtencionApi`, `NotificacionesApi`, `ConsultasApi`) y `CambiarRolDemo` solo con `DEMO_MODE=true`. | `backend/src/bootstrap/container.py`; `backend/src/bootstrap/__main__.py` | — |
| 24 | Estructura de pruebas | `tests/unit`, `tests/integration`, `tests/concurrency`. | Además `tests/e2e` (handlers reales + casos de uso reales + PostgreSQL, con arneses que imitan el despacho de python-telegram-bot: `helpers_telegram.Bot`, `lote_a_helpers.Bot`, `lote_b_helpers.BotB`, `lote_c_helpers.BotC`), pruebas de rendimiento `test_rendimiento_spec0xx.py` dentro de `integration`, y la marca `@pytest.mark.ac(...)`. Las pruebas usan la misma base que `DATABASE_URL` y se **omiten** si PostgreSQL no responde. | `backend/tests/`; `backend/tests/conftest.py` (`pg_url`); `backend/pyproject.toml` (`markers`) | — |
| 25 | Interfaz Telegram | Long polling; adaptador sin lógica de negocio. | `app.run_polling(allowed_updates=Update.ALL_TYPES)`; los casos de uso síncronos corren en hilos con `asyncio.to_thread` (`comun.ejecutar`); manejador global de errores con mensaje genérico. | `interfaces/telegram/app.py`; `interfaces/telegram/handlers/comun.py` | ADR-005 |
| 26 | Modo demo | No existe en el informe ni en las SPEC. | `/demo_rol` cambia el rol de la membresía propia en `DEMO_LAVADERO_ID`, solo con `DEMO_MODE=true`. | `identidad_acceso/application/demo.py`; `interfaces/telegram/handlers/demo.py`; [`docs/DEMO.md`](../DEMO.md) | PD-01, PD-02 |

Lo que el informe proponía y se mantuvo sin cambios relevantes: multi-tenencia por `lavadero_id` con verificación en
cada caso de uso (ADR-004, `Autorizacion.exigir` y `exigir_recurso`), máquina de estados de BR-13, un rol por usuario
y lavadero (`uq_membresia_usuario_lavadero`), outbox en la tabla `recordatorio`.

## 3. Módulos reales y dependencias

Dependencias obtenidas de los `import` de `backend/src` (solo las que cruzan módulos; todas van a `application`
salvo las dos señaladas). `shared` no importa nada del proyecto.

```mermaid
flowchart TD
    TG([Telegram]) -->|long polling| IN[interfaces/telegram]
    BOOT[bootstrap] --> IN
    BOOT --> IDA & CFG & CAT & RES & ATE & NOT & CON

    subgraph Modulos [backend/src/modules]
        IDA[identidad_acceso]
        CFG[configuracion]
        CAT[catalogo]
        RES[reservas]
        ATE[atencion<br/>fachada, sin infraestructura]
        NOT[notificaciones]
        CON[consultas<br/>solo reportes]
    end

    IN --> IDA & CFG & CAT & RES & NOT & CON
    IN -. "domain (2 imports)" .-> IDA
    CFG --> IDA
    CAT --> IDA
    RES --> IDA & CFG & CAT
    ATE --> RES
    NOT --> RES & CFG & IDA
    CON --> RES & CFG & IDA

    IDA & CFG & CAT & RES & NOT & CON --> SH[shared<br/>Clock, Contexto, errores, paginacion]
    IN --> SH

    IDA & CFG & CAT & RES & NOT & CON --> DB[(PostgreSQL 16)]
    IN -->|EnviadorTelegram| TGAPI([API de Telegram])
```

Notas:

- `IN → ATE` no existe: Telegram no consume `AtencionApi` (P07-10).
- `CFG → IDA`: `configuracion` usa `Autorizacion`; e `identidad_acceso` valida lavaderos con `ExisteLavadero` de
  `configuracion`, pero lo recibe por inyección en `bootstrap` (puerto `LavaderoLectura`), sin `import`.
- El adaptador del puerto `EnviadorMensajes` de `notificaciones` (`EnviadorTelegram`) vive en
  `interfaces/telegram/avisos.py`, porque es el único lugar que puede importar `telegram`.

**Contratos de `import-linter`** (`backend/.importlinter`), resultado de `lint-imports` el 2026-12-01: "Analyzed 130
files, 727 dependencies", "Contracts: 2 kept, 0 broken".

| Contrato | Tipo | Qué prohíbe |
|---|---|---|
| El dominio no importa frameworks ni capas externas | forbidden | Que los 7 `modules.*.domain` importen `sqlalchemy`, `telegram`, `src.interfaces` o `src.bootstrap`. |
| Telegram no importa infraestructura de módulos | forbidden | Que `src.interfaces` importe cualquier `modules.*.infrastructure`. |

No hay contrato que impida a un módulo importar el `domain` o la `infrastructure` de otro, ni a la interfaz importar
un `domain` (hallazgo 17 de §2).

## 4. Secuencia: crear una reserva (as-built)

```mermaid
sequenceDiagram
    actor C as Cliente
    participant TG as Telegram
    participant H as handlers/reservas.py
    participant R as reservas.ConfirmarReserva
    participant A as identidad_acceso.Autorizacion
    participant K as catalogo / configuracion (lectura)
    participant DB as PostgreSQL
    participant N as notificaciones.AlConfirmar

    Note over H: Antes: PrepararReserva valida sin persistir<br/>y genera el token (uuid4) del resumen
    C->>TG: toca "Confirmar" (callback con el token)
    TG->>H: update (long polling)
    H->>H: el token del botón coincide con user_data["rv_flujo"]
    H->>R: asyncio.to_thread(confirmar_reserva, cmd, ctx)
    R->>A: exigir(ctx, CLIENTE)
    A->>DB: lee membresía activa
    R->>K: par servicio + tipo + tarifa y configuración (puestos, horario, reglas)
    Note right of R: lecturas FUERA del bloqueo (OBS-28)
    R->>R: valida ventana 2 h-30 d, alineación, horario y cierre
    alt la validación falla
        R->>DB: ¿existe reserva con ese token?
        R-->>H: misma reserva (ya_registrada) o el error de dominio
    else válida
        R->>DB: BEGIN; SELECT id FROM lavadero WHERE id = :l FOR UPDATE
        R->>DB: SELECT ... WHERE lavadero_id = :l AND clave_idempotencia = :token
        alt token ya usado
            R-->>H: misma reserva, ya_registrada = True
        else token nuevo
            R->>DB: ocupaciones activas del día (confirmada, en atencion)
            alt sin cupo en alguna franja
                R-->>H: SinCupo con hasta 5 inicios alternativos (ROLLBACK)
            else hay cupo
                R->>DB: WITH r AS (INSERT reserva) INSERT historial_estado; COMMIT
                R-->>H: ReservaDto, ya_registrada = False
            end
        end
    end
    H-->>C: mensaje de resultado
    opt reserva nueva (no "ya estaba registrada")
        H->>N: pedir_aviso -> to_thread(avisar_sin_fallar(al_confirmar))
        N->>DB: BEGIN; pg_advisory_xact_lock(reserva); INSERT confirmacion + recordatorio_1/2; COMMIT
        Note over H,N: mejor esfuerzo: un fallo se registra y no revierte la reserva (DEC-079)
    end
```

Archivos: `backend/src/interfaces/telegram/handlers/reservas.py`, `backend/src/modules/reservas/application/casos_uso.py`,
`backend/src/modules/reservas/infrastructure/sql.py`, `backend/src/interfaces/telegram/avisos.py`,
`backend/src/modules/notificaciones/application/casos_uso.py`.

## 5. Secuencia: recordatorio (job de avisos)

```mermaid
sequenceDiagram
    participant APP as Application (post_init)
    participant LOOP as ejecutar_periodicamente
    participant P as ProcesarPendientes
    participant RC as ReclamarPendientes
    participant DB as PostgreSQL
    participant RS as reservas.ObtenerReservaParaAviso
    participant E as EnviadorTelegram
    participant API as API de Telegram
    participant RR as RegistrarResultado

    APP->>LOOP: asyncio.create_task(..., intervalo 30 s, primera espera 5 s)
    loop cada 30 s hasta post_stop (cancelación)
        LOOP->>P: tick
        P->>RC: asyncio.to_thread(reclamar, 20)
        RC->>DB: BEGIN; SELECT recordatorio pendiente y vencido ... LIMIT 20 FOR UPDATE SKIP LOCKED
        loop por cada fila
            RC->>RS: reserva con el lavadero_id de la fila
            alt reserva ausente, sin telegram_id o debe_enviarse = False
                RC->>DB: UPDATE estado = 'anulado'
                Note right of RC: recordatorio con > 15 min de retraso (1er intento),<br/>reserva no confirmada o cita pasada
            else vigente
                RC->>DB: UPDATE intentos = intentos + 1, programado_para = ahora + 60 s
            end
        end
        RC->>DB: COMMIT
        RC-->>P: avisos por enviar (texto se compone con datos actuales)
        loop por cada aviso
            P->>E: enviar(aviso)
            E->>API: send_message(chat_id = telegram_id del cliente)
            alt enviado
                E-->>P: ENVIADO
            else Forbidden (bot bloqueado)
                E-->>P: BLOQUEADO
            else otro TelegramError
                E-->>P: ERROR_TRANSITORIO
            end
            P->>RR: asyncio.to_thread(registrar, aviso, resultado)
            RR->>DB: enviado / fallido (bloqueado o 3 intentos) / pendiente para reintento a los 60 s
        end
        Note over LOOP: una excepción en el tick se registra sin traza y el bucle sigue
    end
```

Archivos: `backend/src/modules/notificaciones/application/bucle.py`, `casos_uso.py` (`ReclamarPendientes`,
`RegistrarResultado`), `domain/modelo.py` (`debe_enviarse`, `estado_tras_envio`), `infrastructure/sql.py`;
`backend/src/interfaces/telegram/avisos.py`.

## 6. Diferencias entre el informe y las SPEC que conviene resolver

- ADR-003 del informe ("misma transacción") contradice DEC-079 de SPEC-005 ("mejor esfuerzo, no atómico"); el
  código sigue DEC-079.
- DEC-078 de SPEC-005 dice `JobQueue`; el código usa un bucle `asyncio` (P05-05). La SPEC no se alineó.
- DEC-071 de SPEC-007 dice bloquear solo la reserva; el código bloquea lavadero → reserva (P07-07).
- El informe asigna SPEC-006 a `consultas`; está en `reservas`.
- El "Pendiente de proceso" del informe (regenerarlo con las SPEC aprobadas) sigue abierto: las 15 SPEC siguen en
  borrador.

## 7. Lo que no se verificó

- El esquema real de la base de datos: Docker no estaba en ejecución; el modelo se derivó de las migraciones.
- El comportamiento contra la API real de Telegram: las pruebas e2e usan arneses y un bot falso (ver
  [`PLAN-DE-PRUEBAS.md`](../pruebas/PLAN-DE-PRUEBAS.md)).
- No se ejecutó `pytest` para este documento; se ejecutaron `ruff check .` ("All checks passed!") y `lint-imports`.
