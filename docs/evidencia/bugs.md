# Bugs y observaciones de QA

## SPEC-015 (corrida 91 pasadas / 0 falladas / 0 omitidas)

Defectos abiertos: **ninguno** (ninguna prueba roja).

### Observaciones (no son fallos de prueba)

- **OBS-01 [CERRADA: resuelta por DEC-020, AC-015-05 anadido a la SPEC-015 y AC-015-02 conciliado; las pruebas llevan AC-015-05].** Texto original: (AC-015-02 vs P15-07). Con `/start` sin enlace, un usuario con exactamente una membresia activa es reconocido y ve su menu (P15-07, pedido por el usuario). Leida literalmente, AC-015-02 pide el enlace correcto cuando "el enlace no tiene un lavadero valido". Se cubre con `test_start_sin_payload_con_una_membresia_activa_reconoce` (U) y el e2e de reinicio sin enlace. Decision pendiente del equipo; la SPEC gana segun CLAUDE.md, por lo que conviene actualizarla o revertir.
- **OBS-02 (prueba, no produccion).** Sin PostgreSQL, el skip de las pruebas de integracion/e2e tarda ~6 s por prueba (17 pruebas = 103 s en Windows con `localhost:1`) porque el fixture `engine` abre y prueba la conexion en cada prueba. Mejorable con un fixture de alcance `session`. No se toco `tests/integration/conftest.py` (cambio sin commitear de otro agente).
- **OBS-03.** Aviso `PTBUserWarning` (per_message) en `handlers/comun.py:120`; inocuo, informativo.
