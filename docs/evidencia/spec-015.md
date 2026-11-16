# Trazabilidad SPEC-015

| AC / BR | Caso de uso | Archivo | Prueba |
|---|---|---|---|
| AC-015-01, BR-19 | IniciarBot, RegistrarCliente | backend/src/modules/identidad_acceso/application/casos_uso.py | tests/unit/test_identidad_acceso.py, tests/integration/test_identidad_acceso_sql.py |
| AC-015-02, BR-19 | IniciarBot, RegistrarCliente (EnlaceInvalido) | idem + domain/modelo.py | test_enlace_sin_lavadero_valido, test_enlace_invalido_o_lavadero_inexistente |
| AC-015-03, DEC-018 | RegistrarCliente idempotente, unique (usuario, lavadero) | idem + infrastructure/sql.py | test_ya_registrado..., test_registros_concurrentes_no_duplican |
| AC-015-04, BR-06, BR-17 | ResolverContexto, Autorizacion.exigir / exigir_recurso | idem | test_sin_perfil..., test_otro_lavadero... |
| AC-015-05, DEC-020, BR-19 | IniciarBot (payload `None`, una membresia activa -> RECONOCIDO; MembresiaRepo.listar_activas) | idem + infrastructure/sql.py | U `test_start_sin_payload_con_una_membresia_activa_reconoce`, `..._sin_perfil_...`, `..._con_varias_membresias_...`; T `test_start_sin_payload_reconocido_muestra_menu_del_rol`; I `test_listar_activas_sql` (ninguna/una/varias/inactivas); E `test_e2e_registro_completo_y_reinicio_no_duplica`, `test_e2e_enlace_sin_lavadero_valido_...` (variante sin perfil) |
