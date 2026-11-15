# Trazabilidad SPEC-015

| AC / BR | Caso de uso | Archivo | Prueba |
|---|---|---|---|
| AC-015-01, BR-19 | IniciarBot, RegistrarCliente | backend/src/modules/identidad_acceso/application/casos_uso.py | tests/unit/test_identidad_acceso.py, tests/integration/test_identidad_acceso_sql.py |
| AC-015-02, BR-19 | IniciarBot, RegistrarCliente (EnlaceInvalido) | idem + domain/modelo.py | test_enlace_sin_lavadero_valido, test_enlace_invalido_o_lavadero_inexistente |
| AC-015-03, DEC-018 | RegistrarCliente idempotente, unique (usuario, lavadero) | idem + infrastructure/sql.py | test_ya_registrado..., test_registros_concurrentes_no_duplican |
| AC-015-04, BR-06, BR-17 | ResolverContexto, Autorizacion.exigir / exigir_recurso | idem | test_sin_perfil..., test_otro_lavadero... |
