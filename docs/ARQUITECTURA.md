# Informe de evaluación de arquitectura

> **Documento generado por IA** (Architecture Agent) a partir de las fuentes indicadas: es una recomendación técnica **pendiente de aprobación humana**, no una decisión del equipo.

- **Fecha:** 2026-11-14 23:23 (informe original del agente) · versión corregida: 2026-11-14
- **Fuente de requisitos:** contexto transversal + 15 SPEC: SPEC-001, SPEC-002, SPEC-003, SPEC-004, SPEC-005, SPEC-006, SPEC-007, SPEC-008, SPEC-009, SPEC-010, SPEC-011, SPEC-012, SPEC-013, SPEC-014, SPEC-015
- **Arquitectura propuesta:** Monolito modular
- **Veredicto:** Adecuada, con ajustes
- **Arquitectura sugerida:** Monolito modular + Arquitectura hexagonal
- **Puntaje de la propuesta:** 5/5
- **Proveedor(es) LLM:** gemini

## Registro de correcciones a la salida del agente

> Esta versión incorpora la revisión crítica del estudiante, **asistida por Claude**, sobre el informe generado por el Architecture Agent. Los cambios siguen **pendientes de aprobación del estudiante** (Dylber Cabrera Fuentes); lo que el agente generó y no se tocó se conserva tal cual.

| # | Hallazgo en la salida del agente | Corrección aplicada | Secciones |
|---|---|---|---|
| 1 | Flechas invertidas: el dominio dependía de la infraestructura y los casos de uso iban directo a Telegram y a persistencia | Diagramas y dependencias rehechos: los casos de uso dependen de **puertos**; los adaptadores los implementan | Arquitectura sugerida, Dependencias, Diagramas |
| 2 | Estructura por capas globales, no por módulos | Estructura `modules/<modulo>/{domain,application,infrastructure}` con 7 módulos funcionales y regla de dependencias | Arquitectura sugerida, Estructura de carpetas, Componentes |
| 3 | BR-10 (envío duplicado) sin decisión | **ADR-007** de idempotencia | ADR, Decisiones de diseño |
| 4 | ADR-002 ambiguo ("SERIALIZABLE o FOR UPDATE") | Se elige un mecanismo: bloqueo de la fila del lavadero con `SELECT … FOR UPDATE` en una transacción | ADR-002 |
| 5 | Modelo de datos incompleto (sin recordatorios, sin usuario global vs. membresía, sin auditoría) | ER ampliado con atributos, unicidades y tabla de recordatorios | Diagrama ER |
| 6 | RNF-05 (carga de referencia) citado como si fuera la restricción de costo | Se cita la restricción de costo del estudiante; no es un RNF de las SPEC | Resumen, ADR-001, alternativas |
| 7 | Patrones Observer y Strategy sin un problema real | Se reemplazan por Outbox/polling y se descarta Strategy con justificación | Patrones |
| 8 | Trazabilidad con 11 de 22 historias; preguntas abiertas cortadas en SUG-006 | Trazabilidad completa (22/22) y los 30 SUG; matriz SPEC → módulo → ADR → pruebas | Trazabilidad, Preguntas abiertas |
| 9 | Preguntas "pendientes" ya resueltas por el propio ADR-002 | Respondidas con ADR-002 y ADR-008 (stack propuesto) | Preguntas pendientes |
| 10 | Webhook sin considerar el despliegue gratuito (el proceso se duerme y los recordatorios dejan de salir) | **ADR-005** revisado: long polling con proceso siempre activo para el MVP; webhook como evolución; riesgo RSK-05 | ADR-005, Riesgos |
| 11 | Escala inconsistente en la matriz ("Riesgo técnico" 1 = mejor, el resto 5 = mejor) | Escala normalizada (5 = mejor) | Matriz de decisión |
| 12 | 4 alternativas omitidas por el validador (capas, API-first, Clean Architecture, serverless) | Evaluación manual complementaria, marcada como no generada por el agente | Alternativas evaluadas |

**Pendiente de proceso:** el informe se generó con las 15 SPEC en estado borrador; al aprobar y congelar las SPEC debe regenerarse con el agente para conservar una ejecución limpia como evidencia.

## Resumen

**Veredicto:** Adecuada, con ajustes

**Resumen ejecutivo:** Se recomienda adoptar un Monolito modular complementado con principios de Arquitectura hexagonal internamente en los módulos. Esta combinación ofrece la simplicidad operativa indispensable para un único desarrollador con plazos de entrega cortos, permitiendo cumplir holgadamente con la carga de referencia (RNF-05), al tiempo que aísla de forma rigurosa la lógica de negocio frente a la interfaz de Telegram y el motor de persistencia.

**Justificación:** La selección de un monolito modular con enfoque hexagonal permite resolver de manera óptima los drivers arquitectónicos clave bajo las restricciones del proyecto. Facilita el control estricto de transacciones en la base de datos para garantizar la integridad bajo concurrencia (DRV-01, RNF-02, BR-16), centraliza la autorización estricta de roles por lavadero en el backend (DRV-02, DRV-03, BR-06), y mantiene los costos de infraestructura al mínimo para un entorno académico individual (restricción de costo del estudiante).

#### Aspectos a conservar de la arquitectura original
- Despliegue unificado de la aplicación backend para reducir la complejidad operativa y simplificar el pipeline de entrega del MVP.
- Organización del código basada en módulos funcionales claros correspondientes a las especificaciones del negocio (SPEC-001 a SPEC-015).
- Uso de almacenamiento relacional transaccional único para asegurar la integridad de los datos frente al último cupo (RNF-02, BR-16).

#### Ventajas de la recomendación
- Baja complejidad de infraestructura y despliegue, adaptada a los recursos limitados de un desarrollo individual y a la restricción de costo.
- Comunicación directa en memoria entre los módulos del sistema, facilitando la consistencia transaccional y el aislamiento por lavadero (BR-17).
- Aislamiento de la lógica de dominio frente a los adaptadores de entrada y salida, permitiendo probar robustamente las reglas de reserva sin depender del bot de Telegram.

#### Desventajas y costos
- Posible acoplamiento interno si no se establecen fronteras estrictas entre los módulos del monolito.
- Ligera sobrecarga inicial de diseño al incorporar puertos y adaptadores dentro de los módulos del monolito.

#### Riesgos
- Crecimiento desordenado de dependencias transversales entre módulos si el desarrollador no mantiene límites arquitectónicos claros.
- Posible cuello de botella en el rendimiento ante picos de concurrencia extremos si la base de datos no está debidamente indexada (RNF-02).

#### Próximos pasos
- Aprobar o ajustar los ADR-001 a ADR-008 (quedan en estado propuesta hasta que el estudiante los apruebe).
- Crear la estructura modular `modules/<modulo>/{domain,application,infrastructure}` y la regla de dependencias (verificable con `import-linter`).
- Diseñar el esquema relacional del diagrama ER con sus unicidades (BR-07, BR-10, BR-13) y el script de datos iniciales del lavadero.
- Implementar primero el núcleo de `reservas`: disponibilidad, bloqueo del lavadero, idempotencia y la prueba de concurrencia del último cupo (RNF-02, BR-10, BR-16, BR-22).

#### Preguntas pendientes
- ¿Qué gestor de base de datos relacional se empleará? → **Respondida:** PostgreSQL (ADR-002), por soporte de `SELECT … FOR UPDATE` y transacciones.
- ¿Qué framework se usará para cumplir 1.5 s (RNF-001-01)? → **Respondida como propuesta:** ADR-008. El tiempo se logra sobre todo con índices `(lavadero_id, inicio)` y transacciones cortas, no con la elección del framework.

#### Alternativas descartadas
| Estilo | Motivo (con ids) |
|---|---|
| Arquitectura orientada a eventos (EDA) | Se descarta porque la consistencia eventual introduce riesgos críticos de sobrecupo y fallos en la validación concurrente del último cupo, contraviniendo RNF-02, BR-10 y BR-16, además de añadir complejidad innecesaria para un único desarrollador. |
| SOA (orientada a servicios) | Se descarta por su elevado costo operativo y sobreingeniería en la gestión de un único bot de Telegram, lo cual incumple los plazos cortos del proyecto y añade latencia de red entre servicios que comprometería la meta de RNF-001-01 (argumento cualitativo, sin medición). |
| Microservicios | Se descarta debido a la complejidad excesiva de orquestación y transacciones distribuidas para un desarrollo individual, afectando el cumplimiento de RNF-02 y superando la restricción de costo (infraestructura gratuita). |

## Arquitectura sugerida

**Monolito modular + Arquitectura hexagonal** (hexagonal aplicada *dentro de cada módulo*, de forma ligera: un puerto por dependencia externa, sin una interfaz por clase).

