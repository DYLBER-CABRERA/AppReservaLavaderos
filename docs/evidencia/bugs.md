# Bugs y observaciones de QA

## SPEC-015 (corrida 91 pasadas / 0 falladas / 0 omitidas)

Defectos abiertos: **ninguno** (ninguna prueba roja).

### Observaciones (no son fallos de prueba)

- **OBS-01 [CERRADA: resuelta por DEC-020, AC-015-05 anadido a la SPEC-015 y AC-015-02 conciliado; las pruebas llevan AC-015-05].** Texto original: (AC-015-02 vs P15-07). Con `/start` sin enlace, un usuario con exactamente una membresia activa es reconocido y ve su menu (P15-07, pedido por el usuario). Leida literalmente, AC-015-02 pide el enlace correcto cuando "el enlace no tiene un lavadero valido". Se cubre con `test_start_sin_payload_con_una_membresia_activa_reconoce` (U) y el e2e de reinicio sin enlace. Decision pendiente del equipo; la SPEC gana segun CLAUDE.md, por lo que conviene actualizarla o revertir.
- **OBS-02 (prueba, no produccion).** Sin PostgreSQL, el skip de las pruebas de integracion/e2e tarda ~6 s por prueba (17 pruebas = 103 s en Windows con `localhost:1`) porque el fixture `engine` abre y prueba la conexion en cada prueba. Mejorable con un fixture de alcance `session`. No se toco `tests/integration/conftest.py` (cambio sin commitear de otro agente).
- **OBS-03.** Aviso `PTBUserWarning` (per_message) en `handlers/comun.py:120`; inocuo, informativo.

## SPEC-009 (corrida 217 pasadas / 1 xfail / 0 falladas)

Defectos que violan un AC: **ninguno**. Hallazgos:

- **BUG-009-01 (RNF-009-01, severidad baja, riesgo de rendimiento). ESTADO: CERRADO por decision del estudiante (P13-16); el pool se corrigio a 20+30 (P13-13) y el perfil de estres se redujo a 10 administradores simultaneos, sin xfail.** Texto original del hallazgo (con 50 escritores): Repro: `tests/integration/test_rendimiento_spec009.py::test_estres_50_administradores_escribiendo_a_la_vez` (XFAIL no estricto; hoy renombrado `test_estres_10_administradores_escribiendo_a_la_vez`, normal, ver P13-16). 50 hilos con el engine de produccion (`crear_engine`, pool por defecto 5+10); cada uno hace ver + lectura + horario + reglas + datos sobre el mismo lavadero con 1000 reservas. Esperado: cada operacion <= 1.5 s. Obtenido: `ver` tarda 2.5-2.7 s (4 de 4 corridas). Causa probable: las escrituras hacen `SELECT ... FOR UPDATE` (ADR-002) y los hilos que esperan el bloqueo retienen conexiones del pool (15), asi que las lecturas esperan conexion. Archivos: `backend/src/modules/configuracion/application/casos_uso.py` (`bloquear=True`) y `backend/src/bootstrap/container.py` (`crear_engine` sin dimensionar el pool). Con carga realista (50 usuarios, 5 administradores escribiendo) la prueba pasa. Sugerencia: acotar la carga de referencia o configurar `pool_size`/`pool_timeout`. Resolucion: pool 20+30 (backend-dev) y perfil acotado a 10 escritores (estudiante). Riesgo residual que NO se elimina: las escrituras de un mismo lavadero se serializan con `FOR UPDATE` (ADR-002), por lo que el limite de escritores concurrentes por lavadero es una propiedad del diseno; con 50 escritores simultaneos la latencia puede superar 1.5 s. Verificacion: 10 corridas aisladas y 5 de suite completa, peor operacion 0.21-0.36 s (umbral 1.5 s sin cambio).
- **OBS-04 (cache `ExisteLavadero`, P09-07).** Las respuestas positivas se cachean para siempre en memoria. Correcto hoy porque no hay baja de lavaderos; si se agrega, un `/start` con ese enlace seguiria reconociendolo hasta reiniciar el bot. Las negativas no se cachean (probado). Sin prueba de invalidacion porque ese comportamiento no existe.
- **OBS-05 (P09-10).** Un administrador con dos membresias y sin `/start <lavadero_id>` en la sesion (p. ej. tras reiniciar el bot) recibe "enlace no valido" y no puede configurar. Documentado y probado (`test_e2e_admin_de_dos_lavaderos...`). Falta selector de lavadero (fuera de SPEC-009).
- **OBS-06 (prueba).** `test_rendimiento_configuracion_max_1_5s` estaba marcada `AC-009-01`; se re-marco `RNF-009-01`. Varias pruebas de rol/otro lavadero llevan `AC-009-01` por convencion del autor aunque prueban BR-04/P0-07; la matriz las asigna correctamente.
- **OBS-07.** `PTBUserWarning` (per_message) tambien en `handlers/admin.py:439`; inocuo.

