# Trazabilidad SPEC-010

| AC / BR | Caso de uso | Archivo | Prueba |
|---|---|---|---|
| AC-010-01 (DEC-016, BR-03) | DesactivarServicio / ActivarServicio (solo cambia `activo`; no toca `reserva`); ConsultarCatalogo.servicios_activos / servicio | backend/src/modules/catalogo/application/casos_uso.py | unit `test_desactivar_oculta_para_nuevas_pero_se_sigue_resolviendo_por_id`, `test_desactivar_no_toca_nombre_ni_duracion`; integracion `test_desactivar_con_reservas_futuras_no_las_toca` (PostgreSQL con reserva real) |
| AC-010-02, AC-010-03, AC-010-04 (RF-010-01 crear/editar, SPEC-012 duracion > 0) | CrearServicio, EditarServicio (ServicioInvalido) | idem + domain/modelo.py | unit `test_crear_servicio_activo_y_normalizado`, `test_duracion_invalida_se_rechaza`, `test_duracion_limites_validos`, `test_nombre_invalido`, `test_descripcion_demasiado_larga`, `test_editar_servicio_y_edicion_invalida_conserva_lo_guardado`; integracion `test_crear_editar_listar_se_persisten`, `test_duracion_invalida_no_llega_a_la_base` |
| Sin AC: listado admin (BR-21) | ListarServicios | idem | `test_listar_incluye_inactivos_ordenado_y_paginado` |
| AC-010-06 (BR-04) | Autorizacion.exigir(ADMINISTRADOR) en cada caso de uso | idem | unit `test_solo_el_administrador_opera`, `test_rol_del_contexto_no_basta_hay_que_tener_membresia`; integracion `test_cliente_no_opera_el_catalogo` |
| AC-010-06 (BR-17, P0-07) | `lavadero_id` en todo repo + exigir_recurso; id ajeno = NoEncontrado | idem + infrastructure/sql.py | unit `test_otro_lavadero_no_ve_ni_modifica`; integracion `test_otro_lavadero_sql` |
| AC-010-02 (HU-A02 excepcion) | ErrorGuardado (fallo tecnico, reintentar) | infrastructure/sql.py | `test_error_al_guardar_se_informa_y_permite_reintentar` |
| RNF-010-01 | todas | idem | `test_rendimiento_catalogo_max_1_5s` |

Nota 2026-11-16: las pruebas se reetiquetaron con AC-010-01..06 (SPEC v0.2); el detalle por AC, incluidas las e2e y de Telegram, esta en `matriz-AC-pruebas.md`. AC-010-05 (activar/desactivar idempotentes) lo cubren tambien las e2e; la parte de rol de AC-010-06 se apoya ademas en las marcadas BR-04.

Resultado backend-dev: suite completa 331 verdes, ruff limpio, lint-imports 2/2 kept. Pendiente: interfaz Telegram (telegram-dev) y QA (e2e, otro lavadero por Telegram).
