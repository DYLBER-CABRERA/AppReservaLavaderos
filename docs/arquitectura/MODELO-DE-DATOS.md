# Modelo de datos y componentes (as-built)

> **Generado por IA (Claude, 2026-12-01) a partir de las migraciones y del código; pendiente de revisión del
> estudiante.** Complementa [`ARQUITECTURA-FINAL.md`](ARQUITECTURA-FINAL.md) y el ER propuesto en
> [`docs/ARQUITECTURA.md`](../ARQUITECTURA.md).

**Fuente del esquema:** `backend/migrations/versions/0001_esquema_inicial.py` y
`backend/migrations/versions/0002_reserva_duracion_minutos.py` (cabeza: revisión `0002`). No se consultó la base de
datos real porque Docker no estaba en ejecución; si se quiere contrastar, en una base migrada con
`alembic upgrade head` se puede ejecutar en solo lectura `\d+ reserva` (y las demás tablas) desde `psql`. Además de
estas tablas, Alembic crea su tabla de control `alembic_version`.

Convenciones del esquema (verificadas en las migraciones):

- Todas las claves primarias son `id uuid` con valor por defecto `gen_random_uuid()`.
- Todas las claves foráneas apuntan a `<tabla>.id`, son `NOT NULL` y no tienen `ON DELETE` (acción por defecto: no
  permitir el borrado). **No son compuestas con `lavadero_id`** (P0-07): la pertenencia de servicio, tipo,
  membresía y reserva al lavadero del contexto la verifican los casos de uso.
- Fechas y horas con zona: `timestamptz`. Dinero: `NUMERIC(12,2)`.
- Todas las tablas de negocio salvo `usuario` llevan `lavadero_id` (BR-17); `usuario` es global y su relación con
  cada lavadero es la `membresia`.

## 1. Diagrama entidad-relación