## SPEC-013 (corrida 299 pasadas / 1 xfail / 0 falladas, PostgreSQL real)

Defectos que violan un AC: **ninguno**. Observaciones:

- **OBS-10 (P13-10, UX, abierta).** Al vincular sin nombre, el listado muestra `Empleado <telegram_id>` aunque el empleado ya haya abierto el bot (no hay caso de uso para actualizar el nombre). Probado como comportamiento actual en `test_e2e_vincular_sin_nombre_usa_marcador_p13_01`. Pendiente de decision (propuesta `ActualizarNombreUsuario`).
- **OBS-11 (RNF-013-01, riesgo).** Con 50 usuarios concurrentes, 1 000 reservas y el engine de produccion, la peor operacion tarda 0.84-0.95 s (siempre un listado, probablemente por apertura de conexiones al arrancar el pool): bajo el umbral de 1.5 s pero con poco margen. Vincular/desactivar no bloquean la fila del lavadero (P13-09), por lo que no se repite BUG-009-01. Repro: `pytest tests/integration/test_rendimiento_spec013.py -s`.
- **OBS-12 (informativa).** Un boton "Desactivar" de pantalla vieja sigue siendo valido (idempotente) y desactivar con el ID de un empleado de otro lavadero responde "No encontramos lo que buscas": comportamiento correcto, probado.

## SPEC-010 (corrida 454 pasadas / 1 xfail / 0 falladas, PostgreSQL real)

Defectos que violan un AC o BR: **ninguno** (sin BUG-010-nn). Observaciones:

- **OBS-13 (informativa, defensa en profundidad).** La aislacion entre lavaderos tiene dos capas independientes: el filtro `lavadero_id` del repositorio SQL y `Autorizacion.exigir_recurso` en `_cargar`. Mutacion real: quitando solo una de las dos, las 67 pruebas E10 siguen verdes (la otra capa lo cubre); quitando ambas fallan 2 pruebas P0-07. Es el comportamiento deseado; una regresion de una sola capa no seria visible en e2e (la cubren las pruebas I del repositorio).
- **OBS-14 (UX/dato, abierta).** El nombre `-` es un nombre valido de un caracter (solo la descripcion usa `-` para borrar) y no hay unicidad de nombres por lavadero (P10-02). Probado como comportamiento actual en `test_e2e_guion_en_nombre_no_es_borrado_y_en_duracion_es_invalido`.
- **OBS-15 (RNF-010-01, margen).** Peor operacion con 50 usuarios, 1 000 reservas y engine de produccion: 0.39-0.57 s ejecutada sola y 0.68-0.85 s dentro de la suite completa (3 corridas) (siempre un listado por Telegram, el primero que abre conexiones del pool); bajo 1.5 s. Repro: `pytest tests/integration/test_rendimiento_spec010.py -s`.
- **OBS-16 (prueba).** Las pruebas e2e fuerzan estados de `ConversationHandler` (`bot.estado = ...`) para simular confirmaciones forjadas; PTB real las ignoraria por no estar en ese estado, asi que son una barrera adicional (el caso de uso igualmente rechaza).
- **OBS-17 (prueba previa, intermitente).** En la corrida 3 de la suite completa `test_estres_50_administradores_escribiendo_a_la_vez` (BUG-009-01, xfail no estricto) paso como XPASS (454 passed, 1 xpassed); en las corridas 1 y 2 fue xfail. Confirma que BUG-009-01 dependia de la carga/tiempo de la maquina. OBSOLETA: el test ya no es xfail (perfil de 10 administradores, P13-16) y en 5 corridas de suite completa siempre paso.