| Patrones | Módulos funcionales |
|---|---|
| Repository<br>DTO<br>Inyección de dependencias (composición manual)<br>Outbox con polling (recordatorios)<br>Máquina de estados (tabla de transiciones BR-13) | `identidad_acceso` (SPEC-015, 013)<br>`configuracion` (SPEC-009, puestos de 012)<br>`catalogo` (SPEC-010, 011, 001, duración de 012)<br>`reservas` (SPEC-002, 003, 004, 008)<br>`atencion` (SPEC-007)<br>`notificaciones` (SPEC-005)<br>`consultas` (SPEC-006, 014)<br>+ adaptador de entrada Telegram |

**Regla de dependencias:** `interfaces/telegram → application → domain`. Los adaptadores de `infrastructure` implementan los puertos definidos en `application` (inversión de dependencias). Un módulo solo usa a otro mediante su interfaz de `application`; nunca importa su `infrastructure` ni su `domain` interno.

```text
backend/
  src/
    shared/                  # kernel compartido: contexto lavadero_id, reloj, errores, paginación
    modules/
      identidad_acceso/      # usuarios, membresías (rol por lavadero), registro por enlace, /miid, empleados, autorización
        domain/              # entidades y reglas puras (sin frameworks)
        application/         # casos de uso + puertos (repositorios, etc.)
        infrastructure/      # adaptadores SQL de este módulo
      configuracion/         # datos del lavadero, horarios, zona horaria, reglas de anticipación, puestos
      catalogo/              # servicios (con duración), tipos de vehículo, tarifas
      reservas/              # NÚCLEO: disponibilidad, crear/modificar/cancelar, estados, idempotencia, historial
      atencion/              # agenda del día y cambio de estado (usa reservas por su interfaz)
      notificaciones/        # outbox de recordatorios, envío, reintentos
      consultas/             # historial y reportes (solo lectura)
    interfaces/
      telegram/              # adaptador de entrada: comandos, teclados inline, paginación, DTOs
    bootstrap/               # composición de dependencias, configuración, arranque del job de recordatorios
  migrations/
  scripts/seed_lavadero.py   # carga inicial de lavadero y administrador (BR-17, BR-19)
  tests/
    unit/ integration/ concurrency/
```

```mermaid
flowchart LR
    TG[Telegram] --> IN[Adaptador de entrada Telegram]
    IN --> UC[Casos de uso por módulo]
    UC --> DOM[Dominio]
    UC --> P{{Puertos de salida}}
    REPO[Adaptador repositorios SQL] -.implementa.-> P
    NOTI[Adaptador notificador Telegram] -.implementa.-> P
    CLK[Adaptador reloj] -.implementa.-> P
    REPO --> DB[(PostgreSQL)]
    NOTI --> TGAPI[API de Telegram]
    JOB[Job de recordatorios] --> UC
```

## Paquete de arquitectura

### Architecture drivers (guía §7)
| Driver | Influencia |
|---|---|
| Integridad bajo concurrencia | Dos solicitudes sobre el último cupo nunca producen sobrecupo ni reservas duplicadas; disponibilidad = ceil(duración/30) franjas × puestos × horario de cierre. |
| Aislamiento por lavadero | Todo dato lleva lavadero_id; un solo bot; el cliente se asocia por enlace de inicio; un rol por usuario por lavadero. |
| Autorización en backend | Cada operación valida usuario, rol y lavadero en el backend; Telegram es solo interfaz. |
| Notificaciones y recordatorios programados | Recordatorios 24 h y 1 h antes (configurables), reprogramación/anulación al cambiar, supervivencia a reinicios, bot bloqueado y latencia ≤ 1 min. |
| Trazabilidad y auditoría | Responsable y fecha de cada cambio de estado de la reserva. |
| Restricciones de Telegram | Mensajes ≤ 4096 caracteres (paginación), botones inline, webhook o long polling. |
| Duplicados y reenvíos (BR-10) | La misma solicitud enviada dos veces crea una sola reserva (clave de idempotencia). |
| Despliegue y costo | Plataformas gratuitas o de código abierto; el proceso debe permanecer activo para enviar recordatorios (BR-15, RNF-005-03, RNF-06). |
| Configuración por lavadero | Zona horaria única por lavadero, tarifas por par servicio+vehículo y reglas configurables (anticipación 2 h–30 d, límite de cambios 2 h). |

### Atributos de calidad (§17)
- RNF-01 Seguridad: Los datos viajan cifrados (HTTPS/TLS 1.2+); cada operación valida usuario, rol y lavadero en el backend; no se registran credenciales ni datos personales en logs
- RNF-02 Integridad: Dos solicitudes concurrentes sobre el mismo cupo nunca producen reservas superpuestas ni exceden la capacidad (bloqueo o control de concurrencia)
- RNF-03 Compatibilidad: La interacción funciona en el cliente de Telegram móvil y de escritorio sin instalar otra aplicación
- RNF-04 Privacidad: Los datos personales del cliente (nombre, vehículo, historial) solo son accesibles al propio cliente y al personal autorizado de ese lavadero
- RNF-05 Carga de referencia: Los valores de rendimiento se miden con 50 usuarios concurrentes por lavadero y 1 000 reservas en la base de datos
- RNF-06 Disponibilidad: El servicio está disponible al menos el 99.5 % del tiempo (ventana mensual); la SPEC de reportes tiene su propio valor
- RNF-001-01 Rendimiento: La respuesta de la consulta de servicios y tarifas tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 (1.5 s (Modelo LLM (propuesta), 2026-11-14))
- RNF-002-01 Rendimiento: La respuesta de la consulta de disponibilidad tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 (1.5 s (Modelo LLM (propuesta), 2026-11-14))
- RNF-002-03 Actualización: La información mostrada por la consulta de disponibilidad se actualiza como máximo cada 1 minuto (1 minuto (Modelo LLM (propuesta), 2026-11-14))
- RNF-003-01 Rendimiento: La respuesta de la creación de reservas tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 (1.5 s (Modelo LLM (propuesta), 2026-11-14))
- RNF-004-01 Rendimiento: La respuesta de la modificación y cancelación de reservas tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 (1.5 s (Modelo LLM (propuesta), 2026-11-14))
- RNF-005-03 Latencia: El mensaje se entrega como máximo 1 minuto después del evento o de la hora programada (1 minuto (Modelo LLM (propuesta), 2026-11-14))

### Restricciones arquitectónicas (§8)
- Telegram es la única interfaz de usuario; ningún control crítico se confía al bot (BR-11).
- Un solo bot para todos los lavaderos; el cliente se asocia por enlace de inicio (BR-19).
- Todos los datos llevan lavadero_id y no hay super-administrador (BR-17).
- Mensajes de Telegram ≤ 4096 caracteres: listas paginadas (BR-21).
- Datos cifrados en tránsito (HTTPS/TLS 1.2+) y sin datos personales en logs (RNF-01).
- Carga de referencia: 50 usuarios concurrentes por lavadero y 1 000 reservas (RNF-05).
- Disponibilidad ≥ 99.5 % mensual (RNF-06).
- Costo: se prefieren plataformas gratuitas o de código abierto (restricción del estudiante; **no** es un RNF de las SPEC).
- Desarrollo individual con plazo corto: MVP con las SPEC Imprescindibles (SPEC-001…004, 007, 009…013, 015).

### Integraciones (§13)
- API de Telegram Bot (HTTPS POST)
- Base de datos relacional administrada (TCP / TLS)

### Actores externos (§13)
- API de Telegram Bot (gratuita)
- Base de datos relacional (plan gratuito / local)

### Interfaces (§13)
- Entrada de actualizaciones de Telegram: long polling saliente (MVP) o Webhook HTTPS /telegram (evolución), detrás del mismo puerto de entrada
- HTTPS a la API de Telegram — consumida por el servicio de notificaciones
- Conexión TCP a la Base de datos — consumida por el módulo de persistencia

### Decisiones de diseño (§14)
- Control de concurrencia: transacción corta que bloquea la fila del lavadero (`SELECT … FOR UPDATE`) antes de contar las reservas activas por franja e insertar la reserva (RNF-02, BR-10, BR-16) — ADR-002.
- Idempotencia: clave única por solicitud de reserva con índice único `(lavadero_id, clave_idempotencia)`; el segundo envío devuelve la reserva original (BR-10) — ADR-007.
- Inyección del `lavadero_id` en todas las consultas y entidades; el contexto del lavadero se resuelve en el borde y se pasa a los casos de uso (BR-17) — ADR-004.
- Validación obligatoria de usuario, rol y lavadero en cada petición antes de ejecutar un caso de uso (BR-06, BR-11) — ADR-004.
- Recordatorios y avisos mediante una tabla `recordatorio` (outbox) procesada por un job cada 30 s; se programan, reprograman o anulan en la **misma transacción** que modifica o cancela la reserva (BR-15, BR-09) — ADR-003.
- Reloj como puerto (`Clock`) para probar los límites de 2 h, 30 días y cierre sin depender de la hora real (BR-14, BR-22).
- Paginación de listas con botones inline cuando superan 4096 caracteres (BR-21) — ADR-006.