```mermaid
erDiagram
    LAVADERO {
        uuid id PK "gen_random_uuid()"
        string nombre "varchar(120) NOT NULL"
        string zona_horaria "varchar(64) NOT NULL, default America/Bogota"
        int puestos "NOT NULL, default 1, CHECK > 0"
        int min_anticipacion_horas "NOT NULL, default 2, CHECK >= 0"
        int max_anticipacion_dias "NOT NULL, default 30, CHECK > 0"
        int limite_cambio_horas "NOT NULL, default 2, CHECK >= 0"
        int aviso_1_horas "NOT NULL, default 24, CHECK > 0"
        int aviso_2_horas "NOT NULL, default 1, CHECK > 0"
    }
    HORARIO_ATENCION {
        uuid id PK
        uuid lavadero_id FK "NOT NULL"
        int dia_semana "NOT NULL, CHECK 0..6"
        time apertura "NOT NULL"
        time cierre "NOT NULL, CHECK apertura < cierre"
    }
    USUARIO {
        uuid id PK
        bigint telegram_id UK "NOT NULL"
        string nombre "varchar(120) NOT NULL"
    }
    MEMBRESIA {
        uuid id PK
        uuid usuario_id FK "NOT NULL, UK(usuario_id, lavadero_id)"
        uuid lavadero_id FK "NOT NULL"
        string rol "varchar(20) NOT NULL, CHECK cliente, empleado o administrador"
        boolean activo "NOT NULL, default true"
    }
    SERVICIO {
        uuid id PK
        uuid lavadero_id FK "NOT NULL"
        string nombre "varchar(120) NOT NULL"
        text descripcion "NULL"
        int duracion_min "NOT NULL, CHECK > 0"
        boolean activo "NOT NULL, default true"
    }
    TIPO_VEHICULO {
        uuid id PK
        uuid lavadero_id FK "NOT NULL"
        string nombre "varchar(120) NOT NULL"
        boolean activo "NOT NULL, default true"
    }
    TARIFA {
        uuid id PK
        uuid lavadero_id FK "NOT NULL"
        uuid servicio_id FK "NOT NULL, UK(servicio_id, tipo_vehiculo_id)"
        uuid tipo_vehiculo_id FK "NOT NULL"
        decimal precio "numeric(12,2) NOT NULL, CHECK > 0"
    }
    RESERVA {
        uuid id PK
        uuid lavadero_id FK "NOT NULL, UK(lavadero_id, clave_idempotencia)"
        uuid cliente_membresia_id FK "NOT NULL"
        uuid servicio_id FK "NOT NULL"
        uuid tipo_vehiculo_id FK "NOT NULL"
        timestamptz inicio "NOT NULL"
        timestamptz fin "NOT NULL, CHECK fin > inicio"
        int franjas "NOT NULL, CHECK > 0"
        int duracion_minutos "NULL (0002), CHECK en rango de franjas"
        decimal precio "numeric(12,2) NOT NULL, CHECK > 0"
        string estado "varchar(20) NOT NULL, default confirmada, CHECK 4 valores"
        text observaciones "NULL"
        string clave_idempotencia "varchar(100) NOT NULL"
    }
    HISTORIAL_ESTADO {
        uuid id PK
        uuid reserva_id FK "NOT NULL"
        uuid lavadero_id FK "NOT NULL"
        string estado_anterior "varchar(20) NULL"
        string estado_nuevo "varchar(20) NOT NULL"
        uuid responsable_membresia_id FK "NOT NULL"
        timestamptz fecha "NOT NULL"
    }
    RECORDATORIO {
        uuid id PK
        uuid lavadero_id FK "NOT NULL"
        uuid reserva_id FK "NOT NULL"
        string tipo "varchar(30) NOT NULL, sin CHECK"
        timestamptz programado_para "NOT NULL"
        string estado "varchar(20) NOT NULL, default pendiente, sin CHECK"
        int intentos "NOT NULL, default 0"
        timestamptz enviado_en "NULL"
    }

    LAVADERO ||--o{ HORARIO_ATENCION : "lavadero_id"
    LAVADERO ||--o{ MEMBRESIA : "lavadero_id"
    USUARIO ||--o{ MEMBRESIA : "usuario_id"
    LAVADERO ||--o{ SERVICIO : "lavadero_id"
    LAVADERO ||--o{ TIPO_VEHICULO : "lavadero_id"
    LAVADERO ||--o{ TARIFA : "lavadero_id"
    SERVICIO ||--o{ TARIFA : "servicio_id"
    TIPO_VEHICULO ||--o{ TARIFA : "tipo_vehiculo_id"
    LAVADERO ||--o{ RESERVA : "lavadero_id"
    MEMBRESIA ||--o{ RESERVA : "cliente_membresia_id"
    SERVICIO ||--o{ RESERVA : "servicio_id"
    TIPO_VEHICULO ||--o{ RESERVA : "tipo_vehiculo_id"
    RESERVA ||--o{ HISTORIAL_ESTADO : "reserva_id"
    LAVADERO ||--o{ HISTORIAL_ESTADO : "lavadero_id"
    MEMBRESIA ||--o{ HISTORIAL_ESTADO : "responsable_membresia_id"
    LAVADERO ||--o{ RECORDATORIO : "lavadero_id"
    RESERVA ||--o{ RECORDATORIO : "reserva_id"
```

Diferencias con el ER propuesto en `ARQUITECTURA.md`: se añadió `reserva.duracion_minutos` (0002, DEC-041); el
diagrama propuesto tiene esas columnas como atributos pero no dibuja las relaciones de las FK `lavadero_id` de
`TARIFA`, `RESERVA`, `HISTORIAL_ESTADO` y `RECORDATORIO` ni la de `HISTORIAL_ESTADO.responsable_membresia_id`; la unicidad de tarifa es `(servicio_id, tipo_vehiculo_id)` sin
`lavadero_id` (igual que en el informe). El check de `lavadero` para anticipación mínima y límite de cambio admite 0
(`>= 0`), aunque `configuracion` exige valores > 0 por P09-01.

## 2. Restricciones e índices

### Unicidad

| Nombre | Tabla | Columnas | Regla |
|---|---|---|---|
| (implícito de `unique=True`) | `usuario` | `telegram_id` | Un usuario por cuenta de Telegram. |
| `uq_membresia_usuario_lavadero` | `membresia` | `usuario_id, lavadero_id` | Un rol por usuario y lavadero (DEC-018). |
| `uq_tarifa_servicio_tipo` | `tarifa` | `servicio_id, tipo_vehiculo_id` | Una tarifa por par (BR-24). |
| `uq_reserva_idempotencia` | `reserva` | `lavadero_id, clave_idempotencia` | Idempotencia de la reserva (ADR-007, DEC-031). |

### Checks

