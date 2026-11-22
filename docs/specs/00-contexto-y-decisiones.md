# Contexto y decisiones de ReservaLavadero (transversal a todas las SPEC)

> Generado automáticamente desde `docs/contexto-reservalavadero.md`. Cada SPEC enlaza aquí en lugar de repetirlo.

## Problema
Los lavaderos de vehículos suelen recibir solicitudes por llamadas o mensajes sin una agenda centralizada. Esto produce cruces de horarios, tiempos de espera, sobrecarga de capacidad y dificultad para organizar el trabajo diario. El cliente no sabe qué horarios hay libres, cuánto cuesta ni cuánto demora el servicio para su tipo de vehículo; el lavadero no tiene un registro confiable de reservas, estados ni historial.

## Solución
**ReservaLavadero** es un aplicativo, operado desde un **bot de Telegram** y respaldado por un backend, que administra las reservas de servicios de lavado y cuidado de vehículos. Permite:
- Consultar los servicios del lavadero, con su duración y con su tarifa según el **tipo de vehículo**.
- Consultar fechas y franjas con disponibilidad real y reservar una de ellas.
- Reservar (la reserva se confirma automáticamente si hay cupo), modificar y cancelar reservas, con notificaciones (confirmación, recordatorios y avisos de cambio o cancelación).
- Que el personal consulte la agenda del día y actualice el estado del servicio hasta finalizarlo.
- Que el administrador configure servicios, tarifas, duración, horarios, capacidad, empleados y reglas de reserva, y consulte reportes.

Cada lavadero opera de forma independiente y sus datos están separados de los de otros establecimientos.

## Roles
> **Nota:** son los tres roles definidos en la asignación. **No existe** rol de super-administrador de plataforma (DEC-005); los lavaderos se crean con datos iniciales (script de carga).

| Rol | Descripción | Puede | No puede |
|-----|-------------|-------|----------|
| **Cliente** | Persona que solicita servicios para su vehículo. Se identifica mediante su cuenta de Telegram. | Consultar servicios, tarifas y disponibilidad; seleccionar tipo de vehículo; solicitar, modificar y cancelar **sus** reservas; recibir notificaciones; consultar **su** historial. | Ver o modificar reservas de otros clientes; cambiar configuración, precios o estados de atención. |
| **Empleado u operario** | Personal del lavadero que atiende los vehículos. | Consultar la agenda del lavadero; ver el detalle de las reservas; actualizar el estado de los servicios que atiende. | Crear reservas, confirmar, modificar o cancelar reservas; crear, editar o eliminar servicios, tarifas, horarios, capacidad o empleados; ver reportes. |
| **Administrador del lavadero** | Responsable del establecimiento. | Configurar datos del lavadero, servicios, tipos de vehículo, tarifas, duración, horarios, capacidad, reglas de reserva y empleados (vincularlos o desactivarlos por su ID de Telegram); gestionar (modificar, cancelar) reservas confirmadas, sin el límite de 2 h (BR-18); la confirmación es automática (BR-12); consultar reportes. | Acceder a datos de otro lavadero. |

