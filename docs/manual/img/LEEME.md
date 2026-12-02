# Capturas del manual de usuario

Las capturas se guardan en esta carpeta con el **número de sección del manual** como nombre (por ejemplo `2.1.png` para la sección 2.1). El Markdown (`../manual-usuario.md`) las enlaza y el LaTeX (`../manual-usuario.tex`) las incluye solo si el archivo existe; mientras falte, el PDF muestra un recuadro "Captura pendiente". Después de agregar capturas, vuelve a compilar el PDF con `latexmk -xelatex manual-usuario.tex` desde `docs/manual/`.

Recomendaciones: formato PNG, recorta solo el chat (sin barras del sistema), usa datos de demostración y no muestres tokens ni datos personales reales.

## Capturas que faltan

Estas figuras siguen mostrando el recuadro "Captura pendiente" en el PDF. El nombre del archivo que espera el manual es el de la primera columna (cuando se tomen, se puede renombrar la figura al esquema por sección o dejar este nombre).

| Archivo esperado | Sección del manual | Qué pantalla mostrar |
|---|---|---|
| `empleado-menu.png` | 3.1 Menú principal de cada rol | Menú principal del empleado (Agenda del día, Atender reservas). |
| `cliente-disponibilidad-sugeridas.png` | 4.2 Ver disponibilidad | Fecha sin cupo con las fechas sugeridas como botones. |
| `cliente-mis-reservas.png` | 4.4 Mis reservas | Lista de Próximas reservas con al menos una reserva confirmada. |
| `aviso-recordatorio.png` | 4.7 Avisos que recibes | Un aviso recibido (recordatorio o confirmación) en el chat del cliente. |

Además, conviene volver a tomar `3.2.png` (figura de `/demo_rol`) con el flujo nuevo: `/demo_rol` sin argumento, los tres botones de rol y el mensaje editado con el resultado.

## Capturas usadas

| Archivo | Figura del manual | Qué muestra |
|---|---|---|
| `2.1.png` | 2.1 Abrir el bot | `/start` con la bienvenida y el menú del cliente (tras `/demo_rol cliente`). |
| `2.2.png` | 2.3 Cómo funcionan los botones | Menú principal del cliente. |
| `2.3.png` | 3.1 Menú principal de cada rol (administrador) | Menú del administrador tras `/demo_rol administrador`. |
| `3.2.png` | 2.6 `/demo_rol` | `/demo_rol administrador`, el mensaje "Listo. Tu rol pasó de..." y el `/start` siguiente. |
| `4.1.png` | 4.1 Ver servicios y tarifas | Lista de servicios del lavadero. |
| `4.2.png` | 4.2 Ver disponibilidad | Elegir el servicio para ver su disponibilidad. |
| `4.7.png` | 4.4 Mis reservas | Detalle de una reserva confirmada con Modificar fecha y Cancelar esta reserva. |
| `4.8.png` | 4.5 Modificar la fecha | Resumen "Vas a mover tu reserva" y la reserva modificada. |
| `5.1.png` | 5.1 Agenda del día | Agenda del día del empleado con Ayer, Mañana, Otra fecha y Actualizar. |
| `5.2.png` | 5.2 Iniciar y finalizar | Detalle de una reserva con Iniciar atención. |
| `6.1.png` | 6.1 Agenda con gestión | Detalle de una reserva visto por el administrador. |
| `6.2.png` | 6.2 Servicios y tarifas | Menú con Servicios, Tipos de vehículo y Tarifas. |
| `6.3.png` | 6.3 Configuración | Menú de configuración. |
| `6.4.png` | 6.4 Horarios y puestos | Menú de Horarios y puestos (Puestos, Horario de atención, Duración de servicios). |
| `6.5.png` | 6.5 Empleados | Lista de empleados con el botón Desactivar de cada uno. |
| `6.6.png` | 6.6 Reportes | Página 1 de un reporte. |

## Capturas disponibles que el manual no usa

| Archivo | Qué muestra | Motivo |
|---|---|---|
| `3.1.png` | `/demo_rol cliente` y el menú del cliente (desde administrador). | Repite lo que ya muestran `2.1.png` y `3.2.png`. |
| `4.4.png` | Resumen "Revisa tu reserva" con Confirmar. | Se quitó la figura de 4.3 Reservar turno. |
| `4.5.png` | Mensaje "Reserva confirmada". | Se quitó la figura de 4.3 Reservar turno. |
| `4.9.png` | Resumen "Vas a cancelar esta reserva" y reserva cancelada. | Se quitó la figura de 4.6 Cancelar una reserva. |