| Nombre | Tabla | Expresión |
|---|---|---|
| `ck_lavadero_puestos` | `lavadero` | `puestos > 0` |
| `ck_lavadero_min_antic` | `lavadero` | `min_anticipacion_horas >= 0` |
| `ck_lavadero_max_antic` | `lavadero` | `max_anticipacion_dias > 0` |
| `ck_lavadero_limite_cambio` | `lavadero` | `limite_cambio_horas >= 0` |
| `ck_lavadero_avisos` | `lavadero` | `aviso_1_horas > 0 AND aviso_2_horas > 0` |
| `ck_horario_dia` | `horario_atencion` | `dia_semana BETWEEN 0 AND 6` |
| `ck_horario_rango` | `horario_atencion` | `apertura < cierre` |
| `ck_membresia_rol` | `membresia` | `rol IN ('cliente','empleado','administrador')` |
| `ck_servicio_duracion` | `servicio` | `duracion_min > 0` |
| `ck_tarifa_precio` | `tarifa` | `precio > 0` |
| `ck_reserva_rango` | `reserva` | `fin > inicio` |
| `ck_reserva_franjas` | `reserva` | `franjas > 0` |
| `ck_reserva_precio` | `reserva` | `precio > 0` |
| `ck_reserva_estado` | `reserva` | `estado IN ('confirmada','en atencion','finalizada','cancelada')` |
| `ck_reserva_duracion` (0002) | `reserva` | `duracion_minutos IS NULL OR (duracion_minutos > (franjas - 1) * 30 AND duracion_minutos <= franjas * 30)` |

Sin check en la base (validados en el dominio): `recordatorio.tipo` y `recordatorio.estado` (DEC-080, P0-03),
`historial_estado.estado_*`, longitudes máximas de observaciones (300, DEC-036), descripción (1000) y duración (1440)
del servicio (DEC-021), precio máximo (10.000.000, DEC-024) y puestos máximos (50, DEC-043).

### Índices secundarios

| Nombre | Tabla | Columnas | Uso principal |
|---|---|---|---|
| `ix_horario_lavadero_dia` | `horario_atencion` | `lavadero_id, dia_semana` | Horario del día. |
| `ix_membresia_lavadero` | `membresia` | `lavadero_id` | Empleados y membresías del lavadero. |
| `ix_servicio_lavadero` | `servicio` | `lavadero_id` | Catálogo. |
| `ix_tipo_vehiculo_lavadero` | `tipo_vehiculo` | `lavadero_id` | Catálogo. |
| `ix_tarifa_lavadero` | `tarifa` | `lavadero_id` | Tarifas del lavadero. |
| `ix_reserva_lavadero_inicio` | `reserva` | `lavadero_id, inicio` | Ocupación por franja, agenda, reportes (RSK-04). |
| `ix_reserva_cliente` | `reserva` | `cliente_membresia_id` | Mis reservas / historial. |
| `ix_historial_reserva` | `historial_estado` | `reserva_id` | Trazabilidad de una reserva. |
| `ix_recordatorio_pendientes` | `recordatorio` | `estado, programado_para` | Reclamo del job (`FOR UPDATE SKIP LOCKED`). |
| `ix_recordatorio_reserva` | `recordatorio` | `reserva_id` | Anular o comprobar avisos de una reserva. |

PostgreSQL crea además los índices de las claves primarias y de las restricciones de unicidad.

## 3. Diccionario de datos

Módulo dueño = módulo cuyo adaptador SQL escribe la tabla (verificado en `backend/src/modules/*/infrastructure/sql.py`).

### `lavadero` — dueño: `configuracion`

| Columna | Tipo | Nulo | Defecto | Descripción |
|---|---|---|---|---|
| `id` | uuid | no | `gen_random_uuid()` | Identificador; es el valor del enlace `/start <lavadero_id>` (BR-19). |
| `nombre` | varchar(120) | no | — | Nombre del establecimiento (SPEC-009). |
| `zona_horaria` | varchar(64) | no | `America/Bogota` | Zona IANA; todas las fechas se muestran y validan en ella. |
| `puestos` | integer | no | 1 | Capacidad simultánea, igual en todas las franjas (BR-23, SPEC-012). |
| `min_anticipacion_horas` | integer | no | 2 | Anticipación mínima para reservar (BR-14). |
| `max_anticipacion_dias` | integer | no | 30 | Anticipación máxima para reservar (BR-14). |
| `limite_cambio_horas` | integer | no | 2 | Antelación mínima (inclusiva) para que el cliente modifique o cancele (DEC-056). |
| `aviso_1_horas` | integer | no | 24 | Horas antes de la cita del `recordatorio_1` (BR-15). |
| `aviso_2_horas` | integer | no | 1 | Horas antes de la cita del `recordatorio_2` (BR-15). |