### Flujos técnicos (§13)
- Telegram → adaptador de entrada (long polling en el MVP) → autorización (usuario, rol, lavadero) → caso de uso del módulo → puerto de repositorio → adaptador SQL → PostgreSQL
- Administrador en Telegram → adaptador → caso de uso de `configuracion` o `catalogo` → repositorio → PostgreSQL
- Job de recordatorios (cada 30 s) → caso de uso de `notificaciones` → puerto de notificador → API de Telegram (HTTPS) → cliente de Telegram
- Empleado en Telegram → agenda → caso de uso de `atencion` → repositorio → PostgreSQL

### Dependencias (§13)
- Adaptador de entrada Telegram → Casos de uso (`application`) de cada módulo
- Casos de uso → Dominio del mismo módulo
- Casos de uso → Puertos de salida (repositorio, notificador, reloj) definidos en `application`
- Adaptadores de `infrastructure` → Puertos que implementan (inversión de dependencias)
- Módulo → otro módulo: solo a través de su interfaz de `application`
- Adaptador de repositorios → PostgreSQL; adaptador de notificador → API de Telegram (HTTPS)

### Patrones de diseño y justificación (§15)
| Patrón | Problema que resuelve | Aplicación en el proyecto |
|---|---|---|
| Repository (puerto + adaptador) | Acoplar las reglas de reserva a SQL y al ORM impide probarlas sin base de datos. | Un puerto por agregado (reserva, servicio, usuario…) en `application`; adaptador SQL en `infrastructure`. |
| DTO | Exponer entidades de dominio o modelos de BD hacia Telegram. | Datos de entrada/salida de los casos de uso hacia el adaptador de Telegram. |
| Inyección de dependencias | Casos de uso acoplados a implementaciones concretas, difíciles de probar. | Composición manual en `bootstrap/` (sin contenedor de DI). |
| Outbox con polling | Enviar recordatorios que sobrevivan a un reinicio y se reprogramen o anulen con la reserva (BR-15, RSK-02). | Tabla `recordatorio` + job que sondea pendientes con `FOR UPDATE SKIP LOCKED`. *Reemplaza al Observer propuesto por el agente.* |
| Máquina de estados (tabla de transiciones) | Evitar transiciones inválidas de la reserva (BR-13). | Tabla permitida: confirmada→en atención→finalizada y confirmada→cancelada, validada en el dominio. |
| *Strategy — descartado* | El agente lo propuso para "variaciones por lavadero", pero esas variaciones son **datos de configuración** (horarios, anticipación, tarifas), no algoritmos intercambiables. | No se usa; se evita sobreingeniería. |

### Matriz de decisión (§10)
> Escala normalizada: **5 = mejor** en todos los criterios. En la salida original del agente, "Riesgo técnico" usaba 1 = mejor (2/5 → 1/5); aquí se invirtió (6 − x) para ser consistente. "Complejidad" se lee como simplicidad operativa.

| Criterio | Propuesta | Recomendada | Comentario |
|---|---|---|---|
| Mantenibilidad | 4/5 | 5/5 | Hexagonal dentro de módulos aísla el dominio. |
| Escalabilidad | 3/5 | 3/5 | Suficiente para el MVP y la carga RNF-05 (50 usuarios por lavadero, 1 000 reservas). |
| Simplicidad operativa | 5/5 | 4/5 | Un solo despliegue; los puertos añaden algo de indirección. |
| Seguridad | 4/5 | 5/5 | Autorización centralizada en backend para cada operación (BR-05, BR-06). |
| Integración | 4/5 | 4/5 | Adaptadores limpios para Telegram y PostgreSQL. |
| Tiempo | 5/5 | 5/5 | Compatible con el plazo corto del MVP. |
| Riesgo técnico (5 = menor riesgo) | 4/5 | 5/5 | Se evitan sistemas distribuidos; el riesgo restante es la concurrencia, mitigada con ADR-002. |
| Testabilidad | 4/5 | 5/5 | Las reglas BR-16, BR-22 y BR-14 se prueban sin BD ni Telegram. |
| Observabilidad | 3/5 | 4/5 | Historial de estados (BR-07) y logs sin datos personales (RNF-01). |

### Estructura de carpetas del backend
Ver la estructura modular en la sección **Arquitectura sugerida** (`modules/<modulo>/{domain,application,infrastructure}` + `interfaces/telegram` + `shared` + `bootstrap`).

### Diagrama conceptual (§13)
```text
[Cliente / Empleado / Administrador en Telegram]
        --> [Adaptador de entrada Telegram (long polling en el MVP)]
        --> [Autorización: usuario, rol, lavadero]
        --> [Casos de uso del módulo] --> [Dominio]
[Casos de uso] --> (Puertos de salida) <-- implementados por --> [Repositorios SQL | Notificador Telegram | Reloj]
[Repositorios SQL] --> [(PostgreSQL)]
[Job de recordatorios cada 30 s] --> [Caso de uso de notificaciones] --> [Notificador] --> [API de Telegram]
```

### Diagrama de entidades y relaciones (Mermaid)
Todas las tablas de negocio llevan `lavadero_id` (BR-17). La ocupación por franja **no** se almacena: se calcula contando reservas activas que se solapan, bajo el bloqueo del lavadero (ADR-002).

```mermaid
erDiagram
    LAVADERO {
        uuid id PK
        string nombre
        string zona_horaria
        int puestos
        int min_anticipacion_horas
        int max_anticipacion_dias
        int limite_cambio_horas
        int aviso_1_horas
        int aviso_2_horas
    }
    HORARIO_ATENCION {
        uuid id PK
        uuid lavadero_id FK
        int dia_semana
        time apertura
        time cierre
    }
    USUARIO {
        uuid id PK
        bigint telegram_id UK
        string nombre
    }
    MEMBRESIA {
        uuid id PK
        uuid usuario_id FK
        uuid lavadero_id FK
        string rol
        boolean activo
    }
    SERVICIO {
        uuid id PK
        uuid lavadero_id FK
        string nombre
        string descripcion
        int duracion_min
        boolean activo
    }
    TIPO_VEHICULO {
        uuid id PK
        uuid lavadero_id FK
        string nombre
        boolean activo
    }
    TARIFA {
        uuid id PK
        uuid lavadero_id FK
        uuid servicio_id FK
        uuid tipo_vehiculo_id FK
        decimal precio
    }
    RESERVA {
        uuid id PK
        uuid lavadero_id FK
        uuid cliente_membresia_id FK
        uuid servicio_id FK
        uuid tipo_vehiculo_id FK
        timestamptz inicio
        timestamptz fin
        int franjas
        decimal precio
        string estado
        string observaciones
        string clave_idempotencia
    }
    HISTORIAL_ESTADO {
        uuid id PK
        uuid reserva_id FK
        uuid lavadero_id FK
        string estado_anterior
        string estado_nuevo
        uuid responsable_membresia_id FK
        timestamptz fecha
    }
    RECORDATORIO {
        uuid id PK
        uuid lavadero_id FK
        uuid reserva_id FK
        string tipo
        timestamptz programado_para
        string estado
        int intentos
        timestamptz enviado_en
    }
    LAVADERO ||--o{ HORARIO_ATENCION : "define"
    LAVADERO ||--o{ MEMBRESIA : "tiene"
    USUARIO ||--o{ MEMBRESIA : "participa"
    LAVADERO ||--o{ SERVICIO : "ofrece"
    LAVADERO ||--o{ TIPO_VEHICULO : "define"
    SERVICIO ||--o{ TARIFA : "tiene"
    TIPO_VEHICULO ||--o{ TARIFA : "aplica"
    MEMBRESIA ||--o{ RESERVA : "realiza"
    SERVICIO ||--o{ RESERVA : "incluye"
    TIPO_VEHICULO ||--o{ RESERVA : "usa"
    RESERVA ||--o{ HISTORIAL_ESTADO : "registra"
    RESERVA ||--o{ RECORDATORIO : "programa"
```

**Unicidades e integridad clave:** `MEMBRESIA(usuario_id, lavadero_id)` única (un rol por lavadero, DEC-018); `TARIFA(servicio_id, tipo_vehiculo_id)` única (BR-24); `RESERVA(lavadero_id, clave_idempotencia)` única (BR-10); `USUARIO.telegram_id` único; checks de `precio > 0`, `duracion_min > 0`, `puestos > 0`.

### Diagrama de secuencia (Mermaid)
```mermaid
sequenceDiagram
    participant TG as Telegram
    participant IN as Adaptador Telegram
    participant UC as Caso de uso Reservar
    participant BD as PostgreSQL
    TG->>IN: confirmar reserva (servicio, vehículo, fecha, franja, clave)
    IN->>UC: DTO con usuario y lavadero
    UC->>UC: autorizar (rol cliente en ese lavadero)
    UC->>BD: BEGIN + SELECT lavadero FOR UPDATE
    UC->>BD: ¿existe reserva con la clave? (idempotencia)
    alt clave ya usada
        BD-->>UC: reserva original
        UC-->>TG: misma confirmación (sin duplicar)
    else clave nueva
        UC->>UC: validar tarifa (BR-24), ventana 2 h–30 d (BR-14), horario y cierre (BR-22)
        UC->>BD: contar reservas activas por franja (BR-16)
        alt hay cupo en todas las franjas
            UC->>BD: INSERT reserva + historial + recordatorios; COMMIT
            UC-->>TG: reserva confirmada
        else sin cupo
            UC->>BD: ROLLBACK
            UC-->>TG: franja no disponible, ofrece otras
        end
    end
```

