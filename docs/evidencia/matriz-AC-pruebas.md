# Matriz AC <-> prueba

Generada con la skill `matriz-trazabilidad-pruebas`. Corrida: `cd backend && pytest -q --junitxml=../docs/evidencia/junit.xml` (rama `feat/spec-015-cierre`, PostgreSQL real disponible): **91 pasadas, 0 omitidas, 0 falladas**. `ruff check .` limpio; `lint-imports`: 2 contratos kept, 0 broken.

## SPEC-015 Identificacion y acceso por Telegram

Abreviaturas: U = `tests/unit/test_identidad_acceso.py`, T = `tests/unit/test_telegram_identidad.py`, I = `tests/integration/test_identidad_acceso_sql.py`, E = `tests/e2e/test_spec015_e2e.py`, P = `tests/integration/test_rendimiento_spec015.py`.

| SPEC | AC | Prueba(s) | Resultado | Notas |
|---|---|---|---|---|
| 015 | AC-015-01 | U `test_inicio_nuevo_pide_nombre_y_registro_asocia_telegram_id`, `test_nombre_invalido_rechazado`; T `test_start_nuevo_pide_nombre_y_registra`; I `test_flujo_registro_y_reconocimiento`; E `test_e2e_registro_completo_y_reinicio_no_duplica` | Verde | E recorre handler real + casos de uso reales + PostgreSQL: pide nombre, normaliza, guarda telegram_id. |
| 015 | AC-015-02 | U `test_enlace_sin_lavadero_valido`, `test_registrar_en_lavadero_inexistente`; T `test_start_enlace_invalido`; I `test_enlace_invalido_o_lavadero_inexistente`; E `test_e2e_enlace_sin_lavadero_valido_pide_enlace_correcto_y_no_crea_nada` (3 variantes), `test_e2e_enlace_invalido_no_permite_registrar_por_nombre` | Verde | E verifica mensaje de enlace correcto y que no se crea usuario. Con DEC-020, AC-015-02 aplica cuando el usuario no es reconocido por AC-015-05 (`test_enlace_sin_lavadero_valido` y `test_start_enlace_invalido` y el e2e llevan ambas marcas). |
| 015 | AC-015-03 | U `test_ya_registrado_se_reconoce_sin_duplicar`, `test_un_rol_por_lavadero_no_degrada_empleado`, `test_cliente_en_dos_lavaderos_crea_perfil_nuevo`, ; T `test_start_reconocido_muestra_menu_por_rol`; I `test_flujo_registro_y_reconocimiento`, `test_registros_concurrentes_no_duplican` (8 hilos); E `test_e2e_registro_completo_y_reinicio_no_duplica` | Verde | Cuenta de filas en BD tras reinicio con y sin enlace. |
| 015 | AC-015-05 (DEC-020) | U `test_start_sin_payload_con_una_membresia_activa_reconoce`, `test_start_sin_payload_sin_perfil_sigue_siendo_enlace_invalido`, `test_start_sin_payload_con_varias_membresias_sigue_siendo_enlace_invalido`, `test_enlace_sin_lavadero_valido` (payload None); T `test_start_sin_payload_reconocido_muestra_menu_del_rol`, `test_start_enlace_invalido`; I `test_listar_activas_sql` (ninguna/una/varias/solo inactivas); E `test_e2e_registro_completo_y_reinicio_no_duplica` (reinicio sin enlace), `test_e2e_enlace_sin_lavadero_valido_pide_enlace_correcto_y_no_crea_nada` (sin perfil) | Verde | Una membresia activa -> menu; sin perfil, varias o solo inactivas -> pide enlace. |
| 015 | AC-015-04 | U `test_sin_perfil_es_rechazado_con_lavadero_para_el_enlace`, `test_membresia_desactivada_rechazada`, `test_autorizacion_por_rol_y_ctx_falsificado`, `test_otro_lavadero_no_hereda_acceso_ni_ve_recursos`; T `test_membresia_desactivada_se_mapea_a_desactivado`; I `test_otro_lavadero_y_desactivado`, `test_listar_activas_sql`; E `test_e2e_sin_perfil_backend_rechaza_y_mensaje_indica_enlace`, `test_e2e_cliente_no_asciende_a_empleado_ni_admin`, `test_otro_lavadero_usuario_de_a_no_ve_ni_modifica_b` (P0-07) | Verde | Aun no hay handler de operaciones de negocio: "intenta operar" se prueba con `resolver_contexto`/`Autorizacion.exigir` + `mensaje_de_error` (SIN_PERFIL indica el enlace). |
| 015 | RF-015-01 | U `test_miid_devuelve_telegram_id_sin_perfil` (marcada RF) | Verde | Extra, no es AC. |
| 015 | RNF-015-01 | P `test_identificacion_y_acceso_max_1s_con_50_usuarios_y_1000_reservas` | Verde | Criterio SPEC: <= 1 s con carga RNF-05 (50 usuarios concurrentes por lavadero, 1 000 reservas en BD). Se mide cada operacion (iniciar, registrar, reconocer, resolver contexto, exigir) y se exige que la peor sea <= 1 s. Mide casos de uso, no la latencia de la API de Telegram. |

Otras pruebas sin AC (cobertura de modo demo, esquema/seed, utilidades): `test_demo_*`, `test_esquema_y_seed`, `test_shared`.

## Resumen

| SPEC | AC cubiertos / total | Pruebas rojas |
|---|---|---|
| SPEC-015 | 5 / 5 (+ RNF-015-01 cubierto) | 0 |
| Resto (SPEC-001..014) | 0 / 55 (no implementadas) | n/a |
| **Global del repositorio** | 5 / 60 = 8.3 % | 0 |

El avance relevante es el de la SPEC en cierre: 100 % de sus AC.

## Deuda de pruebas

- DEC-020 ya registrada: genera AC-015-05, cubierto (PQ-01 y OBS-01 cerrados).
- AC-015-04 "intenta operar": falta e2e por handler cuando exista el primer handler de operacion de negocio (SPEC-001+); hoy se prueba en el limite del backend.
- RNF-015-01 se mide en proceso y contra PostgreSQL local, sin red de Telegram: valida el presupuesto del backend, no el extremo a extremo real.
- SPEC-001..014: sin AC probados (fuera de esta tarea).
