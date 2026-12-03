# ReservaLavadero: Manual de usuario

<p align="center"><img src="img/logo.jpg" alt="Logo de ReservaLavadero" width="220"></p>

| | |
|---|---|
| **Sistema** | ReservaLavadero, bot de Telegram para reservar turnos en un lavadero de vehículos |
| **Documento** | Manual de usuario |
| **Autor** | Dylber Cabrera Fuentes |
| **Institución** | Universidad de Caldas, Ingeniería de Software 3 |
| **Fecha** | 29 de noviembre de 2026 |
| **Versión** | 1.0 |
| **Bot** | ReservaLavaderoApp (ID numérico de Telegram: 5255330973) |

> **Nota para el autor:** el nombre de usuario exacto del bot no aparece en el repositorio (README, `.env.example` ni `docs/`). En este manual se escribe como **@<usuario_del_bot>**. Reemplázalo por el nombre real antes de entregar.

---

## 1. Introducción

### 1.1 Qué es ReservaLavadero

ReservaLavadero es un bot de Telegram para reservar turnos en un lavadero de vehículos. Desde el chat puedes consultar los servicios y sus precios, ver los horarios libres, reservar, modificar o cancelar tu turno y recibir avisos. El personal del lavadero usa el mismo bot para ver la agenda del día y registrar la atención, y el administrador lo usa para configurar el negocio y consultar reportes.

Todo se hace con botones dentro de Telegram: no tienes que instalar otra aplicación. Cada lavadero funciona por separado y sus datos no se mezclan con los de otros lavaderos.

### 1.2 A quién va dirigido

Este manual está escrito para las tres personas que usan el bot:

- **🚗 Cliente:** quien lleva su vehículo al lavadero y reserva un turno.
- **🧽 Empleado:** quien atiende los vehículos y lleva la agenda del día.
- **👑 Administrador:** el responsable del lavadero, que configura servicios, precios, horarios, puestos y empleados.

### 1.3 Alcance

El prototipo cubre:

- Consulta de servicios, duraciones y tarifas por tipo de vehículo.
- Consulta de horarios libres de un servicio en una fecha.
- Reserva con confirmación automática si hay cupo.
- Modificación de fecha y cancelación de reservas, con sus plazos.
- Avisos al cliente: confirmación, dos recordatorios, cambio y cancelación.
- Agenda del día y cambio de estado de la atención (iniciar y finalizar).
- Configuración del lavadero, servicios, tipos de vehículo, tarifas, horario, puestos, reglas de reserva y empleados.
- Reportes por periodo.

### 1.4 Qué no hace el prototipo

- No cobra ni maneja dinero: solo **muestra** precios. No hay pagos en línea, facturación ni contabilidad.
- No lleva inventario de insumos ni nómina.
- No recoge ni entrega vehículos a domicilio.
- No tiene aplicación móvil ni página web: Telegram es la única interfaz.
- El empleado no crea reservas presenciales ni ve reportes.
- No registra "no se presentó": una reserva confirmada que no se atiende sigue confirmada.
- No hay un superadministrador de la plataforma: cada lavadero tiene su propio administrador.
- Al modificar una reserva solo cambian la fecha y la hora; para cambiar de servicio o de tipo de vehículo hay que cancelar y reservar de nuevo.
- El administrador no recibe avisos automáticos; los avisos son solo para el cliente.

### 1.5 Convenciones de este manual

- Los botones se escriben en negrita y entre corchetes, tal como aparecen en el bot, con su emoji: **[🚗 Reservar turno]**.
- Los comandos y lo que tú escribes van en formato de código: `/start`, `dd/mm/aaaa`.
- Los ejemplos de mensajes usan datos inventados (por ejemplo, "Lavadero Centro", "Lavado completo", "Auto", "$15.000"). En tu lavadero verás sus datos reales.
- Las fechas se muestran en la zona horaria del lavadero.

---

## 2. Primeros pasos

### 2.1 Abrir el bot en Telegram

1. Abre Telegram en tu celular o en el computador.
2. Busca el bot por su nombre de usuario, **@<usuario_del_bot>** (se llama **ReservaLavaderoApp**), o abre el **enlace del lavadero** que te compartió el administrador. Ese enlace lleva el identificador del lavadero y equivale a enviar `/start <identificador_del_lavadero>`.
3. Toca **Iniciar** (o envía `/start`).

> Si el administrador te compartió el enlace, úsalo la primera vez: así el bot sabe en qué lavadero te registras.

> **Datos del bot:** el nombre del bot es **ReservaLavaderoApp** y su ID numérico de Telegram es **5255330973**. El ID numérico identifica al bot, pero para encontrarlo en Telegram se busca por su nombre de usuario (**@<usuario_del_bot>**), no por el ID.

![Bienvenida de /start con el menú del cliente](img/2.1.png)

### 2.2 Registrarte con /start

**Si es tu primera vez en ese lavadero:**

1. Abre el enlace del lavadero. El bot responde:
   ```
   👋 Hola. Para registrarte escribe tu nombre.
   ```
2. Escribe tu nombre y envíalo.
3. El bot confirma tu registro y muestra el menú de tu rol:
   ```
   ✅ Listo, Ana. Quedaste registrado. Tu rol en este lavadero es 🚗 cliente. Elige una opción:
   ```

Si envías algo que no es texto (una foto, un sticker), el bot responde "⚠️ Escribe tu nombre con texto, por favor." Si tocas **[❌ Cancelar]** durante el registro, el bot responde "↩️ Listo, cancelado. Para empezar de nuevo usa el enlace del lavadero."

**Si ya estás registrado:**

- Con el enlace del lavadero, el bot te reconoce y muestra tu menú: "👋 Hola, Ana. Tu rol en este lavadero es 🚗 cliente. Elige una opción:".
- Con `/start` sin enlace, el bot te reconoce solo si tienes perfil activo en **un único** lavadero. Si tienes perfil en varios lavaderos, o en ninguno, te pide usar el enlace del lavadero.

> Un usuario tiene un solo rol en cada lavadero. Si abres el enlace de otro lavadero, se crea un perfil nuevo en ese lavadero.

### 2.3 Cómo funcionan los botones