### Diagrama de arquitectura por módulos (Mermaid)
```mermaid
flowchart TD
    TG[Telegram] --> IN[interfaces/telegram]
    subgraph Backend [Monolito modular]
        IN --> IDA[identidad_acceso]
        IN --> CFG[configuracion]
        IN --> CAT[catalogo]
        IN --> RES[reservas]
        IN --> ATE[atencion]
        IN --> CON[consultas]
        ATE --> RES
        RES --> CFG
        RES --> CAT
        RES --> NOT[notificaciones]
        CON --> RES
        JOB[job recordatorios] --> NOT
    end
    RES --> DB[(PostgreSQL)]
    CFG --> DB
    CAT --> DB
    IDA --> DB
    NOT --> DB
    NOT --> TGAPI[API de Telegram]
```
Las flechas entre módulos indican uso a través de la interfaz de `application`; cada módulo accede a la BD mediante sus propios adaptadores.

### Componentes y responsabilidades (§13)
| Módulo | Responsabilidad | SPEC | Frontera |
|---|---|---|---|
| `interfaces/telegram` | Recibe actualizaciones, comandos y botones inline; traduce a DTOs; pagina listas; no contiene lógica de negocio ni acceso a datos. | todas | Entra: actualizaciones de Telegram. Sale: DTOs a los casos de uso. |
| `identidad_acceso` | Usuarios, membresías (un rol por lavadero), registro por enlace de inicio, `/miid`, vinculación y desactivación de empleados; servicio de autorización por rol y lavadero. | 015, 013 | Expone `autorizar(usuario, lavadero, permiso)` a los demás módulos. |
| `configuracion` | Datos del lavadero, horarios, zona horaria, reglas de anticipación y recordatorios, número de puestos con advertencia de sobrecupo. | 009, 012 (puestos) | Expone parámetros de reserva y horarios. |
| `catalogo` | Servicios con duración, tipos de vehículo, tarifas; desactivar sin afectar reservas futuras; consulta del catálogo y de tarifas. | 010, 011, 001, 012 (duración) | Expone servicios, duración y tarifa por par. |
| `reservas` | **Núcleo:** disponibilidad (`ceil(duración/30)`, cierre, capacidad), crear, modificar y cancelar (cliente y administrador), máquina de estados, idempotencia, bloqueo del lavadero, historial de estados. | 002, 003, 004, 008 | Entra: casos de uso. Sale: eventos para notificaciones. |
| `atencion` | Agenda del día (confirmadas y en atención), detalle y cambio de estado por el empleado. | 007 | Usa `reservas` para validar y registrar la transición. |
| `notificaciones` | Outbox de recordatorios y avisos, envío por Telegram, reintentos y bot bloqueado. | 005 | Entra: programación desde `reservas`. Sale: HTTP a la API de Telegram. |
| `consultas` | Historial del cliente y reportes (solo lectura, paginados). | 006, 014 | Solo lectura sobre datos de `reservas`. |

### ADR — ADR-001: Estilo arquitectónico: Monolito modular + Arquitectura hexagonal (propuesta)
- **Contexto:** El proyecto requiere un plazo corto de desarrollo individual, integridad estricta bajo concurrencia sobre el último cupo (RNF-02, BR-16), aislamiento por lavadero (BR-17) y costo mínimo de infraestructura (restricción del estudiante).
- **Problema:** ¿Qué estilo equilibra la baja complejidad operativa de un único desarrollador con integridad transaccional y separación de responsabilidades?
- **Alternativas consideradas:**
- Monolito modular con enfoque hexagonal (propuesta)
- Microservicios distribuidos (descartada por complejidad operativa y consistencia distribuida)
- Arquitectura orientada a eventos (descartada como estilo principal por dificultar la consistencia estricta del último cupo; se usa solo un outbox para notificaciones)
- **Decisión:** Monolito modular (módulos por funcionalidad, ver estructura) con separación hexagonal dentro de cada módulo, en un único despliegue.
- **Justificación:** Transacciones ACID nativas garantizan que no haya sobrecupos (RNF-02, BR-16); la autorización centralizada en backend cumple BR-05 y BR-06; la operación de un solo proceso reduce la carga para un desarrollador.
- **Consecuencias positivas:** control transaccional estricto; despliegue y mantenimiento simples; reglas de dominio probables sin Telegram ni BD.
- **Consecuencias negativas:** escalabilidad limitada a un nodo; acoplamiento físico en un mismo proceso (mitigado con la regla de dependencias entre módulos).
- **Supuestos:** 50 usuarios concurrentes por lavadero (RNF-05) caben en una instancia estándar; existe una base relacional con bloqueos transaccionales.
- **Evidencia:** evaluación 5/5 en la matriz para el monolito modular (salida del agente, con escala normalizada).
- **Ids que lo motivan:** SPEC-003, BR-16, BR-17, RNF-02, RNF-05
- **Estado:** propuesta — pendiente de aprobación.

### Otras decisiones (ADR, estado propuesta)
| ADR | Decisión | Ids |
|---|---|---|
| ADR-002 Base de datos y control de concurrencia | PostgreSQL. Cada reserva, modificación y cancelación se ejecuta en una transacción corta que bloquea la fila del lavadero con `SELECT … FOR UPDATE`, cuenta las reservas activas por franja y confirma o rechaza. Se **descarta SERIALIZABLE** por exigir reintentos; la serialización por lavadero basta para 50 usuarios concurrentes (RNF-05). Alternativa equivalente: `pg_advisory_xact_lock` por lavadero y fecha. | RNF-02, BR-10, BR-16, BR-22, SPEC-003, RNF-05 |
| ADR-003 Recordatorios (outbox) | Tabla `recordatorio` persistida en PostgreSQL y un job que cada 30 s toma los pendientes vencidos con `FOR UPDATE SKIP LOCKED`, los envía y marca el resultado. Se programan, reprograman o anulan en la misma transacción que modifica o cancela la reserva. Bot bloqueado → estado `fallido` sin afectar la reserva. Cumple la latencia de 1 minuto. | BR-15, BR-09, SPEC-005, RNF-005-03 |
| ADR-004 Multi-tenencia y autorización | `lavadero_id` en todas las tablas de negocio; la autorización valida usuario, rol (membresía) y lavadero en cada caso de uso, no en el adaptador de Telegram. Un rol por usuario por lavadero. | BR-06, BR-17, BR-19, BR-05, RNF-04, SPEC-015 |
| ADR-005 Integración con Telegram | **MVP: long polling** con proceso siempre activo (evita exponer una URL pública y los problemas de planes gratuitos que duermen el proceso). **Evolución: webhook HTTPS**, detrás del mismo puerto de entrada. Enlace de inicio `/start <lavadero_id>` para asociar al cliente. | BR-11, BR-19, RNF-03, SPEC-015, RNF-01, RNF-06 |
| ADR-006 Paginación | Lotes acotados con botones inline (anterior/siguiente) para listas que superen 4096 caracteres. | BR-21, SPEC-006, SPEC-007, SPEC-014, RNF-03 |
| ADR-007 Idempotencia de reservas | Al mostrar la confirmación se genera una clave de solicitud; la reserva se inserta con índice único `(lavadero_id, clave_idempotencia)`. Un segundo envío con la misma clave devuelve la reserva original en lugar de crear otra. Complementa el bloqueo de ADR-002 (que evita el sobrecupo de solicitudes *distintas*). | BR-10, BR-08, SPEC-003, AC-003-02 |
| ADR-008 Stack tecnológico (propuesta a validar) | Python 3.12; librería asíncrona de Telegram (`python-telegram-bot` o `aiogram`); SQLAlchemy 2 + Alembic; PostgreSQL; `pytest` (con pruebas de concurrencia); `import-linter` para la regla de dependencias; Docker Compose para PostgreSQL local. Elegido por coherencia con el stack del estudiante y por costo; **el estudiante debe confirmar o cambiar**. | RNF-05, RNF-01, restricción de costo |

### Riesgos de la arquitectura
| Id | Riesgo | Severidad | Mitigación | Ids |
|---|---|---|---|---|
| RSK-01 | Competencia concurrente sobre el último cupo generando superposición de reservas. | alta | Bloqueo de la fila del lavadero en transacción corta (ADR-002) y prueba de concurrencia automatizada. | RNF-02, BR-16 |
| RSK-02 | Pérdida de recordatorios tras un reinicio del servidor. | alta | Outbox persistido en BD y job que retoma pendientes al arrancar (ADR-003). | BR-15, SPEC-005 |
| RSK-03 | Bot bloqueado por el usuario: no se entregan confirmaciones ni recordatorios. | media | Capturar el error de Telegram y marcar `fallido` sin romper la transacción principal. | BR-15, RNF-005-03 |
| RSK-04 | Incumplir 1.5 s bajo la carga de referencia. | media | Índices `(lavadero_id, inicio)` y transacciones cortas; medir con la carga RNF-05. | RNF-05, RNF-002-01 |
| RSK-05 | Hosting gratuito que suspende el proceso: no salen los recordatorios y se rompe el RNF-06. | alta | Proceso siempre activo (long polling, ADR-005); verificar la plataforma antes de la demo; en la demo usar recordatorios con tiempos cortos. | RNF-06, RNF-005-03, BR-15 |
| RSK-06 | Doble envío por reintentos de Telegram o doble clic crea reservas duplicadas. | media | Clave de idempotencia (ADR-007). | BR-10, AC-003-02 |
| RSK-07 | Acoplamiento entre módulos que erosione la modularidad. | media | Regla de dependencias verificada con `import-linter` en las pruebas. | ADR-001 |

