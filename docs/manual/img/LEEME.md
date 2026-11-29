# Capturas pendientes del manual de usuario

Las capturas se toman en el bot real (Telegram móvil o escritorio) y se guardan en esta carpeta con el nombre exacto de la lista. El Markdown (`../manual-usuario.md`) ya las enlaza y el LaTeX (`../manual-usuario.tex`) las incluye solo si el archivo existe; mientras falte, el PDF muestra un recuadro "Captura pendiente". Después de agregar capturas, vuelve a compilar el PDF con `latexmk -xelatex manual-usuario.tex` desde `docs/manual/`.

Recomendaciones: formato PNG, recorta solo el chat (sin barras del sistema), usa datos de demostración y no muestres tokens, IDs internos ni datos personales reales.

| Archivo | Sección del manual | Qué pantalla mostrar |
|---|---|---|
| `inicio-start.png` | 2.1 Abrir el bot | Respuesta a `/start` con el enlace del lavadero: saludo con el rol y el menú. |
| `cliente-menu.png` | 2.3 Cómo funcionan los botones | Menú principal del cliente con sus cuatro botones. |
| `demo-rol.png` | 2.6 `/demo_rol` | `/demo_rol administrador`, la respuesta "Listo. Tu rol pasó de..." y el `/start` siguiente. |
| `empleado-menu.png` | 3.1 Menú de cada rol | Menú principal del empleado (Agenda del día, Atender reservas). |
| `admin-menu.png` | 3.1 Menú de cada rol | Menú principal del administrador con sus seis botones. |
| `cliente-tarifas.png` | 4.1 Ver servicios y tarifas | Detalle de un servicio con duración y precios por tipo de vehículo. |
| `cliente-disponibilidad.png` | 4.2 Ver disponibilidad | Horas libres de un servicio en una fecha, con Actualizar, Otra fecha y Reservar este servicio. |
| `cliente-disponibilidad-sugeridas.png` | 4.2 Ver disponibilidad | Fecha sin cupo con las fechas sugeridas como botones. |
| `cliente-reservar-resumen.png` | 4.3 Reservar turno | Resumen "Revisa tu reserva" con el botón Confirmar. |
| `cliente-reserva-confirmada.png` | 4.3 Reservar turno | Mensaje "Reserva confirmada" con Volver al menú. |
| `cliente-mis-reservas.png` | 4.4 Mis reservas | Lista de Próximas reservas con al menos una reserva confirmada. |
| `cliente-detalle-reserva.png` | 4.4 Mis reservas | Detalle de una reserva confirmada con Modificar fecha y Cancelar esta reserva. |
| `cliente-modificar-resumen.png` | 4.5 Modificar la fecha | Resumen "Vas a mover tu reserva" (antes y después) con Sí, mover reserva. |
| `cliente-cancelar-resumen.png` | 4.6 Cancelar una reserva | Resumen "Vas a cancelar esta reserva" con Sí, cancelar reserva. |
| `aviso-recordatorio.png` | 4.7 Avisos que recibes | Un aviso recibido (recordatorio o confirmación) en el chat del cliente. |
| `empleado-agenda.png` | 5.1 Agenda del día | Agenda de un día con reservas confirmadas y en atención, y los botones Ayer, Mañana, Otra fecha y Actualizar. |
| `empleado-detalle.png` | 5.2 Iniciar y finalizar | Detalle de una reserva confirmada vista por el empleado, con Iniciar atención. |
| `admin-agenda-detalle.png` | 6.1 Agenda con gestión | Detalle de una reserva confirmada visto por el administrador, con Modificar fecha y Cancelar esta reserva. |
| `admin-servicios-tarifas.png` | 6.2 Servicios y tarifas | Menú con Servicios, Tipos de vehículo y Tarifas. |
| `admin-configuracion.png` | 6.3 Configuración | Menú de configuración (Ver configuración, Editar datos, Editar horario, Editar reglas). |
| `admin-horarios-puestos.png` | 6.4 Horarios y puestos | Resumen al reducir los puestos con la advertencia de sobrecupo. |
| `admin-empleados.png` | 6.5 Empleados | Lista de empleados con el botón Desactivar de cada uno. |
| `admin-reporte.png` | 6.6 Reportes | Página 1 de un reporte (resumen con las cuatro secciones). |
