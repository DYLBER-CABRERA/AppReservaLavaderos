# Trazabilidad SPEC-009

| AC / BR | Caso de uso | Archivo | Prueba |
|---|---|---|---|
| AC-009-01, BR-22, P0-05 | ConfigurarHorario (HorarioInvalido: cierre <= apertura, solapes, datos faltantes) | backend/src/modules/configuracion/application/casos_uso.py + domain/modelo.py | tests/unit/test_configuracion.py (`test_cierre_menor_o_igual...`, `test_tramos_solapados...`, `test_varios_tramos...`); tests/integration/test_configuracion_sql.py |
| AC-009-02 | ActualizarDatosLavadero (DatosLavaderoInvalidos), ConfigurarHorario (datos faltantes) | idem | `test_datos_obligatorios_o_invalidos_se_rechazan`, `test_horario_con_datos_faltantes...` |
| AC-009-03, BR-14 | ConfigurarReglas (ReglasInvalidas: minimo >= maximo) | idem | `test_minimo_mayor_o_igual_al_maximo_se_rechaza`, `test_reglas_y_datos_se_persisten_y_defaults` |
| AC-009-04, BR-14, BR-15 | ConfigurarReglas (no positivos / aviso posterior a la cita) | idem | `test_valores_no_positivos_o_recordatorio_posterior_a_la_cita` |
| BR-04, BR-17, P0-07 | Autorizacion.exigir(ADMINISTRADOR) + exigir_recurso en cada caso de uso | idem | `test_solo_el_administrador_configura`, `test_otro_lavadero_admin_de_a_no_ve_ni_modifica_b`, `test_otro_lavadero_sql` |
| P15-01 | ExisteLavadero usado por identidad_acceso | casos_uso.py, bootstrap/container.py, identidad_acceso/infrastructure/sql.py | `test_identidad_valida_el_lavadero_por_la_api_de_configuracion` |
| HU-A01/A07 excepcion | ErrorGuardado (fallo tecnico, reintentar) | infrastructure/sql.py | `test_error_al_guardar_se_informa_y_permite_reintentar` |
| RNF-009-01 | todas | idem | `test_rendimiento_configuracion_max_1_5s` |

## QA (qa-engineer, rama feat/spec-009)

Resultado: 217 pasadas, 1 xfail, 0 falladas; `ruff` limpio; `lint-imports` 2/2 contratos kept. AC-009-01..04 cubiertos (4/4); ver `docs/evidencia/matriz-AC-pruebas.md`.

| AC / BR / RNF | Prueba nueva |
|---|---|
| AC-009-01..04 (limites y persistencia) | tests/integration/test_configuracion_qa_sql.py |
| AC-009-01..04, BR-04, P0-07 por Telegram + PostgreSQL | tests/e2e/test_spec009_e2e.py |
| Escrituras concurrentes (FOR UPDATE) | tests/concurrency/test_configuracion_concurrencia.py |
| RNF-009-01 con 50 usuarios y 1000 reservas | tests/integration/test_rendimiento_spec009.py (estres de 50 escritores XFAIL, BUG-009-01) |
| Cache `ExisteLavadero` (P09-07) y RNF-015-01 | test_configuracion_qa_sql.py (4) + test_rendimiento_spec015.py (cache caliente y fria) |

Mutaciones comprobadas por monkeypatch (sin tocar src): `>=` -> `>`, aceptar 0, quitar chequeo de rol, quitar la cache; en todas fallan las pruebas esperadas.