### Trazabilidad (§18)
- HU-C01 → RF-001-01 → AC-001-01 · Consultar el catálogo de servicios del lavadero con su descripción
- HU-C02 → RF-001-02 → AC-001-02, AC-001-03 · Ver la duración de un servicio y su precio según el tipo de vehículo
- HU-C03 → RF-002-01 → AC-002-01, AC-002-02 · Consultar fechas y franjas horarias disponibles para un servicio
- HU-C04 → RF-003-01 → AC-003-01, AC-003-02, AC-003-03, AC-003-04, AC-003-05 · Solicitar una reserva eligiendo tipo de vehículo, servicio, fecha y franja, validando que la fecha esté entre 2 horas y 30 días de anticipación, y agregando observaciones opcionales
- HU-C05 → RF-004-01 → AC-004-01, AC-004-02, AC-004-03, AC-004-04, AC-004-05 · Modificar la fecha u hora de una reserva existente
- HU-C06 → RF-004-02 → AC-004-06, AC-004-07, AC-004-08 · Cancelar una reserva
- HU-C07 → RF-005-01 → AC-005-01, AC-005-02, AC-005-03, AC-005-04 · Recibir por Telegram la confirmación, los recordatorios y los avisos de cambio o cancelación de la reserva
- HU-C08 → RF-006-01 → AC-006-01, AC-006-02 · Consultar el historial de sus reservas y servicios realizados
- HU-C09 → RF-015-01 → AC-015-01, AC-015-02, AC-015-03, AC-015-04 · Identificarme y registrarme con mi cuenta de Telegram para acceder a mis reservas
- HU-E01 → RF-007-01 → AC-007-01 · Consultar la agenda de reservas del día
- HU-E02 → RF-007-02 → AC-007-02 · Ver el detalle de una reserva (cliente, vehículo, servicio y observaciones)
- HU-E03 → RF-007-03 → AC-007-03, AC-007-04, AC-007-05, AC-007-06 · Actualizar el estado del servicio que está atendiendo hasta finalizarlo
- HU-A01 → RF-009-01 → AC-009-01, AC-009-02 · Configurar los datos del establecimiento, los días y los horarios de atención
- HU-A02 → RF-010-01 → AC-010-01 · Gestionar el catálogo de servicios (crear, editar, desactivar)
- HU-A03 → RF-011-01 → AC-011-01 · Gestionar los tipos de vehículo (crear, editar, desactivar)
- HU-A04 → RF-011-02 → AC-011-02, AC-011-03 · Definir las tarifas por tipo de vehículo y servicio
- HU-A05 → RF-012-01 → AC-012-01, AC-012-02 · Definir la duración estimada de cada servicio
- HU-A06 → RF-012-02 → AC-012-03, AC-012-04 · Configurar el número de puestos del lavadero
- HU-A07 → RF-009-02 → AC-009-03, AC-009-04 · Configurar las reglas de reserva y los recordatorios (anticipación, límites para modificar o cancelar y horas de aviso)
- HU-A08 → RF-008-01 → AC-008-01, AC-008-02, AC-008-03, AC-008-04, AC-008-05, AC-008-06 · Modificar o cancelar reservas de la agenda del lavadero
- HU-A09 → RF-013-01 → AC-013-01, AC-013-02, AC-013-03, AC-013-04 · Vincular o desactivar empleados del lavadero por su ID de Telegram (el empleado lo obtiene con /miid)
- HU-A10 → RF-014-01 → AC-014-01, AC-014-02, AC-014-03 · Consultar reportes: reservas por periodo, servicios más solicitados, ocupación y cancelaciones

### Trazabilidad de decisiones (§18)
| Architecture Driver | Decisión | Componente |
|---|---|---|
| DRV-01 Integridad bajo concurrencia | Bloqueo del lavadero en transacción (ADR-002) + idempotencia (ADR-007) | `reservas` |
| DRV-02 Aislamiento por lavadero | `lavadero_id` en todas las tablas (ADR-004) | todos los módulos |
| DRV-03 Autorización en backend | Validación de usuario, rol y lavadero por caso de uso (ADR-004) | `identidad_acceso` |
| DRV-04 Recordatorios programados | Outbox con polling (ADR-003) | `notificaciones` |
| DRV-06 Restricciones de Telegram | Paginación y long polling (ADR-005, ADR-006) | `interfaces/telegram` |

#### Matriz SPEC → módulo → ADR → pruebas sugeridas
| SPEC | Módulo | ADR | Pruebas sugeridas (criterios) |
|---|---|---|---|
| SPEC-001 | catalogo | ADR-004 | Integración: catálogo y par con/sin tarifa (AC-001-01 a 03) |
| SPEC-002 | reservas | ADR-002 | Unitaria sin BD: `ceil(duración/30)`, capacidad y cierre (AC-002-01, 02) |
| SPEC-003 | reservas | ADR-002, ADR-007 | Concurrencia del último cupo; doble envío; ventana 2 h–30 d; par sin tarifa (AC-003-01 a 05) |
| SPEC-004 | reservas | ADR-002 | Reloj simulado: exactamente 2 h permitido, menos de 2 h rechazado; sin cupo conserva la original |
| SPEC-005 | notificaciones | ADR-003 | Integración del outbox: reprogramar y anular, bot bloqueado, reinicio con pendientes |
| SPEC-006 | consultas | ADR-004, ADR-006 | Un cliente no ve reservas de otro; paginación |
| SPEC-007 | atencion | ADR-004, ADR-006 | Transiciones válidas e inválidas; empleado desactivado o de otro lavadero denegado |
| SPEC-008 | reservas | ADR-002 | Administrador sin límite de 2 h; sin cupo; estados no modificables |
| SPEC-009 | configuracion | ADR-004 | Validaciones de horario y reglas (mínimo > máximo, no positivos) |
| SPEC-010 | catalogo | ADR-004 | Desactivar servicio con reservas futuras |
| SPEC-011 | catalogo | ADR-004 | Tarifa inválida; desactivar tipo de vehículo con reservas futuras |
| SPEC-012 | catalogo, configuracion | ADR-002 | Duración inválida; reducir puestos advierte sobrecupo sin cancelar |
| SPEC-013 | identidad_acceso | ADR-004 | Vincular, desactivar, ID duplicado, `/miid` sin perfil |
| SPEC-014 | consultas | ADR-006 | Periodo inválido; contenido de los cuatro reportes |
| SPEC-015 | identidad_acceso | ADR-004, ADR-005 | Enlace válido e inválido, perfil duplicado, usuario sin rol rechazado |

## Riesgos, supuestos y preguntas abiertas

### Riesgos
Ver la tabla de riesgos de la arquitectura (RSK-01 a RSK-07). Riesgos de la evaluación de la propuesta: crecimiento desordenado de dependencias entre módulos (mitigado con RSK-07).

### Supuestos
#### De los requisitos (no explícitos en las fuentes)
- Las 15 SPEC estaban en estado de borrador al generar este informe; **debe regenerarse tras aprobarlas y congelarlas**.
- El alojamiento elegido permitirá un proceso siempre activo para el polling y el job de recordatorios (RSK-05) sin superar la restricción de costo.
- El entorno de ejecución permite un job periódico dentro del mismo proceso con persistencia en la BD (ADR-003).

#### Del ADR
- 50 usuarios concurrentes por lavadero y 1 000 reservas caben en una instancia estándar (RNF-05).
- Se cuenta con PostgreSQL con soporte de bloqueos de fila.