La fila del lavadero también es el **cerrojo** de ADR-002: `reservas` y `ConfigurarPuestos` la bloquean con
`SELECT … FOR UPDATE`.

### `horario_atencion` — dueño: `configuracion`

| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| `id` | uuid | no | Identificador. |
| `lavadero_id` | uuid (FK `lavadero`) | no | Lavadero. |
| `dia_semana` | integer | no | 0 = lunes … 6 = domingo (P0-05). |
| `apertura` | time | no | Inicio del tramo. |
| `cierre` | time | no | Fin del tramo (> apertura). |

Sin unicidad por día: admite varios tramos por día (P09-04); un día sin filas está cerrado. Al guardar se reemplaza
la semana completa (`DELETE` + `INSERT` en `configuracion/infrastructure/sql.py`).

### `usuario` — dueño: `identidad_acceso`

| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| `id` | uuid | no | Identificador. |
| `telegram_id` | bigint | no | ID de la cuenta de Telegram; único. |
| `nombre` | varchar(120) | no | Nombre normalizado; global para todos los lavaderos (P15-03). Al vincular un empleado sin perfil se guarda `Empleado <telegram_id>` (P13-01). |

### `membresia` — dueño: `identidad_acceso`

| Columna | Tipo | Nulo | Defecto | Descripción |
|---|---|---|---|---|
| `id` | uuid | no | — | Identificador; lo referencian reservas e historial. |
| `usuario_id` | uuid (FK `usuario`) | no | — | Usuario. |
| `lavadero_id` | uuid (FK `lavadero`) | no | — | Lavadero. |
| `rol` | varchar(20) | no | — | `cliente`, `empleado` o `administrador`. Vincular a un cliente como empleado cambia el rol en la misma fila (DEC-018, P13-02). |
| `activo` | boolean | no | true | Una membresía inactiva pierde el acceso en la siguiente operación (AC-013-02). |

### `servicio` — dueño: `catalogo`

| Columna | Tipo | Nulo | Defecto | Descripción |
|---|---|---|---|---|
| `id` | uuid | no | — | Identificador. |
| `lavadero_id` | uuid (FK `lavadero`) | no | — | Lavadero. |
| `nombre` | varchar(120) | no | — | Sin unicidad (DEC-022). |
| `descripcion` | text | sí | — | Opcional, ≤ 1000 en el dominio (DEC-021). |
| `duracion_min` | integer | no | — | Minutos (> 0, ≤ 1440 en el dominio); define `ceil(duración/30)` franjas (BR-16). |
| `activo` | boolean | no | true | Desactivar no cancela reservas futuras (DEC-016). |

### `tipo_vehiculo` — dueño: `catalogo`

| Columna | Tipo | Nulo | Defecto | Descripción |
|---|---|---|---|---|
| `id` | uuid | no | — | Identificador. |
| `lavadero_id` | uuid (FK `lavadero`) | no | — | Lavadero. |
| `nombre` | varchar(120) | no | — | Sin unicidad (DEC-025). |
| `activo` | boolean | no | true | Reactivable (DEC-029). |

### `tarifa` — dueño: `catalogo`

| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| `id` | uuid | no | Identificador. |
| `lavadero_id` | uuid (FK `lavadero`) | no | Lavadero. |
| `servicio_id` | uuid (FK `servicio`) | no | Servicio. |
| `tipo_vehiculo_id` | uuid (FK `tipo_vehiculo`) | no | Tipo de vehículo. |
| `precio` | numeric(12,2) | no | Entero en COP en el dominio, > 0 y ≤ 10.000.000 (DEC-024). |

No se eliminan (DEC-026); un par sin fila no se puede reservar (BR-24).

### `reserva` — dueño: `reservas` (lectura también desde `consultas`)