## Reglas de negocio
- **BR-01:** Cada cliente solo puede ver, modificar y cancelar sus propias reservas y su propio historial.
- **BR-02:** La disponibilidad se calcula considerando **simultáneamente** la duración del servicio y la capacidad real del lavadero. No basta con que una hora esté libre: el sistema impide reservas que se superpongan o excedan los recursos disponibles.
- **BR-03:** Una reserva exige tipo de vehículo, servicio, fecha y franja; la tarifa se deriva del par servicio + tipo de vehículo y la duración del servicio. Desactivar un servicio o tipo de vehículo con reservas futuras no las cancela: se atienden normalmente y deja de ofrecerse para nuevas reservas (DEC-016).
- **BR-04:** Solo el administrador configura datos del lavadero, servicios, tarifas, duración, horarios, capacidad, reglas de reserva y empleados.
- **BR-05:** El empleado solo consulta la agenda y el detalle de las reservas y actualiza el estado de los servicios que atiende; no crea ni modifica reservas, no ve reportes y no modifica configuración, tarifas ni reglas. Su rol es fijo: no hay permisos granulares. Cualquier empleado activo del lavadero puede cambiar el estado de cualquier reserva de ese lavadero (no hay asignación por empleado). Una reserva confirmada que no se atiende permanece confirmada; "no se presentó" queda fuera de alcance.
- **BR-06:** Toda operación verifica en el backend el usuario, su rol y el lavadero al que pertenece. La información de cada lavadero está separada de la de los demás.
- **BR-07:** Cada reserva registra fechas, estado y responsable de cada cambio (trazabilidad).
- **BR-08:** Las operaciones importantes (reservar, modificar, cancelar) piden confirmación explícita al usuario antes de ejecutarse y muestran mensajes claros de resultado o error.
- **BR-09:** Modificar o cancelar una reserva libera el espacio ocupado y notifica a las partes afectadas.
- **BR-10:** El sistema previene reservas duplicadas o inconsistentes (misma reserva enviada dos veces, dos reservas sobre el mismo cupo).
- **BR-11:** Telegram es la interfaz principal; ningún control crítico se confía solo a la interfaz del bot.
- **BR-12:** La reserva se **confirma automáticamente** si hay cupo en toda la duración del servicio; no existe confirmación manual. El administrador puede modificarla o cancelarla después.
- **BR-13:** Estados de la reserva: **confirmada, en atención, finalizada, cancelada**. Transiciones permitidas: confirmada → en atención → finalizada, y confirmada → cancelada. No existe el estado "pendiente".
- **BR-14:** Reglas de anticipación por defecto, configurables por el administrador: reservar con mínimo 2 horas y máximo 30 días de anticipación; modificar o cancelar con 2 horas o más de antelación a la cita (el límite es inclusivo). La ventana de anticipación se valida al crear y al modificar (sobre la nueva fecha).
- **BR-15:** Los recordatorios se envían por defecto 24 horas y 1 hora antes de la cita (configurable) y se reprograman o anulan si la reserva cambia o se cancela.
- **BR-16:** La franja base es de 30 minutos. Un servicio ocupa `ceil(duración/30)` franjas consecutivas; la reserva es válida solo si en cada franja ocupada las reservas activas son menos que los puestos disponibles.
- **BR-17:** No hay rol de super-administrador de plataforma: solo existen cliente, empleado y administrador del lavadero. Todos los datos llevan el identificador del lavadero para mantenerlos separados.
- **BR-18:** El administrador puede modificar o cancelar reservas **confirmadas** sin el límite de 2 h (gestión de imprevistos). Modificar exige cupo (BR-16); siempre se notifica al cliente y se registra el responsable (BR-07). No puede modificar ni cancelar reservas en atención, finalizadas o canceladas (BR-13). Al modificar puede elegir cualquier fecha **futura** dentro del horario de atención y con cupo, sin el límite de 2 h ni el de 30 días (DEC-019).
- **BR-19:** Hay un solo bot. El cliente se asocia a un lavadero al iniciar el bot con un enlace de inicio que lleva el identificador del lavadero. El administrador inicial se carga por script; los empleados los vincula el administrador por su ID de Telegram, que el empleado obtiene con el comando `/miid`. Un usuario tiene un solo rol por lavadero; un cliente puede tener perfil en varios lavaderos (abrir otro enlace crea un perfil nuevo en ese lavadero). Vincular como empleado a quien ya es cliente de ese lavadero le cambia el rol y conserva su historial (DEC-018).
- **BR-20:** La agenda del empleado muestra las reservas confirmadas y en atención del día.
- **BR-21:** Las listas largas (historial, agenda, reportes) se paginan para respetar el límite de 4096 caracteres de un mensaje de Telegram.
- **BR-22:** Una reserva debe terminar a la hora de cierre o antes: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día.
- **BR-23:** La capacidad es un único número de puestos por lavadero, igual en todas las franjas. Reducirla no cancela reservas existentes: aplica a las nuevas reservas y se advierte al administrador de las franjas que quedan en sobrecupo.
- **BR-24:** Un par servicio + tipo de vehículo sin tarifa definida no se puede reservar.

## Decisiones tomadas

