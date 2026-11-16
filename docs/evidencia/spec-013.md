# Trazabilidad SPEC-013 (backend)

| AC / BR | Caso de uso | Archivo | Prueba |
|---|---|---|---|
| AC-013-01 / BR-19, DEC-018 | `VincularEmpleado` (cliente -> empleado en la misma membresia; ID sin perfil) | application/casos_uso.py, domain/modelo.py (`decidir_vinculacion`) | tests/unit/test_empleados.py, tests/integration/test_empleados_sql.py |
| AC-013-02 / BR-06 | `DesactivarEmpleado` + `Autorizacion.exigir` (lee la BD) | application/casos_uso.py | test_desactivado_pierde_acceso_de_inmediato_y_se_reactiva |
| AC-013-03 | `VincularEmpleado` -> `EmpleadoYaVinculado` | idem | test_ya_vinculado_no_duplica, test_vinculaciones_concurrentes_un_solo_exito |
| AC-013-04 | `ObtenerMiId` (SPEC-015) | application/casos_uso.py | test_miid_no_requiere_perfil |
| BR-04, BR-17, P0-07 | `Autorizacion.exigir(ctx, ADMINISTRADOR)`; todas las consultas filtran `lavadero_id` | idem | test_otro_lavadero_no_ve_ni_desactiva, test_solo_administrador_y_listado_paginado |
| BR-21 | `ListarEmpleados` (`shared.paginacion.paginar`) | idem | test_listar_paginado_y_aislado |