### Preguntas abiertas (§15 de las SPEC)
- SUG-001-CASOS (SPEC-001): casos límite pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-001-DEP (SPEC-001): dependencias pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-002-CASOS (SPEC-002): casos límite pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-002-DEP (SPEC-002): dependencias pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-003-CASOS (SPEC-003): casos límite pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-003-DEP (SPEC-003): dependencias pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-004-CASOS (SPEC-004): casos límite pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-004-DEP (SPEC-004): dependencias pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-005-CASOS (SPEC-005): casos límite pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-005-DEP (SPEC-005): dependencias pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-006-CASOS (SPEC-006): casos límite pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-006-DEP (SPEC-006): dependencias pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-007-CASOS (SPEC-007): casos límite pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-007-DEP (SPEC-007): dependencias pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-008-CASOS (SPEC-008): casos límite pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-008-DEP (SPEC-008): dependencias pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-009-CASOS (SPEC-009): casos límite pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-009-DEP (SPEC-009): dependencias pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-010-CASOS (SPEC-010): casos límite pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-010-DEP (SPEC-010): dependencias pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-011-CASOS (SPEC-011): casos límite pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-011-DEP (SPEC-011): dependencias pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-012-CASOS (SPEC-012): casos límite pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-012-DEP (SPEC-012): dependencias pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-013-CASOS (SPEC-013): casos límite pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-013-DEP (SPEC-013): dependencias pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-014-CASOS (SPEC-014): casos límite pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-014-DEP (SPEC-014): dependencias pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-015-CASOS (SPEC-015): casos límite pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.
- SUG-015-DEP (SPEC-015): dependencias pendientes de confirmar — se responden con `--responder` en el agente de especificaciones.

### Preguntas pendientes (de la recomendación)
- Gestor de base de datos → respondida: PostgreSQL (ADR-002).
- Framework y librerías → respondida como propuesta (ADR-008), a confirmar por el estudiante.

## Requisitos

### Funcionales
- RF-001-01: Como cliente, quiero consultar el catálogo de servicios del lavadero con su descripción, para conocer las opciones de cuidado disponibles.
- RF-001-02: Como cliente, quiero ver la duración de un servicio y su precio según el tipo de vehículo, para evaluar el costo y tiempo del servicio.
- RF-002-01: Como cliente, quiero consultar fechas y franjas horarias disponibles para un servicio, para elegir un horario conveniente.
- RF-003-01: Como cliente, quiero solicitar una reserva eligiendo tipo de vehículo, servicio, fecha y franja, validando que la fecha esté entre 2 horas y 30 días de anticipación, y a...
- RF-004-01: Como cliente, quiero modificar la fecha u hora de una reserva existente, para ajustar mi cita a un nuevo horario.
- RF-004-02: Como cliente, quiero cancelar una reserva, para liberar el cupo si no puedo asistir.
- RF-005-01: Como cliente, quiero recibir por Telegram la confirmación, los recordatorios y los avisos de cambio o cancelación de la reserva, para estar informado sobre el estado de...
- RF-006-01: Como cliente, quiero consultar el historial de sus reservas y servicios realizados, para revisar mis servicios pasados.
- RF-007-01: Como empleado, quiero consultar la agenda de reservas del día, para organizar mi trabajo diario.
- RF-007-02: Como empleado, quiero ver el detalle de una reserva (cliente, vehículo, servicio y observaciones), para conocer los requerimientos del servicio.
- RF-007-03: Como empleado, quiero actualizar el estado del servicio que está atendiendo hasta finalizarlo, para mantener el registro actualizado.
- RF-008-01: Como administrador, quiero modificar o cancelar reservas de la agenda del lavadero, para gestionar imprevistos.
- RF-009-01: Como administrador, quiero configurar los datos del establecimiento, los días y los horarios de atención, para definir la operatividad del lavadero.
- RF-009-02: Como administrador, quiero configurar las reglas de reserva y los recordatorios (anticipación, límites para modificar o cancelar y horas de aviso), para controlar la ges...
- RF-010-01: Como administrador, quiero gestionar el catálogo de servicios (crear, editar, desactivar), para mantener la oferta actualizada.
- RF-011-01: Como administrador, quiero gestionar los tipos de vehículo (crear, editar, desactivar), para adaptar el sistema a mi flota.
- RF-011-02: Como administrador, quiero definir las tarifas por tipo de vehículo y servicio, para establecer los precios del negocio.
- RF-012-01: Como administrador, quiero definir la duración estimada de cada servicio, para gestionar la capacidad de atención.
- RF-012-02: Como administrador, quiero configurar el número de puestos del lavadero, para ajustar la capacidad operativa.
- RF-013-01: Como administrador, quiero vincular o desactivar empleados del lavadero por su ID de Telegram (el empleado lo obtiene con /miid), para gestionar el personal autorizado.
- RF-014-01: Como administrador, quiero consultar reportes: reservas por periodo, servicios más solicitados, ocupación y cancelaciones, para tomar decisiones basadas en datos.
- RF-015-01: Como cliente, quiero identificarme y registrarme con mi cuenta de Telegram para acceder a mis reservas, para tener acceso seguro a mis datos.

### No funcionales
- **Explícitos:** RNF-01 [Seguridad]: Los datos viajan cifrados (HTTPS/TLS 1.2+); cada operación valida usuario, rol y lavadero en el backend; no se registran credenciales ni datos personales en logs; RNF-02 [Integridad]: Dos solicitudes concurrentes sobre el mismo cupo nunca producen reservas superpuestas ni exceden la capacidad (bloqueo o control de concurrencia); RNF-03 [Compatibilidad]: La interacción funciona en el cliente de Telegram móvil y de escritorio sin instalar otra aplicación; RNF-04 [Privacidad]: Los datos personales del cliente (nombre, vehículo, historial) solo son accesibles al propio cliente y al personal autorizado de ese lavadero; RNF-05 [Carga de referencia]: Los valores de rendimiento se miden con 50 usuarios concurrentes por lavadero y 1 000 reservas en la base de datos; RNF-06 [Disponibilidad]: El servicio está disponible al menos el 99.5 % del tiempo (ventana mensual); la SPEC de reportes tiene su propio valor; RNF-001-01 [Rendimiento]: La respuesta de la consulta de servicios y tarifas tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05; RNF-002-01 [Rendimiento]: La respuesta de la consulta de disponibilidad tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05; RNF-002-03 [Actualización]: La información mostrada por la consulta de disponibilidad se actualiza como máximo cada 1 minuto; RNF-003-01 [Rendimiento]: La respuesta de la creación de reservas tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05; RNF-004-01 [Rendimiento]: La respuesta de la modificación y cancelación de reservas tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05; RNF-005-03 [Latencia]: El mensaje se entrega como máximo 1 minuto después del evento o de la hora programada; RNF-006-01 [Rendimiento]: La respuesta de la consulta del historial tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05; RNF-007-01 [Rendimiento]: La respuesta de la consulta de la agenda y la actualización de estados tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05; RNF-007-03 [Actualización]: La información mostrada por la consulta de la agenda y la actualización de estados se actualiza como máximo cada 1 minuto; RNF-008-01 [Rendimiento]: La respuesta de la gestión de reservas por el negocio tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05; RNF-009-01 [Rendimiento]: La respuesta de la configuración del establecimiento tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05; RNF-010-01 [Rendimiento]: La respuesta de la gestión del catálogo de servicios tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05; RNF-011-01 [Rendimiento]: La respuesta de la gestión de tipos de vehículo y tarifas tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05; RNF-012-01 [Rendimiento]: La respuesta de la configuración de duración y capacidad tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05; RNF-013-01 [Rendimiento]: La respuesta de la gestión de empleados tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05; RNF-014-01 [Rendimiento]: La respuesta de la generación de reportes tarda como máximo 5 segundos bajo la carga de referencia RNF-05; RNF-014-02 [Disponibilidad]: El servicio que soporta la generación de reportes debe estar disponible al menos el 99% del tiempo (ventana mensual); RNF-014-03 [Actualización]: La información mostrada por la generación de reportes se actualiza como máximo cada 60 minutos; RNF-015-01 [Rendimiento]: La respuesta de la identificación y el acceso por Telegram tarda como máximo 1 segundo bajo la carga de referencia RNF-05
- **Inferidos:** BR-01: Cada cliente solo puede ver, modificar y cancelar sus propias reservas y su propio historial.; BR-02: La disponibilidad calcula simultáneamente duración y capacidad real.; BR-05: El empleado solo consulta agenda y actualiza estados de sus servicios; no crea, modifica reservas ni ve reportes.; BR-06: Verificación estricta en backend de usuario, rol y lavadero con separación de datos.; BR-07: Registro trazable de fechas, estado y responsable de cada cambio en reservas.; BR-08: Confirmación explícita obligatoria en operaciones importantes (reservar, modificar, cancelar) con mensajes claros.; BR-09: Modificar o cancelar libera el espacio ocupado y notifica a las partes afectadas.; BR-10: Prevención de reservas duplicadas o inconsistentes por reenvío o concurrencia.; BR-11: Telegram es interfaz principal; ningún control crítico se confía solo al bot.; BR-12: Confirmación automática si hay cupo en toda la duración del servicio; no hay confirmación manual.; BR-13: Estados y transiciones de la reserva estrictos: confirmada -> en atención -> finalizada, y confirmada -> cancelada.; BR-14: Anticipación por defecto configurable (2 horas a 30 días para reservar; 2 horas para modificar/cancelar).; BR-15: Recordatorios 24 h y 1 h antes, reprogramables o anulables ante cambios/cancelaciones.; BR-16: Franja base de 30 minutos; ocupación por ceil(duración/30) franjas consecutivas respetando capacidad.; BR-17: Inexistencia de super-administrador y aislamiento estricto por lavadero_id.; BR-18: Administrador exento de límite de 2 h para modificar/cancelar reservas con notificación al cliente.; BR-19: Bot único con asociación de cliente por enlace de inicio y carga inicial de administrador.; BR-20: Agenda de empleados limitada a reservas confirmadas y en atención del día.; BR-21: Paginación obligatoria en listas largas para respetar el límite de 4096 caracteres de Telegram.; BR-22: Las reservas deben terminar a la hora de cierre o antes según las franjas de duración.; BR-23: Capacidad de puestos única y uniforme; reducirla no afecta reservas existentes.; BR-24: Prohibición de reservar pares de servicio y tipo de vehículo sin tarifa definida.
- **Escalabilidad:** Soporta una carga de referencia por lavadero de 50 usuarios concurrentes y 1 000 reservas activas/históricas en la base de datos (RNF-05).
- **Rendimiento:** Tiempos máximos de respuesta bajo la carga de referencia RNF-05: identificación y acceso 1 s (RNF-015-01); consultas generales, creación, modificación, cancelación y configuraciones 1.5 s (RNF-001-01 a RNF-013-01); generación de reportes hasta 5 s (RNF-014-01). Latencia máxima de entrega de mensajes de 1 minuto (RNF-005-03).
- **Disponibilidad:** Disponibilidad general del servicio de al menos el 99.5 % del tiempo en ventana mensual (RNF-06); el servicio de generación de reportes debe estar disponible al menos el 99 % del tiempo (RNF-014-02).
- **Seguridad:** Cifrado de datos en tránsito mediante HTTPS/TLS 1.2+ (RNF-01).; Validación obligatoria de usuario, rol y lavadero en cada operación en el backend (RNF-01, BR-06).; Prohibición de registro de credenciales o datos personales en logs (RNF-01).; Aislamiento estricto de datos por lavadero_id (BR-06, BR-17, DRV-02).; Privacidad de datos personales accesibles exclusivamente por el propio cliente y personal autorizado del lavadero (RNF-04).
- **Mantenibilidad:** Diseño enfocado a desarrollo individual y plazos cortos de MVP.; Arquitectura modular orientada a especificaciones funcionales independientes (SPEC-001 a SPEC-015).
- **Integración:** Integración completa con la plataforma de Telegram como interfaz de usuario principal mediante bot único (BR-11, BR-19, RNF-03).
- **Persistencia:** Persistencia obligatoria de trazabilidad para cada cambio de estado, registrando fechas, estado y responsable (BR-07).; Almacenamiento estructurado que soporte reglas de concurrencia e integridad para evitar sobrecupos y reservas duplicadas (RNF-02, BR-10, BR-16).