| ID | Decisión | Se refleja en |
|----|----------|---------------|
| DEC-001 | La reserva se confirma automáticamente si hay cupo; el administrador puede modificarla o cancelarla después. | BR-12 |
| DEC-002 | Estados: confirmada, en atención, finalizada, cancelada; sin "pendiente". | BR-13 |
| DEC-003 | Reservar con mínimo 2 h y máximo 30 días de anticipación; modificar o cancelar con 2 h o más de antelación; configurable. | BR-14 |
| DEC-004 | Recordatorios 24 h y 1 h antes de la cita, configurables. | BR-15 |
| DEC-005 | Sin super-administrador; los lavaderos se crean con datos iniciales; todo dato lleva el identificador del lavadero. | BR-17 |
| DEC-006 | Franja base de 30 min; un servicio ocupa `ceil(duración/30)` franjas; válido si las reservas activas son menos que los puestos en cada franja. | BR-16 |
| DEC-007 | El empleado solo consulta agenda y detalle y actualiza estados; no ve reportes ni crea reservas presenciales (mejora opcional futura). | BR-05 |
| DEC-008 | La **duración** depende solo del servicio; la **tarifa** depende del par servicio + tipo de vehículo. | BR-03 |
| DEC-009 | El administrador puede modificar o cancelar reservas **confirmadas** sin el límite de 2 h (gestión de imprevistos); modificar exige cupo (BR-16); siempre notifica al cliente y registra el responsable (BR-07). No puede tocar reservas en atención, finalizadas o canceladas (BR-13). | BR-18 |
| DEC-010 | Un solo bot. El cliente se asocia a un lavadero al iniciar el bot con un **enlace de inicio** que lleva el identificador del lavadero. El administrador inicial se carga por script; los empleados los vincula el administrador por su ID de Telegram. No hay permisos granulares: el rol empleado es fijo (BR-05). | BR-19 |
| DEC-011 | La ventana de anticipación (mín. 2 h, máx. 30 días) se valida **al crear** y **al modificar** (sobre la nueva fecha). El límite de 2 h es **inclusivo**: se permite modificar o cancelar con 2 h o más. | BR-14 |
| DEC-012 | La agenda del empleado muestra las reservas **confirmadas y en atención** del día. | BR-20 |
| DEC-013 | Las listas largas (historial, agenda, reportes) se paginan por el límite de 4096 caracteres de un mensaje de Telegram. | BR-21 |
| DEC-014 | Una reserva debe **terminar a la hora de cierre o antes**: solo se ofrecen inicios cuyas `ceil(duración/30)` franjas caen dentro del horario de atención del día. | BR-22 |
| DEC-015 | La capacidad es **un único número de puestos por lavadero**, igual en todas las franjas. Reducirla **no cancela** reservas existentes: aplica a nuevas reservas y el administrador recibe una advertencia con las franjas que quedan en sobrecupo. | BR-23 |
| DEC-016 | Desactivar un servicio o tipo de vehículo con reservas futuras **no las cancela**: se atienden normalmente y deja de ofrecerse para nuevas. Un par servicio + tipo **sin tarifa no se puede reservar**. | BR-03, BR-24 |
| DEC-017 | Cualquier **empleado activo** del lavadero puede cambiar el estado de cualquier reserva de ese lavadero (no hay asignación por empleado). Una reserva confirmada que no se atiende permanece confirmada; "no se presentó" queda fuera de alcance. | BR-05 |
| DEC-018 | Un usuario tiene **un solo rol por lavadero**. Un cliente puede tener perfil en varios lavaderos (abrir otro enlace crea un perfil nuevo en ese lavadero). Vincular como empleado a quien ya es cliente de ese lavadero le cambia el rol y conserva su historial. El empleado obtiene su ID con el comando `/miid`. | BR-19 |
| DEC-019 | Al modificar, el administrador puede elegir cualquier fecha **futura** dentro del horario y con cupo (sin el límite de 2 h ni el de 30 días). | BR-18 |
| DEC-020 | Decisión del estudiante: `/start` **sin enlace** de un usuario con **exactamente una membresía activa** lo reconoce y muestra el menú de su rol en ese lavadero. Sin perfil, con varias membresías activas o solo inactivas se sigue pidiendo el enlace del lavadero. Motivo: el usuario reconocido no debe repetir el enlace cada vez que reabre el bot. | BR-19, AC-015-05 |
| DEC-021 | Decisión del estudiante: la descripción de un servicio admite como máximo 1000 caracteres y la duración como máximo 1440 minutos (24 h); el nombre admite hasta 120 caracteres y la duración debe ser un entero mayor que 0. Motivo: evitar textos y duraciones absurdas (cotas conservadoras no fijadas por la SPEC). | AC-010-03 |
| DEC-022 | Decisión del estudiante: se permiten servicios con nombres repetidos dentro de un lavadero (sin unicidad de nombre). Motivo: la SPEC no pide unicidad. | AC-010-02, AC-010-04 |
| DEC-023 | Decisión del estudiante: el nombre `-` es válido para un servicio; solo en la descripción `-` significa "borrar". Motivo: mantener la regla mínima y no inventar restricciones. | AC-010-03, AC-010-04 |
| DEC-024 | Decisión del estudiante: el precio de una tarifa es un entero en pesos colombianos (COP), mayor que 0 y de máximo 10.000.000. Motivo: moneda y escala simples para el MVP; la columna `precio` (NUMERIC(12,2)) lo admite sin migración. | AC-011-02, AC-011-03, AC-011-10 |
| DEC-025 | Decisión del estudiante: se permiten tipos de vehículo con nombres repetidos dentro de un lavadero (sin unicidad), coherente con DEC-022. | AC-011-04, AC-011-05 |
| DEC-026 | Decisión del estudiante: las tarifas y los tipos de vehículo no se eliminan (coherente con P10-06); para dejar de ofrecer un par se desactiva el servicio o el tipo. | AC-011-07 |
| DEC-027 | Decisión del estudiante: editar una tarifa reemplaza el valor; las reservas ya hechas conservan su precio (como P10-05). | AC-011-08 |
| DEC-028 | Decisión del estudiante: se puede definir o editar la tarifa de un servicio o tipo inactivo (se conserva al reactivar); el par no se ofrece para nuevas reservas mientras alguno esté inactivo. | AC-011-11 |
| DEC-029 | Decisión del estudiante: los tipos de vehículo se pueden reactivar; desactivar y activar son idempotentes y reversibles, igual que los servicios. | AC-011-07 |
| DEC-030 | Decisión del estudiante: el nombre del tipo de vehículo es obligatorio y admite hasta 120 caracteres. | AC-011-04, AC-011-05 |
| DEC-031 | Idempotencia por token: la solicitud de reserva se identifica con un token generado al mostrar la pantalla de confirmación; el doble envío devuelve la misma reserva con el aviso "ya estaba registrada". Pendiente de aprobación del estudiante. | AC-003-02 |
| DEC-032 | Sin regla extra de duplicado por contenido: un cliente puede tener dos reservas a la misma hora. Pendiente de aprobación del estudiante. | AC-003-02 |
| DEC-033 | La anticipación es inclusiva (inicio >= ahora + mínimo e inicio <= ahora + máximo), configurable, evaluada en la zona horaria del lavadero con reloj inyectable. Pendiente de aprobación del estudiante. | AC-003-04, BR-14 |
| DEC-034 | La reserva guarda el precio y la duración vigentes al crear; cambios posteriores del catálogo no la alteran. Pendiente de aprobación del estudiante. | AC-003-11 |
| DEC-035 | Solo cuentan para la capacidad las reservas activas (por ahora `confirmada`; SPEC-004 y SPEC-007 definirán el resto). Pendiente de aprobación del estudiante. | AC-003-06, BR-16 |
| DEC-036 | Las observaciones de la reserva son opcionales y admiten como máximo 300 caracteres. Pendiente de aprobación del estudiante. | AC-003-12 |
| DEC-037 | Solo el rol cliente puede reservar, y solo para sí mismo (en la demo se cambia de rol con `/demo_rol`). Pendiente de aprobación del estudiante. | AC-003-12 |
| DEC-038 | SPEC-003 incluye el cálculo de franjas libres, como funciones puras en `reservas/domain` que SPEC-002 reutilizará. Pendiente de aprobación del estudiante. | AC-003-03, AC-003-06, AC-003-08 |
| DEC-039 | SPEC-003 solo necesita leer los puestos desde `configuracion`; backend-dev añade esa lectura de solo lectura (columna con valor por defecto si no existe). Cambiarlos desde Telegram queda en SPEC-012. Pendiente de aprobación del estudiante. | AC-003-06, AC-012-03 |
| DEC-040 | SPEC-003 no emite evento "reserva creada" ni crea tabla de eventos; SPEC-005 lo resolverá leyendo la tabla `reserva`. Pendiente de aprobación del estudiante. | AC-003-01 |
| DEC-041 | La reserva guarda `duracion_minutos` (columna nueva, migración aditiva) y `fin = inicio + franjas × 30 min`. Pendiente de aprobación del estudiante. | AC-003-11, BR-16 |
| DEC-042 | SPEC-012 reutiliza `EditarServicio` (SPEC-010, cotas DEC-021) para la duración y añade el menú "Horarios y puestos" (clave `horarios`, callbacks `hp:*`) con tres entradas: Puestos, Horario de atención y Duración de servicios (atajo a la lista de servicios). Pendiente de aprobación del estudiante. | AC-012-01, AC-012-02, AC-012-11 |
| DEC-043 | Los puestos son un entero de 1 a 50 (cota conservadora no fijada por la SPEC); la entrada es solo dígitos. Pendiente de aprobación del estudiante. | AC-012-04, AC-012-05 |
| DEC-044 | El sobrecupo lo calcula `reservas` (dueño de la tabla `reserva`) con `ConsultarSobrecupo(ctx, puestos_nuevos)`: franjas de 30 min futuras con activas > puestos nuevos; la interfaz lo muestra en la pantalla de confirmación y tras guardar, y lista como máximo 10 franjas más "y N más" (BR-21). Pendiente de aprobación del estudiante. | AC-012-03, AC-012-06 |
| DEC-045 | `ConfigurarPuestos` toma `FOR UPDATE` del lavadero, es idempotente (mismo valor = sin cambios) y solo la ejecuta el administrador; `configuracion` no lee `reserva`: la interfaz orquesta ambos casos de uso. Pendiente de aprobación del estudiante. | AC-012-05, AC-012-07 |
| DEC-046 | El horario de atención se edita con el flujo de SPEC-009 (`cfg:horario`); "Horarios y puestos" solo lo enlaza. Reducir el horario no cancela ni advierte reservas (fuera de alcance, P12-03). Pendiente de aprobación del estudiante. | AC-012-12 |
| DEC-047 | Ante `ErrorGuardado` se informa y se conserva el valor anterior; el reintento repite la confirmación sin pedir de nuevo el dato. Pendiente de aprobación del estudiante. | AC-012-09 |
| DEC-048 | SPEC-001 es de solo lectura: reutiliza `ConsultarCatalogo` sin casos de uso nuevos y exige el rol cliente en el handler con `Autorizacion.exigir` (patrón P03-30); empleado y administrador quedan denegados. Pendiente de aprobación del estudiante. | AC-001-10 |
| DEC-049 | Formatos: precio "$15.000" (COP, entero, igual a P11-08) y duración "45 min" / "1 h" / "1 h 30 min"; los servicios se listan por nombre, 10 por página. Pendiente de aprobación del estudiante. | AC-001-01, AC-001-02, AC-001-05 |
| DEC-050 | Estados vacíos y de error: sin servicios activos, sin tipos activos y error de backend dan mensaje propio; el error ofrece Reintentar que repite la consulta. Pendiente de aprobación del estudiante. | AC-001-04, AC-001-07, AC-001-13 |
| DEC-051 | Navegación: callbacks `tf:*` con el servicio en memoria (tipo elegido = `tf:t:<tipo_id>`); si el estado se perdió se pide abrir de nuevo la consulta; sin atajo a reservar (el cliente usa "Reservar turno"). Pendiente de aprobación del estudiante. | AC-001-12, AC-001-14 |
| DEC-052 | "Mis reservas" abre un menú con Próximas (reservas `confirmada` o `en atención` que aún no terminaron, por inicio ascendente; entrada de SPEC-004) e Historial (todas, de solo lectura). Pendiente de aprobación del estudiante. | AC-006-06, AC-006-09 |
| DEC-053 | El historial se ordena por inicio descendente, pagina de a 5 (paginación en SQL más `paginar_texto` como tope de 4096) y ofrece el filtro "Solo realizadas" (`finalizada`); "servicios realizados" = reservas finalizadas. Pendiente de aprobación del estudiante. | AC-006-01, AC-006-04, AC-006-05 |
| DEC-054 | Las fechas salen en la zona del lavadero con formato `dd/mm/aaaa HH:MM`; las etiquetas de estado se derivan de `EstadoReserva` (Confirmada, En atención, Finalizada, Cancelada). Pendiente de aprobación del estudiante. | AC-006-04, AC-006-10 |
| DEC-055 | `ObtenerMiReserva` exige rol cliente, la membresía dueña y el lavadero del contexto; devuelve los datos guardados en la reserva (precio y duración, DEC-034) y no expone `historial_estado` ni UUID al cliente; no hay filtro por fechas ni límite de antigüedad. Pendiente de aprobación del estudiante. | AC-006-07, AC-006-08, AC-006-11 |
| DEC-056 | El límite de modificar o cancelar es `reglas.limite_cambio_horas` (por defecto 2, ya en configuración): se permite si `inicio − ahora >= límite` (inclusivo), con reloj inyectable y zona del lavadero. Pendiente de aprobación del estudiante. | AC-004-04, AC-004-08 |
| DEC-057 | Modificar cambia solo fecha y hora; se conservan servicio, tipo, precio, duración y observaciones (DEC-034). Para otro servicio o tipo se cancela y se reserva de nuevo. Pendiente de aprobación del estudiante. | AC-004-01, AC-004-16 |
| DEC-058 | Modificar es en dos pasos como reservar: `preparar_modificacion` valida sin persistir y devuelve el resumen; `confirmar_modificacion` abre una transacción corta con `FOR UPDATE` del lavadero y luego de la fila de la reserva (orden global lavadero → reserva) y revalida estado, límite sobre la original, ventana, alineación, horario y cupo sobre la nueva. Pendiente de aprobación del estudiante. | AC-004-01, AC-004-03, AC-004-11 |
| DEC-059 | Al validar el cupo de la nueva fecha se excluye la propia reserva de las ocupaciones; las franjas anteriores quedan libres al cambiar (BR-09). Pendiente de aprobación del estudiante. | AC-004-10 |
| DEC-060 | Idempotencia: cancelar una reserva ya cancelada responde "ya estaba cancelada" (sin error ni nueva fila de historial); confirmar una modificación cuyo inicio nuevo ya es el inicio vigente responde "ya estaba modificada"; preparar con la misma fecha es un error de validación. Pendiente de aprobación del estudiante. | AC-004-12 |
| DEC-061 | Trazabilidad sin columnas nuevas: cada modificación inserta en `historial_estado` una fila (confirmada → confirmada) y cada cancelación otra (confirmada → cancelada), con responsable y fecha; la fecha anterior no se guarda (P04-01). Pendiente de aprobación del estudiante. | AC-004-01, AC-004-06 |
| DEC-062 | Confirmación explícita (BR-08) con botones de acción "Modificar fecha", "Cancelar esta reserva" y "Sí, cancelar reserva"; el botón de navegación sigue siendo "Cancelar" (P11-11) y solo aborta; los botones de acción solo se muestran en reservas `confirmada`, pero el backend decide. Pendiente de aprobación del estudiante. | AC-004-15, AC-004-18 |
| DEC-063 | SPEC-004 no envía mensajes: tras el éxito el handler llama a `NotificacionesApi` (SPEC-005) salvo en los resultados "ya estaba …"; un fallo del aviso no revierte el cambio. Pendiente de aprobación del estudiante. | AC-004-19 |
| DEC-064 | Cancelada y finalizada no ocupan cupo y confirmada y en atención sí (`ESTADOS_ACTIVOS`, DEC-035 y P03-18); al cancelar el cupo queda libre de inmediato. Pendiente de aprobación del estudiante. | AC-004-06, AC-004-10 |
| DEC-065 | Modificar no exige servicio ni tipo activos ni tarifa vigente: la reserva ya existe y se atiende normalmente (DEC-016); usa el `duracion_minutos` y las franjas guardados. Pendiente de aprobación del estudiante. | AC-004-16 |
| DEC-066 | La agenda es de una fecha (por defecto hoy en la zona del lavadero) con "Ayer", "Mañana", "Otra fecha" (`dd/mm/aaaa`) y "Actualizar"; "Agenda del día" y "Atender reservas" del empleado abren la misma pantalla; el administrador la ve en solo lectura y solo el empleado cambia estados (BR-05); una reserva pertenece al día de su `inicio` local. Pendiente de aprobación del estudiante. | AC-007-01, AC-007-09, AC-007-10 |
| DEC-067 | La agenda ordena por inicio ascendente, 8 por página (paginación en SQL más `paginar_texto` como tope de 4096) y muestra "HH:MM-HH:MM · servicio · tipo · cliente · estado"; los nombres de los clientes se leen por lote. Pendiente de aprobación del estudiante. | AC-007-01 |
| DEC-068 | El detalle muestra nombre del cliente (de Telegram), tipo de vehículo (no hay placa), servicio, horas, duración, precio, observaciones y estado; una reserva `cancelada` no se muestra ("ya no está activa") y una `finalizada` se muestra sin botones. Pendiente de aprobación del estudiante. | AC-007-02, AC-007-08 |
| DEC-069 | Las transiciones viven en el dominio de `reservas` (único Enum, BR-13); `atencion.application` valida el rol empleado y delega; no hay confirmación extra (BR-08 no la exige) y una transición repetida responde "ya estaba …" sin error ni historial. Pendiente de aprobación del estudiante. | AC-007-03, AC-007-04, AC-007-05, AC-007-11 |
| DEC-070 | Sin restricción horaria: se puede iniciar o finalizar antes o después de la hora de la cita y de cualquier fecha; no se retrocede ni se reabre (una confirmada que no se atiende queda confirmada, BR-05). Pendiente de aprobación del estudiante. | AC-007-12 |
| DEC-071 | Cambiar el estado toma `FOR UPDATE` de la fila de la reserva (no del lavadero); orden global de bloqueo lavadero → reserva (SPEC-004 y SPEC-008 lo respetan); cada cambio escribe `historial_estado` con la membresía del empleado y la fecha del reloj inyectable. Pendiente de aprobación del estudiante. | AC-007-03, AC-007-04, AC-007-13 |
| DEC-072 | La agenda se lee en vivo en cada consulta (cumple RNF-007-03: ≤ 1 minuto); no hay refresco automático: el botón "Actualizar" repite la consulta. Pendiente de aprobación del estudiante. | AC-007-01, AC-007-16 |
| DEC-073 | El administrador llega a modificar o cancelar desde la Agenda (SPEC-007): detalle de una reserva `confirmada` con los botones "Modificar fecha" y "Cancelar esta reserva"; no hay pantalla de búsqueda aparte. Pendiente de aprobación del estudiante. | AC-008-01, AC-008-18 |
| DEC-074 | SPEC-008 reutiliza el núcleo de SPEC-004 con una política de administrador: cualquier reserva `confirmada` del lavadero (sin dueño ni límite de 2 h), nueva fecha futura sin ventana mínima ni máxima, con alineación, horario, cupo propio excluido y las mismas idempotencia, bloqueo (lavadero → reserva) e historial. Pendiente de aprobación del estudiante. | AC-008-02, AC-008-07, AC-008-08, AC-008-11 |
| DEC-075 | El administrador puede cancelar o mover una reserva `confirmada` cuya hora ya pasó sin atenderse (imprevistos); "futura" significa `inicio > ahora` solo para la NUEVA fecha. Pendiente de aprobación del estudiante. | AC-008-07, AC-008-06 |
| DEC-076 | Como en SPEC-004 solo cambian fecha y hora (servicio, tipo, precio y duración se conservan); no hay campo "motivo" (fuera de alcance). Pendiente de aprobación del estudiante. | AC-008-02 |
| DEC-077 | Tras el éxito el handler solicita el aviso al cliente a `NotificacionesApi` (SPEC-005) con texto neutro; el administrador no recibe avisos y ve el resultado en pantalla; el aviso fallido no revierte el cambio. Pendiente de aprobación del estudiante. | AC-008-17 |

