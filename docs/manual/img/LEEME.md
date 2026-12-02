# Capturas del manual de usuario

Las capturas se guardan en esta carpeta con el **número de figura por capítulo** como nombre: `N.M.png` es la M-ésima figura del capítulo N del manual (no siempre coincide con el número de sección; por ejemplo, `4.4.png` y `4.5.png` ilustran la sección 4.3 Reservar turno). El Markdown (`../manual-usuario.md`) las enlaza y el LaTeX (`../manual-usuario.tex`) las incluye solo si el archivo existe; mientras falte, el PDF muestra un recuadro "Captura pendiente". Después de agregar capturas, vuelve a compilar el PDF con `latexmk -xelatex manual-usuario.tex` desde `docs/manual/`.

Recomendaciones: formato PNG, recorta solo el chat (sin barras del sistema), usa datos de demostración y no muestres tokens ni datos personales reales.

Si una pantalla necesita varias capturas con el mismo número, usa un sufijo (`N.M-a.png`, `N.M-b.png`).

## Capturas que faltan

Estas figuras muestran el recuadro "Captura pendiente" en el PDF. Guarda cada captura con exactamente este nombre.

| Archivo | Sección del manual | Qué pantalla mostrar |
|---|---|---|
| `4.3.png` | 4.2 Ver disponibilidad | Fecha sin cupo con las fechas sugeridas como botones. |
| `4.10.png` | 4.7 Avisos que recibes | Un aviso recibido (recordatorio) en el chat del cliente. |
| `6.4.png` | 6.4 Horarios y puestos | Menú de Horarios y puestos (Puestos, Horario de atención, Duración de servicios). |

## Capturas usadas

| Archivo | Figura del manual | Qué muestra |
|---|---|---|
| `2.1.png` | 2.1 Abrir el bot | `/demo_rol` (cambio de empleado a cliente) y bienvenida de `/start`. |
| `2.2.png` | 2.3 Cómo funcionan los botones | Menú principal del cliente con sus cuatro botones. |
| `2.3.png` | 2.6 `/demo_rol` | Selector de rol con los botones Cliente, Empleado y Administrador. |
| `3.1.png` | 3.1 Menú principal de cada rol | Menú del empleado (Agenda del día, Atender reservas). |
| `3.2.png` | 3.1 Menú principal de cada rol | Menú del administrador tras `/demo_rol administrador` y `/start`. |
| `4.1.png` | 4.1 Ver servicios y tarifas | Lista de servicios y detalle con precios por tipo de vehículo. |
| `4.2.png` | 4.2 Ver disponibilidad | Elegir el día y horas libres de un servicio. |
| `4.4.png` | 4.3 Reservar turno | Resumen "Revisa tu reserva" con Confirmar y Cancelar. |
| `4.5.png` | 4.3 Reservar turno | "Reserva confirmada" y aviso de confirmación. |
| `4.6.png` | 4.4 Mis reservas | Mis reservas (Próximas, Historial) y lista de reservas. |
| `4.7.png` | 4.4 Mis reservas | Detalle de una reserva confirmada con Modificar fecha y Cancelar esta reserva. |
| `4.8.png` | 4.5 Modificar la fecha | Resumen "Vas a mover tu reserva" y reserva modificada. |
| `4.9.png` | 4.6 Cancelar una reserva | Resumen "Vas a cancelar esta reserva" y reserva cancelada. |
| `5.1.png` | 5.1 Agenda del día | Agenda del día del empleado con Ayer, Mañana, Otra fecha y Actualizar. |
| `5.2.png` | 5.2 Iniciar y finalizar | Detalle de una reserva con Iniciar atención. |
| `6.1.png` | 6.1 Agenda con gestión | Detalle de una reserva visto por el administrador. |
| `6.2.png` | 6.2 Servicios y tarifas | Menú con Servicios, Tipos de vehículo y Tarifas. |
| `6.3.png` | 6.3 Configuración | Menú de configuración. |
| `6.5.png` | 6.5 Empleados | Lista de empleados con el botón Desactivar de cada uno. |
| `6.6.png` | 6.6 Reportes | Página 1 de un reporte. |

## Capturas disponibles que el manual no usa

Ninguna: todas las imágenes de esta carpeta están enlazadas en el manual.