### Restricciones tecnológicas
- Telegram es la interfaz principal (ningún control crítico se confía exclusivamente a la interfaz del bot) (BR-11, RNF-03).
- Existe un único bot de Telegram para todo el sistema (BR-19).
- Límite estricto de 4096 caracteres por mensaje en Telegram, requiriendo paginación para listas largas (BR-21).
- Preferencia por plataformas gratuitas o de código abierto debido a las restricciones de costo de proyecto académico individual.

## Propuesta vs. recomendación

- **Adecuada:** sí
- **Justificación:** El monolito modular se adapta perfectamente a los requerimientos del proyecto al ofrecer una baja complejidad operativa para un único desarrollador, permitiendo cumplir con los tiempos cortos de entrega del MVP. Facilita la aplicación de transacciones estrictas en la base de datos para garantizar la integridad sin sobrecupos bajo la carga de referencia RNF-05, asegurando el aislamiento por lavadero BR-17 y la validación centralizada en el backend BR-06 sin incurrir en sobrecostos de infraestructura.
- **Fortalezas:** Simplicidad operativa ideal para un solo desarrollador cumpliendo con RNF-05; Comunicación en memoria entre módulos facilitando el cumplimiento de BR-06; Bajo costo de infraestructura alineado con las restricciones del proyecto académico; Facilidad para implementar transacciones y control de concurrencia exigidos por RNF-02; Ciclo de despliegue único que agiliza la entrega del MVP
- **Limitaciones:** Escalabilidad limitada a un solo nodo de despliegue; Acoplamiento estricto del código dentro de la misma aplicación
- **Riesgos:** Crecimiento desordenado de dependencias entre módulos si no se mantienen límites claros

## Alternativas evaluadas

| Arquitectura | Puntaje | Complejidad | Adecuada |
|---|---|---|---|
| Arquitectura hexagonal (Ports and Adapters) | 4/5 | media | sí |
| Arquitectura orientada a eventos (EDA) | 2/5 | alta | no |
| SOA (orientada a servicios) | 3/5 | alta | no |
| Microservicios | 2/5 | alta | no |

### Arquitectura hexagonal (Ports and Adapters) — 4/5 (complejidad media)
- **Adecuada:** sí
- **Justificación:** La arquitectura hexagonal encaja positivamente para desacoplar las reglas de negocio críticas (como la validación estricta de roles por lavadero exigida en BR-06 y RNF-01) de la interfaz de usuario de Telegram o del motor de persistencia. Aunque añade sobrecarga de diseño para un único desarrollador, se compensa con la alta mantenibilidad y testeabilidad requerida para garantizar la integridad bajo concurrencia descrita en RNF-02.
- **Fortalezas:** Aisla completamente la lógica de negocio de los detalles de infraestructura como Telegram o la base de datos.; Facilita la aplicación de reglas de negocio estrictas como validación de roles y lavaderos por backend.; Permite realizar pruebas unitarias robustas sobre la lógica de reservas sin depender de servicios externos reales.; Mantiene el código modular facilitando el cumplimiento de las especificaciones del MVP.
- **Limitaciones:** Introduce una cantidad considerable de código boilerplate e indirección (puertos, adaptadores, mappers) para un proyecto de desarrollo individual.; Puede ralentizar el desarrollo inicial en plazos cortos debido a la estructura exigida por el patrón.
- **Riesgos:** Sobreingeniería para un proyecto académico con un único desarrollador, incrementando el tiempo dedicado a la configuración en lugar de a las características funcionales.

### Arquitectura orientada a eventos (EDA) — 2/5 (complejidad alta)
- **Adecuada:** no
- **Justificación:** La arquitectura orientada a eventos aporta un desacoplamiento útil para notificaciones asíncronas (SPEC-005), pero introduce una complejidad excesiva para un desarrollo individual con plazos cortos. La consistencia eventual propia de EDA entra en conflicto directo con los requisitos estrictos de control de concurrencia e integridad del último cupo en la base de datos (RNF-02, BR-16), elevando innecesariamente la dificultad operativa y de depuración.
- **Fortalezas:** Desacopla la emisión de eventos de las notificaciones y recordatorios asíncronos para cumplir con SPEC-005; Permite que múltiples componentes reaccionen a cambios de estado de las reservas
- **Limitaciones:** Introduce complejidad innecesaria para un proyecto de desarrollo individual con plazo corto; La consistencia eventual complica la garantía estricta contra sobrecupos exigida en RNF-02; Dificulta el seguimiento de la trazabilidad y la auditoría requerida en BR-07
- **Riesgos:** Fallos en la sincronización concurrente del último cupo debido al procesamiento asíncrono de eventos según BR-10; Sobrecarga operativa para un único desarrollador gestionando brokers de mensajes y colas

### SOA (orientada a servicios) — 3/5 (complejidad alta)
- **Adecuada:** no
- **Justificación:** La arquitectura orientada a servicios (SOA) resulta sobredimensionada para un proyecto de desarrollo individual con plazos cortos enfocado en un MVP. Los requisitos como el aislamiento por lavadero (BR-17) y la gestión de concurrencia en reservas (RNF-02) pueden resolverse con arquitecturas más simples sin necesidad de un bus de integración u orquestadores empresariales complejos que penalizan los costos académicos.
- **Fortalezas:** Permite separar lógicamente los módulos de negocio según las especificaciones funcionales; Facilita la validación de roles en servicios de identidad centralizados (BR-06)
- **Limitaciones:** Exceso de complejidad operativa para un solo desarrollador y un proyecto académico de plazo corto; El uso de un bus de servicios o múltiples orquestadores incrementa innecesariamente los costos de infraestructura (C8); Sobrecarga innecesaria de piezas móviles para gestionar un único bot de Telegram
- **Riesgos:** Incumplimiento de los plazos cortos de entrega del MVP debido a la sobreingeniería en la coordinación de servicios distribuidos; Mayor latencia en las respuestas superando los límites permitidos por RNF-001-01 debido a la sobrecarga de comunicaciones en red entre servicios