## Requisitos no funcionales transversales

| ID | Categoría | Requisito verificable | Aplica a |
|----|-----------|----------------------|----------|
| RNF-01 | Seguridad | Los datos viajan cifrados (HTTPS/TLS 1.2+); cada operación valida usuario, rol y lavadero en el backend; no se registran credenciales ni datos personales en logs | Todas las SPEC |
| RNF-02 | Integridad | Dos solicitudes concurrentes sobre el mismo cupo nunca producen reservas superpuestas ni exceden la capacidad (bloqueo o control de concurrencia) | SPEC-002, 003, 004 y 008 (fila completa en cada una) |
| RNF-03 | Compatibilidad | La interacción funciona en el cliente de Telegram móvil y de escritorio sin instalar otra aplicación | Todas las SPEC |
| RNF-04 | Privacidad | Los datos personales del cliente (nombre, vehículo, historial) solo son accesibles al propio cliente y al personal autorizado de ese lavadero | Todas las SPEC |
| RNF-05 | Carga de referencia | Los valores de rendimiento se miden con 50 usuarios concurrentes por lavadero y 1 000 reservas en la base de datos | Todas las SPEC |
| RNF-06 | Disponibilidad | El servicio está disponible al menos el 99.5 % del tiempo (ventana mensual); la SPEC de reportes tiene su propio valor | Todas las SPEC salvo la de reportes (SPEC-014, valor propio) |