- Casi todo se hace tocando botones que aparecen debajo de cada mensaje.
- Cuando una lista es larga, se divide en páginas con **[◀️ Anterior]** y **[Siguiente ▶️]**.
- Algunos pasos te piden escribir un dato (tu nombre, una fecha, un precio). El mensaje te dice el formato y trae un ejemplo.
- Las acciones importantes (reservar, modificar, cancelar, guardar) siempre muestran un resumen y esperan tu confirmación. Si no confirmas, no se guarda nada.
- Usa siempre los botones del **último** mensaje. Un botón de una pantalla vieja puede responder "Esta pantalla ya no está vigente..." o no responder (ver [Limitaciones](#10-limitaciones-conocidas-del-prototipo)).

![Menú del cliente](img/2.2.png)

### 2.4 El botón Cancelar

El botón **[❌ Cancelar]** sube **un nivel**:

- **En un paso donde escribes o confirmas algo:** abandona la operación sin guardar nada y vuelve a la pantalla desde donde empezaste. Verás un mensaje como "↩️ Listo, no se hizo ningún cambio."
- **En un menú, una lista o un detalle:** vuelve a la pantalla anterior (por ejemplo, del detalle de una reserva a la lista).
- **En el menú de una opción principal:** vuelve al menú principal de tu rol.

También puedes escribir `/cancelar`, que hace lo mismo que el botón.

En "Reservar turno", Cancelar retrocede un paso a la vez (de la hora a la fecha, de la fecha al servicio...). En el primer paso, sale al menú con "↩️ Listo, no se creó ninguna reserva."

### 2.5 El menú de comandos

Telegram muestra un botón de menú junto al campo de texto con los comandos del bot:

| Comando | Qué hace |
|---|---|
| `/start` | Iniciar: te registra o te reconoce y muestra el menú de tu rol. |
| `/miid` | Ver mi ID de Telegram: muestra tu número de ID para que el administrador te vincule como empleado. |
| `/demo_rol` | Demo: cambiar mi rol. Muestra tres botones de rol. Solo existe cuando el bot está en modo de demostración. |

Además, `/cancelar` funciona en cualquier momento aunque no aparezca en el menú.

Ejemplo de `/miid`:
```
🆔 Tu ID de Telegram es: 123456789
Entrégalo al administrador del lavadero si te va a vincular como 🧽 empleado.
```

### 2.6 Cambiar de rol en la demostración: /demo_rol

`/demo_rol` es una herramienta **solo para pruebas y demostraciones**. No forma parte del producto: solo existe cuando el bot se inició con el modo demo activado (si no está activo, el comando no aparece en el menú y el bot responde "El modo demo no está activo."), y solo actúa en el lavadero de demostración.

1. Asegúrate de tener perfil en el lavadero de demostración (abre antes su enlace con `/start`).
2. Envía `/demo_rol` sin nada más. El bot responde con tres botones de rol, uno por fila:
   ```
   Elige el rol que quieres probar en el lavadero de demostración:
   ```
   **[🚗 Cliente]**, **[🧽 Empleado]** y **[👑 Administrador]**.
3. Toca el botón del rol que quieres. El mensaje se edita con el resultado y los botones desaparecen:
   ```
   ✅ Listo. Tu rol pasó de 🚗 cliente a 🧽 empleado.
   ```
   Si tocas el rol que ya tienes, el bot responde igual: "Tu rol pasó de X a X".
4. **Envía `/start`** para ver el menú del nuevo rol. El menú no cambia solo.

**Atajo:** también puedes escribir el rol directamente, por ejemplo `/demo_rol administrador`. Los roles válidos son `cliente`, `empleado` y `administrador`. Si escribes un rol que no existe, el bot responde "Rol no válido." y muestra el uso: "Uso: /demo_rol <cliente|empleado|administrador>".

Otros mensajes posibles: "Este botón ya no está disponible. Envía /demo_rol de nuevo." (tocaste un botón viejo), "El modo demo no está activo." y "No tienes perfil activo en el lavadero demo. Primero abre /start con su enlace."

![Menú de /demo_rol con los botones Cliente, Empleado y Administrador](img/2.3.png)

---

## 3. Roles y permisos

Cada usuario tiene un único rol en cada lavadero. Esta tabla resume qué puede hacer cada uno:

| Acción | 🚗 Cliente | 🧽 Empleado | 👑 Administrador |
|---|---|---|---|
| Ver servicios y tarifas | Sí | No | No (los gestiona en Servicios y tarifas) |
| Ver disponibilidad | Sí | No | No |
| Reservar turno (para sí mismo) | Sí | No | No |
| Ver sus reservas e historial | Sí (solo las suyas) | No | No |
| Modificar fecha o cancelar | Sí, sus reservas confirmadas, con al menos 2 h de anticipación | No | Sí, cualquier reserva confirmada del lavadero, sin el límite de 2 h |
| Recibir avisos de su reserva | Sí | No | No |
| Ver la agenda del día y el detalle | No | Sí | Sí |
| Iniciar atención y finalizar | No | Sí (cualquier reserva del lavadero) | No |
| Servicios, tipos de vehículo y tarifas | No | No | Sí |
| Configuración, horario, puestos y reglas | No | No | Sí |
| Vincular y desactivar empleados | No | No | Sí |
| Reportes | No | No | Sí |

Si intentas algo que tu rol no permite, el bot responde "⚠️ No puedes hacer esto con tu rol."

### 3.1 Menú principal de cada rol

| Rol | Botones del menú principal |
|---|---|
| 🚗 Cliente | **[🚗 Reservar turno]** **[📋 Mis reservas]** **[💲 Ver servicios y tarifas]** **[🔎 Ver disponibilidad]** |
| 🧽 Empleado | **[📅 Agenda del día]** **[🧽 Atender reservas]** |
| 👑 Administrador | **[📅 Agenda del día]** **[💲 Servicios y tarifas]** **[⚙️ Configuración]** **[🕒 Horarios y puestos]** **[👥 Empleados]** **[📊 Reportes]** |

![Menú del empleado](img/3.1.png)

![Menú del administrador](img/3.2.png)

---

## 4. Guía del cliente

### 4.1 Ver servicios y tarifas

Consulta qué servicios ofrece el lavadero, cuánto duran y cuánto cuestan para tu tipo de vehículo. Es solo de consulta: para reservar usa **[🚗 Reservar turno]**.

1. En el menú, toca **[💲 Ver servicios y tarifas]**.
2. El bot lista los servicios activos, ordenados por nombre, de a 10 por página:
   ```
   💲 Servicios del lavadero. Toca uno para ver su duración y precio:
   1. Lavado completo: Lavado exterior e interior
   2. Lavado sencillo
   ```
3. Toca el botón con el nombre del servicio. Verás su descripción, su duración y el precio para cada tipo de vehículo:
   ```
   🧽 Servicio: Lavado completo
   📝 Descripción: Lavado exterior e interior
   ⏱️ Duración: 45 min
   💲 Precios por tipo de vehículo:
   Auto: $15.000
   Moto: sin precio
   Toca un tipo de vehículo para ver el detalle.
   ```
4. Toca tu tipo de vehículo para ver el detalle del par:
   ```
   💲 Lavado completo para Auto: 45 min, $15.000
   ```
5. Desde ahí puedes tocar **[🔁 Elegir otro tipo]** o **[🔁 Ver otros servicios]**.

Si un tipo de vehículo no tiene precio para ese servicio, verás "⚠️ Lavado completo no está disponible para Moto. No es posible reservarlo." Si el lavadero no tiene servicios activos, verás "📭 No hay servicios disponibles en este momento."

![Lista de servicios del lavadero](img/4.1.png)

### 4.2 Ver disponibilidad

Consulta qué horas están libres para un servicio en una fecha. La disponibilidad depende de la duración del servicio y de los puestos del lavadero; no depende del tipo de vehículo, por eso aquí no se pregunta.

1. En el menú, toca **[🔎 Ver disponibilidad]**.
2. Elige el servicio (lista paginada, de a 8):
   ```
   🔎 ¿De qué servicio quieres ver la disponibilidad?
   1. Lavado completo - 45 min
   ```
3. Elige la fecha. Solo aparecen los días en que el lavadero atiende y que están dentro del plazo para reservar (por defecto, desde 2 horas hasta 30 días desde ahora). Los botones muestran la fecha corta, por ejemplo `sáb 05/12`.
4. El bot muestra las horas libres para empezar, en líneas de 6:
   ```
   🔎 Lavado completo, sáb 05/12/2026
   ⏱️ Duración: 45 min
   🕒 Horas libres para empezar:
   08:00  08:30  09:00  10:30  11:00  14:00
   La disponibilidad puede cambiar; se confirma al reservar.
   ```
5. Con los botones puedes:
   - **[🔄 Actualizar]**: vuelve a consultar con los datos más recientes.
   - **[🔁 Otra fecha]**: vuelve a la lista de fechas.
   - **[🚗 Reservar este servicio]**: abre "Reservar turno" desde el primer paso (no lleva el servicio ni la fecha elegidos).

**Si no hay cupo ese día:** el bot sugiere hasta 5 fechas cercanas que sí tienen cupo, como botones:
```
📭 No hay horas libres para Lavado completo el sáb 05/12/2026.
📆 Estas otras fechas tienen cupo:
```
Toca una fecha sugerida para ver sus horas, o **[🔁 Otra fecha]**. Si ningún día del plazo tiene cupo, verás "No hay disponibilidad en los próximos N días." y solo el botón **[🔄 Actualizar]**.

> Ver disponibilidad no aparta el cupo. Otra persona puede reservar la misma hora antes que tú; la reserva siempre se valida de nuevo al confirmar.

![Elegir el día y ver las horas libres de un servicio](img/4.2.png)

![Fechas sugeridas cuando no hay cupo](img/4.3.png)

### 4.3 Reservar turno

La reserva se confirma automáticamente si hay cupo durante toda la duración del servicio. El bot te pide los datos en este orden: tipo de vehículo, servicio, fecha, hora y observaciones.

1. En el menú, toca **[🚗 Reservar turno]**.
2. **Tipo de vehículo:** el bot pregunta "🚗 ¿Qué tipo de vehículo tienes?". Toca el tuyo (por ejemplo, `Auto`).
3. **Servicio:** el bot muestra solo los servicios que tienen precio para tu tipo de vehículo:
   ```
   🚗 Vehículo: Auto
   🧽 ¿Qué servicio quieres?
   1. Lavado completo - $15.000 - 45 min
   ```
   Toca el botón del servicio (muestra nombre y precio).
4. **Fecha:** "📆 ¿Para qué día?". Toca una fecha (`sáb 05/12`). Solo aparecen los días con atención dentro del plazo para reservar.
5. **Hora:** "🕒 ¿A qué hora?". Toca una hora libre (`10:00`). Solo aparecen horas en las que el servicio cabe completo antes del cierre y hay puesto libre.
6. **Observaciones (opcional):** escribe una nota de hasta 300 caracteres o toca **[⏭️ Omitir]**.
7. **Resumen:** revisa los datos:
   ```
   📋 Revisa tu reserva:
   🚗 Vehículo: Auto
   🧽 Servicio: Lavado completo
   📆 Fecha: sáb 05/12/2026
   🕒 Hora: 10:00
   💲 Precio: $15.000
   ⏱️ Duración: 45 min
   📝 Observaciones: ninguna
   ❓ ¿Confirmas?
   ```
8. Toca **[✅ Confirmar]**. El bot responde "✅ Reserva confirmada" con los mismos datos y el botón **[🏠 Volver al menú]**.

Unos segundos después recibes además el aviso de confirmación (ver [4.7 Avisos que recibes](#47-avisos-que-recibes)).

**Si la hora se ocupó mientras confirmabas:** el bot responde "⚠️ Ese horario ya no está disponible. Estas horas del mismo día sí están libres:" y muestra hasta 5 horas como botones, más **[🔁 Elegir otra hora]**. Al tocar una hora vuelves al resumen con esa hora.

**Si tocas Confirmar dos veces:** no se crea una reserva duplicada. El bot responde "⚠️ Tu reserva ya estaba registrada" con los datos de la misma reserva.

> El precio y la duración quedan guardados en tu reserva. Si el lavadero cambia la tarifa después, tu reserva conserva el precio con el que la hiciste.

![Resumen "Revisa tu reserva" con Confirmar y Cancelar](img/4.4.png)

![Reserva confirmada y aviso de confirmación](img/4.5.png)

### 4.4 Mis reservas

1. En el menú, toca **[📋 Mis reservas]**. El bot pregunta "📋 Mis reservas. ¿Qué quieres ver?".
2. Elige una vista:
   - **[📅 Próximas]**: tus reservas confirmadas o en atención que aún no terminaron, de la más cercana a la más lejana. Desde aquí puedes modificar o cancelar.
   - **[📋 Historial]**: todas tus reservas, de la más reciente a la más antigua. Toca **[✅ Solo realizadas]** para ver solo las finalizadas y **[📋 Ver todas]** para quitar el filtro.
3. Las listas muestran 5 reservas por página:
   ```
   📋 Próximas reservas
   1. 05/12/2026 10:00 - Lavado completo (Auto) - 🟢 Confirmada - $15.000
   Toca una reserva para ver el detalle.
   ```
4. Toca una reserva para ver su detalle:
   ```
   🧽 Servicio: Lavado completo
   🚗 Vehículo: Auto
   📆 Inicio: 05/12/2026 10:00
   🕒 Fin: 05/12/2026 11:00
   ⏱️ Duración: 45 min
   💲 Precio: $15.000
   Estado: 🟢 Confirmada
   📝 Observaciones: ninguna
   ```
5. Si la reserva está **🟢 Confirmada**, el detalle trae **[📆 Modificar fecha]** y **[🚫 Cancelar esta reserva]**. En los demás estados solo verás **[◀️ Volver a la lista]**.

Mensajes cuando no hay datos: "📭 Aún no tienes reservas.", "📭 No tienes reservas próximas." y "📭 Aún no tienes servicios realizados."

![Mis reservas: Próximas, Historial y lista de reservas](img/4.6.png)

![Detalle de una reserva confirmada](img/4.7.png)

### 4.5 Modificar la fecha de una reserva

Solo cambian la fecha y la hora. El servicio, el tipo de vehículo, el precio, la duración y las observaciones se conservan.

**Condiciones (valores por defecto, el lavadero puede cambiarlos):**

- La reserva debe estar **🟢 Confirmada**.
- Deben faltar **2 horas o más** para la cita original. Con exactamente 2 horas sí se permite.
- La nueva fecha debe cumplir el plazo para reservar: al menos 2 horas y como máximo 30 días desde ahora.
- La nueva hora debe tener cupo. Tu propia reserva no cuenta como ocupada, así que puedes moverla a una hora que se cruce con la actual.

**Pasos:**

1. Abre **[📋 Mis reservas]** → **[📅 Próximas]** → toca la reserva.
2. Toca **[📆 Modificar fecha]**. El bot muestra la reserva actual y pregunta "¿Para qué día quieres moverla?".
3. Toca la nueva fecha y luego la nueva hora.
4. Revisa el resumen "antes y después":
   ```
   🔄 Vas a mover tu reserva:
   🧽 Servicio: Lavado completo
   🚗 Vehículo: Auto
   📆 Antes: 05/12/2026 10:00
   📆 Después: 07/12/2026 15:00
   💲 Precio: $15.000
   ❓ ¿Confirmas?
   ```
5. Toca **[✅ Sí, mover reserva]**. El bot responde "✅ Reserva modificada." con el nuevo inicio y fin, y el botón **[📋 Ver mis reservas]**.

Si la nueva hora ya no tiene cupo, el bot ofrece hasta 5 horas libres del mismo día y **[🔁 Elegir otra hora]**; tu reserva original no cambia. Si eliges la misma fecha y hora que ya tenías, verás "⚠️ La nueva fecha es igual a la actual. Elige otra hora."

En este flujo, **[❌ Cancelar]** vuelve directamente al detalle de la reserva sin cambiar nada.

![Resumen de modificación](img/4.8.png)

### 4.6 Cancelar una reserva

**Condiciones:** la reserva debe estar **🟢 Confirmada** y deben faltar **2 horas o más** para la cita (valor por defecto, inclusivo). Al cancelar, el cupo queda libre de inmediato para otros clientes.

1. Abre **[📋 Mis reservas]** → **[📅 Próximas]** → toca la reserva.
2. Toca **[🚫 Cancelar esta reserva]**. El bot muestra el resumen:
   ```
   🚫 Vas a cancelar esta reserva:
   🧽 Servicio: Lavado completo
   🚗 Vehículo: Auto
   📆 Fecha: 05/12/2026 10:00
   💲 Precio: $15.000
   ❓ ¿Confirmas?
   ```
3. Toca **[✅ Sí, cancelar reserva]**. El bot responde "❌ Reserva cancelada. El horario quedó libre."

Ojo: **[❌ Cancelar]** (navegación) y **[🚫 Cancelar esta reserva]** son botones distintos. El primero solo sale de la pantalla y no toca tu reserva; el segundo inicia la cancelación.

Si tocas **[✅ Sí, cancelar reserva]** dos veces, el bot responde "⚠️ Tu reserva ya estaba cancelada."

**Plazos para cambiar una reserva:**

| Acción | Cliente | Administrador |
|---|---|---|
| Reservar | Inicio entre 2 horas y 30 días desde ahora | No reserva |
| Modificar fecha | Reserva confirmada, a 2 horas o más de la cita; nueva fecha entre 2 horas y 30 días desde ahora | Reserva confirmada, sin límite de 2 horas; nueva fecha futura (el bot ofrece los próximos 60 días con atención) |
| Cancelar | Reserva confirmada, a 2 horas o más de la cita | Reserva confirmada, sin límite de 2 horas |

Los valores de 2 horas y 30 días son los de fábrica; el administrador puede cambiarlos en **[⚙️ Configuración]** → **[📏 Editar reglas]**.

![Resumen "Vas a cancelar esta reserva", reserva cancelada y aviso](img/4.9.png)

### 4.7 Avisos que recibes

El bot te envía avisos automáticos sobre tus reservas. El sistema los revisa cada 30 segundos, así que pueden tardar unos segundos en llegar.

| Aviso | Cuándo llega | Primera línea del mensaje |
|---|---|---|
| Confirmación | Al crear la reserva (es el único aviso con el precio) | ✅ Tu reserva quedó confirmada. |
| Recordatorio 1 | 24 horas antes de la cita (valor por defecto) | ⏰ Recordatorio de tu reserva. |
| Recordatorio 2 | 1 hora antes de la cita (valor por defecto) | ⏰ Recordatorio de tu reserva. |
| Cambio | Cuando tú o el administrador cambian la fecha | 🔄 Tu reserva cambió de fecha. |
| Cancelación | Cuando tú o el administrador cancelan la reserva | ❌ Tu reserva fue cancelada. |

Ejemplo de recordatorio:
```
⏰ Recordatorio de tu reserva.
🏪 Lavadero: Lavadero Centro
🧽 Servicio: Lavado completo
🚗 Vehículo: Auto
📆 Fecha: 05/12/2026 10:00
```

Reglas de los recordatorios:

- Si reservas cuando faltan menos de 24 horas, el recordatorio de 24 horas no se programa; el de 1 hora sí, si todavía está a tiempo.
- Si la reserva se modifica, los recordatorios pendientes se reemplazan por otros con la nueva fecha. Si se cancela, se anulan.
- Un recordatorio solo se envía si la reserva sigue confirmada y la cita no ha pasado. Si el bot estuvo detenido y el recordatorio lleva más de 15 minutos de retraso, ya no se envía. La confirmación, el cambio y la cancelación sí se envían aunque lleguen tarde.
- Si bloqueaste el bot en Telegram, no recibirás avisos.

![Recordatorio recibido](img/4.10.png)

---

## 5. Guía del empleado

### 5.1 Agenda del día

1. En el menú, toca **[📅 Agenda del día]** o **[🧽 Atender reservas]**. Los dos abren la misma pantalla.
2. El bot muestra las reservas **confirmadas** y **en atención** de hoy, ordenadas por hora de inicio, 8 por página:
   ```
   📅 Agenda del sáb 05/12/2026 (2 en total):
   08:00-09:00 · Lavado completo · Auto · Ana · 🟢 Confirmada
   10:00-11:00 · Lavado sencillo · Moto · Luis · 🟡 En atención
   Toca una reserva para ver el detalle.
   ```
3. Para cambiar de día usa **[◀️ Ayer]**, **[Mañana ▶️]** o **[🔁 Otra fecha]**. Con Otra fecha escribe la fecha como `dd/mm/aaaa` (ejemplo: `25/11/2026`).
4. Toca **[🔄 Actualizar]** para releer la agenda. La agenda no se refresca sola.

Las reservas finalizadas y canceladas no aparecen en la agenda. Si no hay reservas activas ese día, verás "📭 No hay actividad para ese día."

![Agenda del día](img/5.1.png)

### 5.2 Atender reservas: iniciar y finalizar

1. En la agenda, toca una reserva. El detalle muestra cliente, vehículo, servicio, inicio, fin, duración, precio, estado y observaciones:
   ```
   👤 Cliente: Ana
   🚗 Vehículo: Auto
   🧽 Servicio: Lavado completo
   📆 Inicio: 05/12/2026 08:00
   🕒 Fin: 05/12/2026 09:00
   ⏱️ Duración: 45 min
   💲 Precio: $15.000
   Estado: 🟢 Confirmada
   📝 Observaciones: ninguna
   ```
2. Cuando el vehículo empieza a ser atendido, toca **[▶️ Iniciar atención]**. El bot responde "✅ Listo, la reserva quedó en atención." y el estado pasa a **🟡 En atención**.
3. Cuando terminas, abre de nuevo el detalle y toca **[✅ Finalizar]**. El bot responde "✅ Listo, el servicio quedó finalizado." y el estado pasa a **✅ Finalizada**.
4. Toca **[◀️ Volver a la agenda]** para regresar.

Detalles:

- Iniciar solo aparece en reservas confirmadas y Finalizar solo en reservas en atención. No se puede pasar directo de confirmada a finalizada ni volver atrás.
- Puedes iniciar o finalizar antes o después de la hora de la cita.
- Cualquier empleado activo puede atender cualquier reserva del lavadero.
- Si tocas el botón dos veces, el bot responde "⚠️ La reserva ya estaba en atención." o "⚠️ La reserva ya estaba finalizada." sin error.
- Una reserva cancelada no muestra datos: "⚠️ La reserva ya no está activa."

![Detalle de una reserva para el empleado](img/5.2.png)

---

## 6. Guía del administrador

### 6.1 Agenda con gestión

El administrador abre **[📅 Agenda del día]** igual que el empleado (ver [5.1](#51-agenda-del-día)), con la misma navegación por fechas. Diferencias:

- **No** cambia estados: no verá **[▶️ Iniciar atención]** ni **[✅ Finalizar]**.
- En el detalle de una reserva **🟢 Confirmada** verá **[📆 Modificar fecha]** y **[🚫 Cancelar esta reserva]**, para gestionar imprevistos a nombre del cliente.
- Las reservas en atención, finalizadas o canceladas no se pueden modificar ni cancelar.

El cliente siempre recibe el aviso de cambio o de cancelación. El administrador ve el resultado en pantalla y no recibe avisos.

![Detalle de una reserva para el administrador](img/6.1.png)

#### 6.1.1 Modificar la fecha a nombre del cliente

1. En la agenda, toca la reserva y luego **[📆 Modificar fecha]**.
2. El bot muestra cliente, servicio y fecha actual, y pregunta "¿Para qué día quieres moverla?". Ofrece los próximos 60 días con atención, sin el límite de 2 horas ni el de 30 días.
3. Toca la fecha y la hora nuevas.
4. Revisa el resumen:
   ```
   🔄 Vas a mover la reserva de Ana:
   🧽 Servicio: Lavado completo
   🚗 Vehículo: Auto
   📆 Antes: 05/12/2026 08:00
   📆 Después: 05/12/2026 15:00
   💲 Precio: $15.000
   ❓ ¿Confirmas?
   ```
5. Toca **[✅ Sí, mover reserva]**. El bot responde "✅ Reserva modificada." y ofrece **[◀️ Volver a la agenda]**.

La nueva hora debe ser futura, estar dentro del horario y tener cupo. Si no hay cupo, el bot ofrece hasta 5 horas libres del mismo día y **[🔁 Elegir otra hora]**. También puedes mover o cancelar una reserva confirmada cuya hora ya pasó sin atenderse.

#### 6.1.2 Cancelar a nombre del cliente

1. En la agenda, toca la reserva y luego **[🚫 Cancelar esta reserva]**.
2. El bot muestra "🚫 Vas a cancelar la reserva de Ana:" con servicio, vehículo, fecha y precio.
3. Toca **[✅ Sí, cancelar reserva]**. El bot responde "❌ Reserva cancelada. El horario quedó libre."

### 6.2 Servicios y tarifas

En el menú, toca **[💲 Servicios y tarifas]**. El bot pregunta "💲 Servicios y tarifas. ¿Qué quieres gestionar?" y ofrece **[🧽 Servicios]**, **[🚗 Tipos de vehículo]** y **[💲 Tarifas]**.

> Los servicios, tipos y tarifas no se borran: se desactivan. Desactivar no cancela las reservas ya hechas; solo deja de ofrecerse para reservas nuevas.

![Menú de servicios y tarifas](img/6.2.png)

#### 6.2.1 Servicios

1. Toca **[🧽 Servicios]**. Verás **[📋 Ver servicios]** y **[➕ Crear servicio]**.
2. **Crear un servicio:**
   1. Toca **[➕ Crear servicio]**.
   2. Escribe el nombre (máximo 120 caracteres).
   3. Escribe la duración en minutos, como número entero (por ejemplo, `45`). Máximo 1440.
   4. Escribe una descripción (opcional, máximo 1000 caracteres) o toca **[⏭️ Sin descripción]**.
   5. Revisa el resumen y toca **[✅ Crear servicio]**. El bot responde "✅ Listo. El servicio Lavado completo quedó creado y activo."
3. **Editar o cambiar el estado:**
   1. Toca **[📋 Ver servicios]** y luego el servicio.
   2. Toca **[✏️ Editar]** y elige **[✏️ Nombre]**, **[⏱️ Duración]** o **[📝 Descripción]**. Para borrar la descripción escribe `-`.
   3. Escribe el nuevo valor, revisa "Antes / Ahora" y toca **[✅ Guardar cambio]**.
   4. Para dejar de ofrecer un servicio, toca **[🔒 Desactivar]** y confirma con **[✅ Desactivar]**. Para volver a ofrecerlo, **[🔓 Activar]** y **[✅ Activar]**.

Una duración que no es múltiplo de 30 se guarda tal cual, pero la reserva ocupa bloques completos de 30 minutos: 45 minutos ocupan 60, y 61 minutos ocupan 90.

#### 6.2.2 Tipos de vehículo

1. Toca **[🚗 Tipos de vehículo]**. Verás la lista (los inactivos dicen "(inactivo)") y **[➕ Crear tipo]**.
2. **Crear:** toca **[➕ Crear tipo]**, escribe el nombre (por ejemplo, `Moto`) y toca **[✅ Crear tipo]**.
3. **Editar:** toca el tipo, luego **[✏️ Editar nombre]**, escribe el nuevo nombre y toca **[✅ Guardar cambio]**.
4. **Desactivar o activar:** desde el detalle del tipo, **[🔒 Desactivar]** o **[🔓 Activar]** y confirma.

#### 6.2.3 Tarifas

La tarifa es el precio de un servicio para un tipo de vehículo. Un par sin tarifa **no se puede reservar**.

1. Toca **[💲 Tarifas]** y elige el servicio.
2. El bot lista los tipos de vehículo con su precio actual o "Sin tarifa". Toca un tipo.
3. Escribe el precio en pesos, solo con números, sin puntos, comas ni símbolos (por ejemplo, `15000`). Debe ser mayor que 0 y como máximo 10.000.000.
4. Revisa el resumen (precio antes y ahora) y toca **[✅ Guardar tarifa]**. El bot responde "✅ Listo. Lavado completo para Auto cuesta $15.000."
5. Continúa con **[💲 Ver tarifas del servicio]**, **[🔁 Elegir otro servicio]** o **[◀️ Volver]**.

Las reservas ya hechas conservan su precio. Puedes definir la tarifa de un servicio o tipo inactivo; se ofrecerá cuando ambos estén activos.

### 6.3 Configuración del lavadero

En el menú, toca **[⚙️ Configuración]**. Verás **[📋 Ver configuración]**, **[✏️ Editar datos]**, **[🕒 Editar horario]** y **[📏 Editar reglas]**.

![Menú de configuración](img/6.3.png)

#### 6.3.1 Datos del lavadero

1. Toca **[✏️ Editar datos]**.
2. Escribe el nuevo nombre del lavadero o toca **[⏭️ Dejar igual]**.
3. Escribe la zona horaria (por ejemplo, `America/Bogota`) o toca **[⏭️ Dejar igual]**.
4. Revisa "Vas a guardar:" y toca **[✅ Guardar]**. El bot responde "✅ Datos guardados."

#### 6.3.2 Horario

El horario se edita **un día a la vez**; los demás días se conservan. Un día puede tener varios tramos (por ejemplo, mañana y tarde).

1. Toca **[🕒 Editar horario]**. El bot muestra el horario actual de la semana.
2. Toca el día: **[Lunes]**, **[Martes]**, **[Miércoles]**, **[Jueves]**, **[Viernes]**, **[Sábado]** o **[Domingo]**.
3. Escribe los tramos en formato `HH:MM-HH:MM`, separados por coma. Ejemplo: `08:00-12:00, 14:00-18:00`. Si ese día no se atiende, toca **[🚫 Día cerrado]**.
4. Revisa "Así quedará el horario..." y toca **[✅ Guardar]**. El bot responde "✅ Horario guardado."

La hora de cierre debe ser posterior a la de apertura. Reducir el horario no cancela las reservas que ya existen.

#### 6.3.3 Reglas de reserva

1. Toca **[📏 Editar reglas]**. El bot muestra los valores actuales.
2. Toca la regla que quieres cambiar.
3. Escribe el nuevo valor como número entero (por ejemplo, `2`).
4. Revisa "Vas a guardar:" y toca **[✅ Guardar]**. El bot responde "✅ Reglas guardadas."

| Regla (botón) | Valor por defecto | Para qué sirve |
|---|---|---|
| **[Anticipación mínima (horas)]** | 2 | Cuánto antes, como mínimo, se puede reservar. |
| **[Anticipación máxima (días)]** | 30 | Hasta cuántos días adelante se puede reservar. |
| **[Límite para modificar o cancelar (horas)]** | 2 | Cuánto antes de la cita puede el cliente modificar o cancelar. |
| **[Aviso 1 (horas antes de la cita)]** | 24 | Primer recordatorio. |
| **[Aviso 2 (horas antes de la cita)]** | 1 | Segundo recordatorio. |

Los valores deben ser positivos y el mínimo no puede superar al máximo. Los recordatorios ya programados no cambian si modificas los avisos; los nuevos valores aplican a las reservas siguientes.

### 6.4 Horarios y puestos

Los **puestos** son cuántos vehículos se pueden atender al mismo tiempo. El día se divide en franjas de 30 minutos; una hora se puede reservar solo si en **todas** las franjas que ocupa el servicio hay menos reservas activas que puestos.

1. En el menú, toca **[🕒 Horarios y puestos]**. El bot muestra los puestos actuales y ofrece **[🔢 Puestos]**, **[🕒 Horario de atención]** y **[⏱️ Duración de servicios]**.
2. **Puestos:**
   1. Toca **[🔢 Puestos]** y escribe el nuevo número (entero de 1 a 50).
   2. Revisa el resumen "Antes / Ahora". Si reduces los puestos y hay horas futuras con más reservas que el nuevo valor, el bot las advierte:
      ```
      ⚠️ Atención: con 1 puestos estas franjas quedarían en sobrecupo.
      - 05/12/2026 10:00: 2 reservas
      Las reservas existentes no se cancelan ni se modifican.
      ```
   3. Toca **[✅ Guardar]**. El bot responde "✅ Listo. Los puestos pasaron de 2 a 1. Aplican a las nuevas reservas."
3. **[🕒 Horario de atención]** abre el mismo flujo de [6.3.2 Horario](#632-horario).
4. **[⏱️ Duración de servicios]** abre la lista de servicios; la duración se edita como en [6.2.1 Servicios](#621-servicios).

![Menú de Horarios y puestos](img/6.4.png)

### 6.5 Empleados

1. En el menú, toca **[👥 Empleados]**. Verás **[📋 Ver empleados]** y **[➕ Vincular empleado]**.
2. **Vincular un empleado:**
   1. Pide a la persona que escriba `/miid` al bot y te entregue el número.
   2. Toca **[➕ Vincular empleado]** y escribe ese ID numérico.
   3. Escribe el nombre del empleado (opcional) o toca **[⏭️ Sin nombre]**. Si ya tiene perfil, se conserva su nombre.
   4. Revisa el resumen y toca **[✅ Vincular]**. El bot responde, por ejemplo, "✅ Listo. Luis quedó vinculado como 🧽 empleado."
3. **Desactivar un empleado:**
   1. Toca **[📋 Ver empleados]**. Cada empleado activo tiene un botón "🔒 Desactivar: <nombre>".
   2. Tócalo y confirma con **[✅ Desactivar]**. Pierde el acceso de inmediato.

Si vinculas a alguien que ya es cliente del lavadero, pasa a ser empleado y conserva su historial. Si estaba desactivado, vuelve a ser empleado. No puedes vincular al administrador del lavadero.

![Lista de empleados](img/6.5.png)

### 6.6 Reportes

1. En el menú, toca **[📊 Reportes]**. El bot pregunta "📊 Reportes. ¿De qué periodo quieres el resumen?".
2. Elige el periodo:
   - **[📆 Hoy]**.
   - **[📆 Últimos 7 días]**: hoy y los 6 días anteriores.
   - **[📆 Últimos 30 días]**: hoy y los 29 días anteriores.
   - **[📅 Este mes]**: del día 1 del mes hasta hoy.
   - **[✏️ Rango de fechas]**: escribe dos fechas separadas por un espacio, con el formato `dd/mm/aaaa dd/mm/aaaa`. Ejemplo: `01/11/2026 30/11/2026`. El rango puede tener como máximo 366 días y se incluyen ambas fechas.
3. La página 1 es el resumen, con cuatro secciones:

| Sección | Qué muestra |
|---|---|
| 1. Reservas por periodo | Total y cantidad por estado. El detalle por día está en las páginas siguientes. |
| 2. Servicios más solicitados | Los 5 servicios con más reservas no canceladas. |
| 3. Ocupación | Porcentaje de franjas de 30 minutos ocupadas sobre las disponibles (horario × puestos). |
| 4. Cancelaciones | Total, porcentaje sobre las reservas y cuántas canceló el cliente y cuántas el negocio. |

4. Usa **[◀️ Anterior]** y **[Siguiente ▶️]** para ver el detalle por día.
5. **[🔄 Actualizar]** vuelve a calcular el reporte con los datos más recientes. **[🔁 Otro periodo]** vuelve a la elección del periodo.

Ejemplo del inicio del resumen:
```
📊 Reporte del dom 01/11/2026 al lun 30/11/2026
🕒 Actualizado: 30/11/2026 18:00

📋 1. Reservas por periodo
Total: 12
- 🟢 Confirmada: 3
- 🟡 En atención: 0
- ✅ Finalizada: 7
- 🔴 Cancelada: 2
```

Si no hubo reservas, el resumen muestra ceros y "📭 Sin reservas en el periodo." Si el lavadero no tiene horario en el periodo, la ocupación dice "Sin horario de atención en el periodo."

![Resumen de un reporte](img/6.6.png)

---

## 7. Estados de una reserva

### 7.1 Los cuatro estados

| Estado | Indicador | Qué significa | ¿Ocupa cupo? |
|---|---|---|---|
| Confirmada | 🟢 | La reserva quedó registrada y está a la espera de la atención. | Sí |
| En atención | 🟡 | El empleado inició la atención del vehículo. | Sí |
| Finalizada | ✅ | El servicio terminó. | No |
| Cancelada | 🔴 | El cliente o el administrador la cancelaron. | No |

No existe un estado "pendiente": si hay cupo, la reserva se confirma de inmediato.

### 7.2 Ciclo de vida

```
                 Iniciar atención              Finalizar
 [🟢 Confirmada] ──────────────────▶ [🟡 En atención] ──────────▶ [✅ Finalizada]
        │                              (empleado)                  (empleado)
        │ Cancelar esta reserva
        │ (cliente o administrador)
        ▼
 [🔴 Cancelada]
```

- Solo una reserva **confirmada** se puede modificar o cancelar. Modificar la fecha no cambia el estado.
- Solo el empleado inicia y finaliza la atención.
- Finalizada y cancelada son estados finales: no se reabren ni se retroceden.
- Cada cambio queda registrado con la fecha y la persona que lo hizo.

---

## 8. Mensajes de error y cómo resolverlos

Cuando una consulta falla por un problema técnico, el bot ofrece el botón **[🔁 Reintentar]**, que repite la misma consulta. En los pasos de guardar, el reintento se hace tocando de nuevo el botón de confirmación (por ejemplo **[✅ Confirmar]** o **[✅ Guardar]**). Mientras no veas el mensaje de éxito, no se guardó ningún cambio.

| Mensaje | Causa | Qué hacer |
|---|---|---|
| ⚠️ El enlace no es válido. Usa el enlace del lavadero para empezar. | Abriste el bot sin enlace (o con uno incorrecto) y no tienes un único perfil activo. | Abre el enlace que te compartió el lavadero. |
| ⚠️ No tienes acceso a este lavadero. Usa el enlace del lavadero para registrarte. | No tienes perfil en ese lavadero. | Regístrate con el enlace del lavadero. |
| ⚠️ Tu acceso a este lavadero está desactivado. Habla con el administrador. | El administrador desactivó tu acceso. | Habla con el administrador del lavadero. |
| ⚠️ No puedes hacer esto con tu rol. | La opción no corresponde a tu rol. | Usa las opciones de tu menú. En la demo, cambia de rol con `/demo_rol` y luego `/start`. |
| ⚠️ No encontramos lo que buscas. | El dato no existe o pertenece a otro lavadero. | Vuelve al menú y ábrelo de nuevo desde la lista. |
| ⚠️ El servicio no está disponible en este momento. Intenta de nuevo en unos minutos. | Falla técnica inesperada. | Espera unos minutos e inténtalo otra vez. |
| ⚠️ No pudimos registrarte por un problema temporal. Envía tu nombre para reintentar. | Falló el registro. | Envía tu nombre de nuevo. |
| ⚠️ La sesión expiró, empieza de nuevo. | Se perdió el avance de la reserva (por ejemplo, el bot se reinició). | Empieza de nuevo con **[🚗 Reservar turno]**. |
| ⚠️ Esta pantalla ya no está vigente. ... | Tocaste un botón de un mensaje viejo. | Abre la opción de nuevo desde el menú. |
| ⚠️ Ese botón es de una pantalla anterior. Usa los botones del último mensaje o toca Cancelar. | Tocaste un botón que no corresponde al paso actual. | Usa los botones del último mensaje. |
| ⚠️ Ese horario ya no está disponible. | Otra persona tomó el cupo antes de que confirmaras. | Elige una de las horas sugeridas o **[🔁 Elegir otra hora]**. |
| ⚠️ Esa fecha no está permitida. Reserva con la anticipación mínima y máxima que define el lavadero. | La fecha está fuera del plazo (por defecto, entre 2 horas y 30 días). | Elige otra fecha de la lista. |
| ⚠️ Esa hora ya pasó. Elige otra fecha. | La hora elegida quedó en el pasado. | Elige otra fecha. |
| ⚠️ Esa hora queda fuera del horario de atención. Elige otra. | El servicio no termina antes del cierre o el día no tiene atención. | Elige otra hora. |
| ⚠️ Ese servicio ya no está disponible. Elige otro. | El administrador desactivó el servicio. | Elige otro servicio. |
| ⚠️ Ese tipo de vehículo ya no está disponible. Elige otro. | El administrador desactivó el tipo de vehículo. | Elige otro tipo. |
| ⚠️ Ese servicio no tiene precio para tu tipo de vehículo. Elige otro. | El par servicio y tipo no tiene tarifa. | Elige otro servicio o consulta con el lavadero. |
| ⚠️ Las observaciones son muy largas (máximo 300 caracteres). | La nota supera 300 caracteres. | Escribe una nota más corta o toca **[⏭️ Omitir]**. |
| ⚠️ No pudimos guardar la reserva. Toca Confirmar para reintentar o Cancelar. | Falla técnica al guardar. | Toca **[✅ Confirmar]** de nuevo; no se duplica la reserva. |
| ⚠️ Solo puedes modificar o cancelar una reserva con al menos 2 horas de anticipación. | Faltan menos de 2 horas para la cita. | Ya no puedes cambiarla desde el bot; el administrador sí puede hacerlo. |
| ⚠️ Solo se puede modificar o cancelar una reserva confirmada. | La reserva está en atención, finalizada o cancelada. | No hay acción posible sobre esa reserva. |
| ⚠️ La nueva fecha es igual a la actual. Elige otra hora. | Elegiste la misma fecha y hora que ya tenías. | Elige una fecha u hora distinta. |
| ⚠️ No pudimos guardar el cambio. Tu reserva sigue igual. Toca Reintentar o Cancelar. | Falla técnica al modificar. | Toca **[🔁 Reintentar]**. |
| ⚠️ No pudimos cancelar la reserva. Sigue igual. Toca Reintentar o Cancelar. | Falla técnica al cancelar. | Toca **[🔁 Reintentar]**. |
| ⚠️ No pudimos consultar la disponibilidad. Toca Reintentar o Cancelar. | Falla técnica al consultar. | Toca **[🔁 Reintentar]**. |
| ⚠️ Ese cambio de estado no está permitido. Actualiza la agenda para ver el estado actual. | La reserva cambió de estado (por ejemplo, la cancelaron). | Toca **[🔄 Actualizar]** en la agenda. |
| ⚠️ La reserva ya no está activa. | La reserva fue cancelada. | Vuelve a la agenda. |
| ⚠️ No entendí esa fecha. Escríbela como dd/mm/aaaa. Ejemplo: 25/11/2026. | La fecha escrita no existe o tiene otro formato. | Escríbela como `dd/mm/aaaa`. |
| ⚠️ No pudimos completar la operación. El estado no cambia. Toca Reintentar o Cancelar. | Falla técnica en la agenda. | Toca **[🔁 Reintentar]**. |
| ⚠️ Periodo no válido: ... | El rango tiene una fecha inexistente, el fin es anterior al inicio o supera 366 días. | Escribe el rango como `dd/mm/aaaa dd/mm/aaaa`. |
| ⚠️ No pudimos generar el reporte. Toca Reintentar o Cancelar. | Falla técnica en el reporte. | Toca **[🔁 Reintentar]**. |
| ⚠️ No entendí los tramos. Usa HH:MM-HH:MM, por ejemplo 08:00-12:00, 14:00-18:00. | El horario escrito no tiene el formato esperado. | Escríbelo como `08:00-12:00, 14:00-18:00`. |
| ⚠️ Escribe solo un número entero, por ejemplo 2. | El valor de una regla no es un número entero. | Escribe un número entero positivo. |
| ⚠️ El ID debe ser un número entero positivo, por ejemplo 123456789. Escríbelo de nuevo o toca Cancelar. | El ID de Telegram no es válido. | Pide a la persona su ID con `/miid`. |
| ⚠️ Ese usuario ya está vinculado como 🧽 empleado. No se hizo ningún cambio. | El ID ya es empleado activo. | No hace falta hacer nada. |
| ⚠️ No pudimos guardar los cambios. Toca Guardar para reintentar o Cancelar. | Falla técnica al guardar la configuración. | Toca **[✅ Guardar]** de nuevo. |
| El modo demo no está activo. | El bot no está en modo de demostración; `/demo_rol` solo existe en modo demo. | Usa el bot normal; `/demo_rol` solo funciona en la demo. |
| Este botón ya no está disponible. Envía /demo_rol de nuevo. | Tocaste un botón viejo de `/demo_rol`. | Envía `/demo_rol` de nuevo y toca el rol. |

---

## 9. Preguntas frecuentes

**¿Por qué no aparece un domingo (u otro día) en la lista de fechas?**
El bot solo ofrece los días en que el lavadero atiende y que están dentro del plazo para reservar. Si el lavadero tiene el domingo como "Cerrado" en su horario, ese día no aparece. Tampoco aparecen días a más de 30 días (valor por defecto).

**¿Por qué no veo una hora que debería estar libre?**
El servicio debe caber completo antes del cierre y debe haber un puesto libre en todas las franjas de 30 minutos que ocupa. Además, la hora debe estar al menos 2 horas en el futuro (valor por defecto).

**¿Qué pasa si quiero cancelar muy cerca de la hora?**
Si faltan menos de 2 horas para la cita, el bot no te deja cancelar ni modificar y responde "⚠️ Solo puedes modificar o cancelar una reserva con al menos 2 horas de anticipación." Con exactamente 2 horas sí se permite. El administrador del lavadero sí puede cancelarla o moverla.

**¿Por qué no me llegó un recordatorio?**
Puede ser porque: reservaste cuando ya faltaba menos tiempo que el del recordatorio (por ejemplo, menos de 24 horas); la reserva se canceló, se finalizó o se inició la atención; el bot estuvo detenido y el recordatorio quedó con más de 15 minutos de retraso; o bloqueaste el bot en Telegram.

**¿Puedo cambiar el servicio o el tipo de vehículo de una reserva?**
No. Al modificar solo cambian la fecha y la hora. Cancela la reserva y haz una nueva.

**Toqué Confirmar dos veces, ¿tengo dos reservas?**
No. El bot reconoce el segundo toque y responde "⚠️ Tu reserva ya estaba registrada".

**¿Cómo cambio de rol en la demo?**
Envía `/demo_rol`, toca el botón del rol (**[🚗 Cliente]**, **[🧽 Empleado]** o **[👑 Administrador]**) y luego envía `/start` para ver el nuevo menú. También puedes escribir el rol directamente, por ejemplo `/demo_rol cliente`. `/demo_rol` solo existe en modo demo y solo actúa en el lavadero de demostración.

**¿Cómo consigo mi ID para que me vinculen como empleado?**
Escribe `/miid` al bot y entrega el número al administrador.

**Toqué un botón y no pasó nada.**
Probablemente era de un mensaje viejo. Usa los botones del último mensaje o envía `/start` para volver al menú.

---

## 10. Limitaciones conocidas del prototipo

Estas limitaciones están registradas en `docs/MEJORAS-PENDIENTES.md`:

- Después de `/demo_rol` tienes que enviar `/start` para ver el menú del nuevo rol.
- Algunos botones de mensajes viejos no responden. Usa siempre el último mensaje.
- Los dos recordatorios (24 h y 1 h) tienen el mismo texto.
- Si cancelas una reserva en los primeros 30 segundos, puedes recibir juntos el aviso de confirmación y el de cancelación.
- Si tienes dos reservas idénticas (mismo servicio, tipo, fecha y hora), en "Mis reservas" se ven iguales y no se distinguen.
- El detalle de una reserva muestra la duración del servicio (por ejemplo, 45 min), aunque la hora de fin cuenta bloques completos de 30 minutos (fin a los 60 min).
- Dentro de "Modificar fecha", **[❌ Cancelar]** vuelve directo al detalle de la reserva, en lugar de retroceder un paso.
- El administrador, al modificar una reserva, solo puede elegir entre los próximos 60 días con atención.
- En "Otra fecha" de la agenda se aceptan fechas entre 1900 y 2200.
- En el rango de un reporte no se acepta " a " como separador (usa un espacio), y un texto suelto en el menú de periodos no recibe respuesta.
- El reporte clasifica quién canceló según el rol **actual** de esa persona: si un cliente canceló y después lo vincularon como empleado, su cancelación cuenta como del negocio.
- La ocupación del reporte usa el horario y los puestos actuales, no los que había en el pasado, y el detalle por día incluye los días con cero reservas.
- Algunos motivos de error que vienen del sistema todavía se muestran sin tildes (por ejemplo, "Zona horaria invalida").
- En "Ver servicios y tarifas" aparecen servicios y tipos de vehículo aunque no tengan precio; el bot muestra "sin precio" o avisa que no es posible reservarlo.
- La interfaz de Telegram se probó con mensajes simulados, no contra la API real de Telegram.

---

## 11. Glosario

| Término | Significado |
|---|---|
| Administrador | Responsable del lavadero. Configura el negocio, gestiona reservas y ve reportes. |
| Agenda | Lista de reservas confirmadas y en atención de un día. |
| Anticipación | Tiempo mínimo y máximo entre ahora y la hora de la cita para poder reservar. |
| Aviso | Mensaje automático que el bot envía al cliente: confirmación, recordatorio, cambio o cancelación. |
| Callback | Dato interno que lleva cada botón. No lo ves, pero por eso los botones viejos pueden dejar de funcionar. |
| Cliente | Persona que reserva turnos para su vehículo. |
| Cupo | Espacio libre para atender un vehículo en una franja. |
| Empleado | Personal del lavadero que atiende los vehículos y cambia el estado de la atención. |
| Enlace del lavadero | Enlace de inicio del bot que lleva el identificador del lavadero; sirve para registrarse. |
| Franja | Bloque de 30 minutos en que se divide el horario. Un servicio ocupa tantas franjas como necesite su duración. |
| ID de Telegram | Número que identifica tu cuenta de Telegram. Se consulta con `/miid`. |
| Lavadero | Establecimiento que usa el bot. Sus datos están separados de los de otros lavaderos. |
| Modo demo | Configuración de demostración que habilita `/demo_rol`, el comando que muestra los botones **[🚗 Cliente]**, **[🧽 Empleado]** y **[👑 Administrador]** para cambiar de rol. Fuera de ese modo el comando no existe. |
| Ocupación | Porcentaje de franjas ocupadas sobre las disponibles en un periodo. |
| Puestos | Cantidad de vehículos que el lavadero puede atender al mismo tiempo. |
| Recordatorio | Aviso antes de la cita; por defecto, 24 horas y 1 hora antes. |
| Reserva | Turno reservado por un cliente para un servicio, un tipo de vehículo, una fecha y una hora. |
| Rol | Papel del usuario en un lavadero: cliente, empleado o administrador. Hay uno por lavadero. |
| Servicio | Trabajo que ofrece el lavadero (por ejemplo, lavado completo), con su duración. |
| Sobrecupo | Situación en que una franja tiene más reservas activas que puestos, tras reducir los puestos. |
| Tarifa | Precio de un servicio para un tipo de vehículo. |
| Tipo de vehículo | Categoría del vehículo (por ejemplo, auto o moto) que define la tarifa. |
| Tramo | Intervalo de atención de un día, por ejemplo 08:00-12:00. |
| Zona horaria | Zona en la que el lavadero muestra fechas y horas, por ejemplo America/Bogota. |

---

## Anexo A. Trazabilidad

Relación entre cada sección del manual, la especificación (SPEC y criterios de aceptación) y el código de la interfaz de Telegram (`backend/src/interfaces/telegram/`). Las pruebas de cada criterio están en `docs/evidencia/matriz-AC-pruebas.md`.

| Sección del manual | SPEC / AC | Archivo del código |
|---|---|---|
| 2.1 y 2.2 Abrir el bot y registrarte | SPEC-015: AC-015-01, AC-015-02, AC-015-03, AC-015-05 | `handlers/comun.py`, `mensajes.py`, `errores.py` |
| 2.4 El botón Cancelar | AC-001-14, AC-006-14, AC-012-11, AC-014-17 | `handlers/navegacion.py` |
| 2.5 Menú de comandos (`/miid`) | SPEC-013: AC-013-04 | `app.py`, `handlers/comun.py` |
| 2.6 `/demo_rol` (botones de rol) | Fuera de las SPEC (`docs/DEMO.md`) | `handlers/demo.py`, `teclados.demo_roles()` |
| 3 Roles y permisos | BR-05, BR-06; AC-001-10, AC-002-10, AC-004-14, AC-006-09, AC-007-10, AC-008-10, AC-014-12, AC-015-04 | `mensajes.py` (`MENU`), `teclados.py` (`menu_por_rol`) |
| 4.1 Ver servicios y tarifas | SPEC-001: AC-001-01 a AC-001-14 | `handlers/consulta_tarifas.py` |
| 4.2 Ver disponibilidad | SPEC-002: AC-002-01, AC-002-02, AC-002-03, AC-002-06, AC-002-12, AC-002-13 | `handlers/disponibilidad.py` |
| 4.3 Reservar turno | SPEC-003: AC-003-01 a AC-003-12 | `handlers/reservas.py` |
| 4.4 Mis reservas | SPEC-006: AC-006-01 a AC-006-14 | `handlers/mis_reservas.py` |
| 4.5 Modificar la fecha | SPEC-004: AC-004-01 a AC-004-05, AC-004-09, AC-004-10, AC-004-15, AC-004-17 | `handlers/mis_reservas.py` |
| 4.6 Cancelar una reserva | SPEC-004: AC-004-06, AC-004-07, AC-004-08, AC-004-12, AC-004-18 | `handlers/mis_reservas.py` |
| 4.7 Avisos que recibes | SPEC-005: AC-005-01 a AC-005-07, AC-005-09, AC-005-11, AC-005-14 | `avisos.py`, `mensajes.py` |
| 5.1 Agenda del día | SPEC-007: AC-007-01, AC-007-07, AC-007-09, AC-007-16 | `handlers/agenda.py` |
| 5.2 Iniciar y finalizar | SPEC-007: AC-007-02 a AC-007-05, AC-007-08, AC-007-11, AC-007-12 | `handlers/agenda.py` |
| 6.1 Agenda con gestión | SPEC-008: AC-008-01 a AC-008-09, AC-008-12, AC-008-14, AC-008-17 | `handlers/agenda.py` |
| 6.2.1 Servicios | SPEC-010: AC-010-01 a AC-010-05 | `handlers/servicios.py` |
| 6.2.2 y 6.2.3 Tipos de vehículo y tarifas | SPEC-011: AC-011-01 a AC-011-11 | `handlers/tipos_tarifas.py` |
| 6.3 Configuración del lavadero | SPEC-009: AC-009-01 a AC-009-04 | `handlers/admin.py` |
| 6.4 Horarios y puestos | SPEC-012: AC-012-01 a AC-012-06, AC-012-09, AC-012-11, AC-012-12 | `handlers/horarios_puestos.py` |
| 6.5 Empleados | SPEC-013: AC-013-01, AC-013-02, AC-013-03 | `handlers/empleados.py` |
| 6.6 Reportes | SPEC-014: AC-014-01 a AC-014-11, AC-014-14, AC-014-15 | `handlers/reportes.py` |
| 7 Estados de una reserva | BR-13; AC-006-10 | `mensajes.py` (`mr_estado`), `emojis.py` |
| 8 Mensajes de error | AC-001-13, AC-002-13, AC-004-17, AC-006-13, AC-007-16, AC-008-16, AC-014-16 | `errores.py`, `mensajes.py`, `handlers/demo.py` |