### Microservicios — 2/5 (complejidad alta)
- **Adecuada:** no
- **Justificación:** La arquitectura de microservicios introduce una complejidad de orquestación, despliegue y consistencia de datos que supera por completo los recursos de un desarrollo individual con plazos cortos. Aunque permite aislar dominios funcionales (SPEC-001), los requisitos de concurrencia estricta para evitar sobrecupos (RNF-02, BR-16) y la necesidad de mantener costos mínimos (restricción de costo del estudiante) hacen que este estilo arquitectónico no sea adecuado para este proyecto.
- **Fortalezas:** Aislamiento lógico claro por dominio o especificación (SPEC-001 a SPEC-015); Independencia en el ciclo de vida de despliegue para componentes específicos como reportes (RNF-014-02)
- **Limitaciones:** Excesiva complejidad operativa para un único desarrollador en un plazo corto de MVP; Dificultad elevada para gestionar transacciones distribuidas y la consistencia estricta en el último cupo bajo concurrencia (RNF-02, BR-16); Mayor sobrecarga en infraestructura gratuita para mantener múltiples servicios corriendo simultáneamente
- **Riesgos:** Incurrir en sobrecostos o superar los límites de infraestructura académica gratuita debido a la proliferación de contenedores y bases de datos distribuidas; Falta de tiempo para implementar observabilidad distribuida y pasarela API Gateway robusta

### Evaluación manual complementaria (no generada por el agente)
El validador rechazó 4 alternativas del agente por no citar ids existentes (ver Avisos y errores). Valoración manual del estudiante, con ids:
- **Arquitectura en capas (3 capas):** más simple, pero acopla el dominio al ORM y a Telegram y dificulta probar BR-16 y BR-22 sin base de datos. Se adopta una versión ligera de hexagonal dentro de cada módulo en su lugar.
- **Clean Architecture:** equivalente en intención a la hexagonal con más capas (entidades, casos de uso, adaptadores, frameworks); se descarta por sobrecarga para un MVP individual, dado que la inversión de dependencias ya se logra con puertos y adaptadores.
- **Serverless/FaaS:** conexiones efímeras y arranque en frío dificultan el bloqueo transaccional (RNF-02), los recordatorios programados con latencia de 1 minuto (BR-15, RNF-005-03) y el estado del bot; sin ventaja para un único bot con carga de 50 usuarios (RNF-05).
- **API-first:** no es estilo principal aquí, porque la única interfaz es Telegram (BR-11); los casos de uso ya forman el contrato interno.

## Validación humana y defensa técnica

La guía §19 define qué hace la IA y qué **debe** hacer el equipo. Esta sección es la lista de verificación con la que el equipo aprueba o rechaza la recomendación: la IA no sustituye el razonamiento arquitectónico.

### IA puede / Equipo debe (§19)
| IA puede | Equipo debe |
|---|---|
| Proponer arquitecturas | Evaluar alternativas |
| Generar matrices preliminares | Validar criterios y pesos |
| Proponer componentes | Confirmar responsabilidades |
| Sugerir patrones | Verificar que exista un problema real |
| Generar diagramas preliminares | Revisar coherencia |
| Redactar ADR | Validar decisión y consecuencias |
| Detectar riesgos posibles | Confirmar si aplican |

### Criterios para evaluar al Architecture Agent (§22)

1. ¿La arquitectura responde a la SPEC?
2. ¿Los principales drivers están identificados?
3. ¿Las restricciones fueron consideradas?
4. ¿Se compararon alternativas?
5. ¿La decisión está justificada?
6. ¿Los atributos de calidad influyeron realmente?
7. ¿Las responsabilidades están claramente delimitadas?
8. ¿Los componentes y fronteras son coherentes?
9. ¿Los patrones utilizados tienen un problema que resolver?
10. ¿Los riesgos y supuestos están explícitos?
11. ¿La arquitectura puede ser defendida por el equipo sin depender de la IA?
12. ¿Existe trazabilidad entre requisitos y decisiones?

### Preguntas para la defensa técnica (§23)

1. ¿Qué requisito de la SPEC condicionó más la arquitectura?
2. ¿Cuáles fueron los principales Architecture Drivers?
3. ¿Qué alternativas consideraron?
4. ¿Por qué descartaron las otras alternativas?
5. ¿Qué atributo de calidad tuvo mayor peso?
6. ¿Qué trade-off aceptaron?
7. ¿Qué decisión está documentada en cada ADR?
8. ¿Por qué utilizaron esta arquitectura y no microservicios?
9. ¿Por qué utilizaron o descartaron arquitectura hexagonal?
10. ¿Qué problema concreto justificó cada patrón?
11. ¿Qué recomendación de IA rechazaron y por qué?
12. ¿Qué cambiaría en la arquitectura si aumentara significativamente la carga?
13. ¿Dónde están los principales riesgos técnicos?

## Entrada

| SPEC | Prioridad | Estado | Depende de |
|---|---|---|---|
| SPEC-001 | Imprescindible | borrador | SPEC-010, SPEC-011, SPEC-012, SPEC-015 |
| SPEC-002 | Imprescindible | borrador | SPEC-009, SPEC-010, SPEC-012, SPEC-015 |
| SPEC-003 | Imprescindible | borrador | SPEC-002, SPEC-009, SPEC-010, SPEC-011, SPEC-012, SPEC-015 |
| SPEC-004 | Imprescindible | borrador | SPEC-002, SPEC-003, SPEC-009, SPEC-015 |
| SPEC-005 | Deseable | borrador | SPEC-003, SPEC-004, SPEC-008, SPEC-009, SPEC-015 |
| SPEC-006 | Deseable | borrador | SPEC-003, SPEC-015 |
| SPEC-007 | Imprescindible | borrador | SPEC-003, SPEC-013, SPEC-015 |
| SPEC-008 | Deseable | borrador | SPEC-002, SPEC-003, SPEC-004, SPEC-009, SPEC-015 |
| SPEC-009 | Imprescindible | borrador | SPEC-015 |
| SPEC-010 | Imprescindible | borrador | SPEC-015 |
| SPEC-011 | Imprescindible | borrador | SPEC-010, SPEC-015 |
| SPEC-012 | Imprescindible | borrador | SPEC-009, SPEC-010, SPEC-015 |
| SPEC-013 | Imprescindible | borrador | SPEC-015 |
| SPEC-014 | Opcional | borrador | SPEC-003, SPEC-004, SPEC-008, SPEC-012, SPEC-015 |
| SPEC-015 | Imprescindible | borrador | — |

- **Borradores confirmados:** 15 SPEC no aprobadas, confirmado por dylber el 2026-11-14T23:21:11
- **RNF adicionales del usuario:** Costo: se prefieren plataformas gratuitas o de código abierto (proyecto académico individual).

## Avisos y errores

> Los errores de `evaluate_alternatives` de abajo son de la ejecución original; se cubren con la evaluación manual complementaria de la sección *Alternativas evaluadas*.

### Avisos
- CONFIRMADO por dylber el 2026-11-14T23:21:11: se continúa con 15 de 15 SPEC no están aprobadas ni congeladas (SPEC-001, SPEC-002, SPEC-003, SPEC-004, SPEC-005…). Las recomendaciones pueden cambiar cuando las SPEC se aprueben.

### Errores
- evaluate_alternatives (alternativa omitida): capas: [evaluate_alternatives[capas]] salida rechazada tras 3 intento(s): criterio C8: no cita ningún id existente (SPEC/RF/RNF/AC/BR/DEC)
- evaluate_alternatives (alternativa omitida): api_first: [evaluate_alternatives[api_first]] salida rechazada tras 3 intento(s): criterio C7: no cita ningún id existente (SPEC/RF/RNF/AC/BR/DEC)
- evaluate_alternatives (alternativa omitida): clean_architecture: [evaluate_alternatives[clean_architecture]] salida rechazada tras 3 intento(s): criterio C8: no cita ningún id existente (SPEC/RF/RNF/AC/BR/DEC); criterio C9: no cita ningún id existente (SPEC/RF/RNF/
- evaluate_alternatives (alternativa omitida): serverless: [evaluate_alternatives[serverless]] salida rechazada tras 3 intento(s): criterio C7: no cita ningún id existente (SPEC/RF/RNF/AC/BR/DEC); criterio C9: no cita ningún id existente (SPEC/RF/RNF/AC/BR/DE

## Traza de la ejecución

| Nodo | Estado | ms | Detalle |
|---|---|---|---|
| validate_input | ok | 0 | ok · borradores confirmados por dylber |
| extract_requirements | ok | 9228 | gemini · 22 func., 25 no-func. · 15 SPEC(s) |
| evaluate_proposal | ok | 7482 | gemini · puntaje=5 · decisión=adecuada |
| select_candidates | ok | 2 | §9: hexagonal(4), capas(1), eda(1), api_first(1), clean_architecture(0), soa(-3), microservicios(-5) · extras: serverless(1) |
| evaluate_alternatives | ok | 74243 | Arquitectura hexagonal (Ports and Adapters)=4, Arquitectura orientada a eventos (EDA)=2, SOA (orientada a servicios)=3, Microservicios=2 · omitidas 4: capas, api_first, clean_architecture, serverless |
| synthesize_recommendation | ok | 5463 | gemini · veredicto=arquitectura_original_con_ajustes |
| architecture_package | ok | 21847 | gemini · 5 patrones · 5 componentes · 6 ADR · 4 riesgos · 15 SPEC(s) |
| finalize | ok | 67 | arquitectura_original_con_ajustes |
