# Matriz AC <-> prueba

Generada con la skill `matriz-trazabilidad-pruebas`. Corrida: `cd backend && pytest -q --junitxml=../docs/evidencia/junit.xml` (rama `feat/spec-009`, PostgreSQL real disponible): **217 pasadas, 1 xfail esperada (BUG-009-01), 0 falladas, 0 omitidas**. `ruff check .` limpio; `lint-imports`: 2 contratos kept, 0 broken.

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

## SPEC-009 Configuracion del establecimiento

Abreviaturas: U = `tests/unit/test_configuracion.py`, T = `tests/unit/test_telegram_configuracion.py`, I = `tests/integration/test_configuracion_sql.py`, Q = `tests/integration/test_configuracion_qa_sql.py`, E = `tests/e2e/test_spec009_e2e.py`, C = `tests/concurrency/test_configuracion_concurrencia.py`, R9 = `tests/integration/test_rendimiento_spec009.py`.

| SPEC | AC | Prueba(s) | Resultado | Notas |
|---|---|---|---|---|
| 009 | AC-009-01 (cierre <= apertura) | U `test_cierre_menor_o_igual_a_apertura_se_rechaza`, `test_tramos_solapados...`, `test_varios_tramos...`; I `test_horario_invalido_no_toca_el_guardado_previo`; Q `test_sql_cierre_menor_o_igual_apertura_rechazado_y_no_persiste`, `test_sql_limite_un_minuto_de_diferencia_y_23_59_se_aceptan`, `test_sql_solape_en_un_dia_rechaza_toda_la_semana...`; T `test_horario_invalido_del_backend_pide_tramos_de_nuevo`; E `test_e2e_editar_un_dia_conserva_los_demas_y_cierre_invalido_no_persiste`, `test_e2e_tramos_solapados_se_rechazan`; C `test_horarios_concurrentes_el_resultado_es_uno_completo_sin_mezcla` | Verde | Limites: cierre = apertura rechazado, apertura+1 min aceptado. E verifica en BD que el horario no cambia y que editar un dia conserva los demas. |
| 009 | AC-009-02 (faltan datos obligatorios) | U `test_datos_obligatorios_o_invalidos_se_rechazan`, `test_horario_con_datos_faltantes_o_dia_invalido`; Q `test_sql_datos_obligatorios_faltantes_se_rechazan_y_no_persisten`, `test_sql_nombre_de_120_caracteres_es_el_limite_valido`; T `test_datos_invalidos_muestran_mensaje_del_backend_y_reintentan`; E `test_e2e_editar_datos_persiste_y_dato_faltante_se_rechaza_sin_tocar_la_base` | Verde | Nombre vacio y zona invalida por Telegram contra PostgreSQL: rechazo, fila intacta, reintento valido persiste normalizado. |
| 009 | AC-009-03 (minimo > maximo) | U `test_minimo_mayor_o_igual_al_maximo_se_rechaza`; I `test_reglas_y_datos_se_persisten_y_defaults`; Q `test_sql_limite_minimo_vs_maximo` (48 h = 2 d rechazado, 47 h valido); T `test_editar_una_regla_conserva_las_otras`; E `test_e2e_minimo_mayor_o_igual_al_maximo_se_rechaza_y_valido_se_persiste`; C `test_reglas_concurrentes_quedan_consistentes` | Verde | Mutacion `>=` -> `>` (monkeypatch, sin tocar src) hace fallar U, Q y E. |
| 009 | AC-009-04 (no positivos / aviso posterior) | U `test_valores_no_positivos_o_recordatorio_posterior_a_la_cita`; Q `test_sql_no_positivos_y_avisos_no_anteriores_a_la_cita_se_rechazan` (0 y -1 en las 5 reglas), `test_sql_el_valor_positivo_minimo_1_es_valido_en_todas_las_reglas`; T `test_reglas_invalidas_muestran_mensaje_del_backend_y_piden_otro_valor`; E `test_e2e_cero_y_aviso_posterior_a_la_cita_se_rechazan_sin_tocar_la_base`, `test_e2e_editar_reglas_validas_conserva_las_otras` | Verde | Mutacion "acepta 0" hace fallar 7 pruebas (U, Q, E). |
| 009 | BR-04 solo administrador | U `test_solo_el_administrador_configura`; Q `test_sql_cliente_no_puede_configurar_nada`, `test_sql_ctx_que_afirma_rol_admin_siendo_cliente_es_rechazado`; E `test_e2e_solo_el_administrador_configura` (cliente, empleado), `test_e2e_membresia_desactivada_no_configura` | Verde | Mutacion "sin chequeo de rol" hace fallar 8 pruebas. |
| 009 | P0-07 otro lavadero | U `test_otro_lavadero_admin_de_a_no_ve_ni_modifica_b`; I `test_otro_lavadero_sql`; E `test_e2e_otro_lavadero_admin_de_a_no_ve_ni_modifica_b`, `test_e2e_admin_de_dos_lavaderos_sin_enlace_en_sesion_no_elige_lavadero_p09_10` | Verde | Sesion apuntando a B, contexto fabricado a B, B intacto en BD; el admin de B ve solo lo suyo. |
| 009 | RNF-009-01 (<= 1.5 s, carga RNF-05) | I `test_rendimiento_configuracion_max_1_5s` (secuencial); R9 `test_configuracion_max_1_5s_con_50_usuarios_concurrentes_y_1000_reservas` (50 hilos, 5 administradores escribiendo, engine de produccion); R9 `test_estres_50_administradores_escribiendo_a_la_vez` | Verde / XFAIL | Con carga realista cumple. Con 50 escritores simultaneos sobre el mismo lavadero la lectura tarda 2.5-2.7 s: BUG-009-01 en bugs.md. |
| 009 | P09-07 cache `ExisteLavadero` / RNF-015-01 | Q `test_cache_existe_lavadero_primer_start_correcto_y_siguientes_sin_consulta`, `test_cache_no_guarda_negativos_lavadero_creado_despues_pasa_a_existir`, `test_cache_no_confunde_lavaderos_inexistentes_con_conocidos`, `test_cache_es_segura_con_hilos_cold_start_simultaneo`; `test_rendimiento_spec015.py`: `test_start_con_cache_caliente_y_pool_de_produccion_max_1s`, `test_primer_start_con_cache_fria_es_correcto_y_dentro_del_limite` | Verde | Mutacion "sin cache" hace fallar `test_identificacion_y_acceso_max_1s...` y `test_primer_start_con_cache_fria...` (50 hilos, pool por defecto): la cache es necesaria para RNF-015-01 y las pruebas miden de verdad. Cache fria: el primer /start es correcto y <= 1 s. |