| Columna | Tipo | Nulo | Defecto | Descripción |
|---|---|---|---|---|
| `id` | uuid | no | — | Identificador; nunca se muestra al cliente (DEC-055). |
| `lavadero_id` | uuid (FK `lavadero`) | no | — | Lavadero. |
| `cliente_membresia_id` | uuid (FK `membresia`) | no | — | Dueño de la reserva. |
| `servicio_id` | uuid (FK `servicio`) | no | — | Servicio. |
| `tipo_vehiculo_id` | uuid (FK `tipo_vehiculo`) | no | — | Tipo de vehículo. |
| `inicio` | timestamptz | no | — | Inicio, alineado a 30 min en la zona del lavadero. |
| `fin` | timestamptz | no | — | `inicio + franjas × 30 min` (DEC-041). |
| `franjas` | integer | no | — | `ceil(duración/30)` al crear. |
| `duracion_minutos` | integer | sí | — | Duración del servicio copiada al crear (0002). Filas previas se rellenaron con `franjas * 30`; la lectura usa `COALESCE`. |
| `precio` | numeric(12,2) | no | — | Precio de la tarifa copiado al crear (DEC-034). |
| `estado` | varchar(20) | no | `confirmada` | `confirmada`, `en atencion`, `finalizada`, `cancelada` (Enum `EstadoReserva`, BR-13). Ocupan cupo `confirmada` y `en atencion`. |
| `observaciones` | text | sí | — | Opcionales, ≤ 300 en el dominio (DEC-036). |
| `clave_idempotencia` | varchar(100) | no | — | Token generado al preparar el resumen (DEC-031). |

### `historial_estado` — dueño: `reservas` (lectura también desde `consultas`)

| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| `id` | uuid | no | Identificador. |
| `reserva_id` | uuid (FK `reserva`) | no | Reserva. |
| `lavadero_id` | uuid (FK `lavadero`) | no | Lavadero. |
| `estado_anterior` | varchar(20) | sí | NULL en el alta de la reserva (P0-06). |
| `estado_nuevo` | varchar(20) | no | Estado resultante; una modificación de fecha se registra `confirmada → confirmada` (DEC-061). |
| `responsable_membresia_id` | uuid (FK `membresia`) | no | Quién hizo el cambio (BR-07). |
| `fecha` | timestamptz | no | Hora del reloj inyectado. |

No guarda la fecha anterior de una modificación (P04-01) ni el rol del responsable (causa de BUG-014-01).

### `recordatorio` — dueño: `notificaciones`

| Columna | Tipo | Nulo | Defecto | Descripción |
|---|---|---|---|---|
| `id` | uuid | no | — | Identificador. |
| `lavadero_id` | uuid (FK `lavadero`) | no | — | Lavadero; el job compone el aviso con él (DEC-085). |
| `reserva_id` | uuid (FK `reserva`) | no | — | Reserva. |
| `tipo` | varchar(30) | no | — | `confirmacion`, `recordatorio_1`, `recordatorio_2`, `cambio`, `cancelacion` (DEC-080). |
| `programado_para` | timestamptz | no | — | Cuándo enviarlo; al reclamar se corre 60 s (arriendo y reintento). |
| `estado` | varchar(20) | no | `pendiente` | `pendiente`, `enviado`, `fallido`, `anulado` (DEC-080). |
| `intentos` | integer | no | 0 | Se suma al reclamar; máximo 3 (DEC-083). |
| `enviado_en` | timestamptz | sí | — | Hora del envío exitoso. |

## 4. Componentes

Puertos = `Protocol` de `application/puertos.py`; adaptadores = clases de `infrastructure/sql.py` (o de la interfaz
cuando el adaptador necesita `telegram`). Fachada = la `*Api` que compone `bootstrap/container.py`.