## Resumen

| SPEC | AC cubiertos / total | Pruebas rojas |
|---|---|---|
| SPEC-015 | 5 / 5 (+ RNF-015-01 cubierto) | 0 |
| SPEC-009 | 4 / 4 (+ RNF-009-01 en carga realista; 1 xfail de estres) | 0 |
| Resto (SPEC-001..014 sin 009) | 0 / 51 (no implementadas) | n/a |
| **Global del repositorio** | 9 / 60 = 15.0 % | 0 |

El avance relevante es el de la SPEC en cierre: 100 % de sus AC.

## Deuda de pruebas

- DEC-020 ya registrada: genera AC-015-05, cubierto (PQ-01 y OBS-01 cerrados).
- AC-015-04 "intenta operar": falta e2e por handler cuando exista el primer handler de operacion de negocio (SPEC-001+); hoy se prueba en el limite del backend.
- RNF-015-01 se mide en proceso y contra PostgreSQL local, sin red de Telegram: valida el presupuesto del backend, no el extremo a extremo real.
- SPEC-009: ningun AC sin prueba. Deuda: `puestos`/BR-23 son de SPEC-012; cambio de zona horaria o de reglas con reservas existentes (P09-08/09) sin prueba hasta que exista `reservas`; Telegram probado con Update simulado, no contra la API real; BUG-009-01 (estres de 50 escritores).
- SPEC-001..014 (salvo 009): sin AC probados (fuera de esta tarea).