| Módulo | Responsabilidad | Puertos (salida) | Adaptadores | Fachada / casos de uso principales | Tablas | SPEC que cubre |
|---|---|---|---|---|---|---|
| `shared` | Kernel común sin dependencias del proyecto. | `Clock` | `RelojSistema` (`RelojFalso` para pruebas) | `Contexto`, `Rol`, errores de dominio, `Pagina`, `paginar_texto` | — | transversal |
| `identidad_acceso` | Usuarios, membresías, registro por enlace, `/miid`, empleados y autorización por rol y lavadero; modo demo. | `UsuarioRepo`, `MembresiaRepo`, `LavaderoLectura`, `IdentidadUoW` | `UsuarioSql`, `MembresiaSql`, `LavaderoPorApi` (delegando en `configuracion.ExisteLavadero`), `IdentidadUowSql`, `MembresiaDemoSql` | `IdentidadApi`: `IniciarBot`, `RegistrarCliente`, `ResolverContexto`, `ObtenerMiId`, `Autorizacion`, `VincularEmpleado`, `DesactivarEmpleado`, `ListarEmpleados`, `LecturaIdentidad`; `CambiarRolDemo` | `usuario`, `membresia` | 015, 013 |
| `configuracion` | Datos del lavadero, horario semanal, reglas de anticipación y avisos, puestos; lectura para otros módulos. | `ConfiguracionRepo`, `ConfiguracionUoW` | `ConfiguracionSql`, `ConfiguracionUowSql` | `ConfiguracionApi`: `VerConfiguracion`, `ActualizarDatosLavadero`, `ConfigurarHorario`, `ConfigurarReglas`, `ConfigurarPuestos`; `LecturaConfiguracionApi` (`ExisteLavadero`, `ConsultarConfiguracion`) | `lavadero`, `horario_atencion` | 009, 012 (puestos) |
| `catalogo` | Servicios (con duración), tipos de vehículo y tarifas; lectura del par servicio + tipo + tarifa. | `ServicioRepo`, `TipoVehiculoRepo`, `TarifaRepo`, `CatalogoUoW` | `ServicioSql`, `TipoVehiculoSql`, `TarifaSql`, `CatalogoUowSql` | `CatalogoApi`: crear, editar, activar, desactivar, ver y listar servicios y tipos; `DefinirTarifa`, `ConsultarTarifasServicio`; `ConsultarCatalogo` (lectura) | `servicio`, `tipo_vehiculo`, `tarifa` | 010, 011, 001 (lectura), 012 (duración) |
| `reservas` | Núcleo: franjas y disponibilidad, crear, modificar y cancelar (cliente y administrador), estados y transiciones, idempotencia, bloqueo del lavadero, historial, agenda, sobrecupo, lectura para avisos. | `ReservaRepo`, `ReservasUoW` | `ReservaSql`, `ReservasUowSql` | `ReservasApi`: `ConsultarFranjasLibres`, `PrepararReserva`, `ConfirmarReserva`, `ConsultarDisponibilidadServicio`, `SugerirFechasConCupo`, `ListarMisReservas`, `ObtenerMiReserva`, `Preparar/ConfirmarModificacion`, `Preparar/ConfirmarCancelacion` (también con `POLITICA_ADMINISTRADOR`), `ConsultarAgenda`, `ObtenerReservaDeAgenda`, `CambiarEstadoReserva`, `ConsultarSobrecupo`, `ObtenerReservaParaAviso` | `reserva`, `historial_estado` (bloquea `lavadero`) | 002, 003, 004, 006, 007 (núcleo), 008, 012 (sobrecupo) |
| `atencion` | Fachada del empleado sobre `reservas` (sin dominio ni infraestructura propios). | — | — | `AtencionApi`: `IniciarAtencion`, `FinalizarAtencion` (compuesta pero no usada por Telegram, P07-10) | — | 007 |
| `notificaciones` | Outbox de avisos: programar, reprogramar o anular; job que reclama, envía y registra. | `RecordatorioRepo`, `NotificacionesUoW`, `EnviadorMensajes` | `RecordatorioSql`, `NotificacionesUowSql`; `EnviadorTelegram` en `interfaces/telegram/avisos.py` | `NotificacionesApi`: `AlConfirmar`, `AlModificar`, `AlCancelar`, `ReclamarPendientes`, `RegistrarResultado`; `ProcesarPendientes` y `ejecutar_periodicamente` (`bucle.py`) | `recordatorio` | 005 |
| `consultas` | Reportes de solo lectura (resumen con cuatro secciones). | `ReportesRepo`, `ReportesUoW` | `ReportesSql`, `ReportesUowSql` | `ConsultasApi`: `GenerarReporte`, `PeriodoRapido` | lee `reserva`, `historial_estado`, `membresia`, `servicio` | 014 |
| `interfaces/telegram` | Adaptador de entrada: comandos, teclados inline, conversaciones, paginación, textos y errores; arranque del job de avisos. | — | Handlers por área (`handlers/*.py`), `mensajes.py`, `teclados.py`, `emojis.py`, `errores.py`, `avisos.py` | `crear_aplicacion`, `ejecutar_polling` | — | todas (BR-11) |
| `bootstrap` | Configuración (`.env`), engine y composición manual de dependencias; punto de entrada. | — | `Config` (pydantic-settings), `crear_engine` | `componer()`, `python -m src.bootstrap` | — | transversal |

Herramienta de carga inicial: `backend/scripts/seed_lavadero.py` inserta un `lavadero` (con los valores por defecto
de la tabla), el `usuario` del administrador (o lo reutiliza por `telegram_id`) y su `membresia` de
`administrador`. No carga horario, servicios, tipos ni tarifas: se configuran desde el bot.
