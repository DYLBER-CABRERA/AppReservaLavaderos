# Preguntas abiertas / supuestos tomados por los agentes

## Fase 0 (backend-dev)
- **P0-01 .env.example**: apuntaba al puerto 5432; `docker-compose.yml` publica 5433. Se corrigio a 5433 (supuesto: se usa el compose).
- **P0-02 Check de `reserva.estado`**: el ER no fija la grafia; se uso `'en atencion'` (sin tilde) en BD (`confirmada`, `en atencion`, `finalizada`, `cancelada`). El dominio de `reservas` debe mapear a ese valor.
- **P0-03 Valores de `recordatorio.tipo` y `recordatorio.estado`**: el ER no los enumera; sin CHECK en BD hasta SPEC-005 (estados previstos: pendiente, enviado, fallido, anulado).
- **P0-04 Defaults de `lavadero`**: puestos=1, anticipacion 2 h / 30 d, limite de cambio 2 h, avisos 24 h y 1 h (BR-14, BR-15); zona horaria por defecto America/Bogota (supuesto; SPEC-009 puede cambiarlo).
- **P0-05 `horario_atencion`**: sin unicidad (lavadero, dia) por si SPEC-009 admite varios tramos por dia; solo CHECK `apertura < cierre` y dia 0-6 (0 = lunes, supuesto).
- **P0-06 `historial_estado.responsable_membresia_id`** NOT NULL (BR-07); `estado_anterior` nullable (alta de la reserva).
- **P0-07 Integridad de lavadero entre tablas**: las FK no son compuestas con `lavadero_id`; los casos de uso deben garantizar que servicio/tipo/membresia pertenezcan al mismo lavadero (BR-17).
- **P0-08 `precio > 0` tambien en `reserva`** (copia de la tarifa, que ya exige > 0).

## SPEC-015 (backend-dev)
- **P15-01 Lavadero inexistente**: `identidad_acceso` lee la tabla `lavadero` por un puerto propio (`LavaderoLectura`) porque `configuracion.application` aun no existe; sustituir cuando SPEC-009 exponga su API. Un UUID bien formado pero inexistente se trata igual que un enlace invalido (EnlaceInvalido, AC-015-02).
- **P15-02 Membresia desactivada**: si un empleado desactivado abre el enlace, no se reactiva ni se duplica: se rechaza con SinPerfilEnLavadero (supuesto conservador; la reactivacion es de SPEC-013).
- **P15-03 Nombre**: se normaliza (espacios colapsados), obligatorio, max 120, sin caracteres de control. `usuario.nombre` es global (un usuario, un nombre): si ya existe por otro lavadero se conserva el primero y el nombre enviado se ignora.
- **P15-04 `/miid`**: no requiere perfil ni lavadero; devuelve el telegram_id recibido del borde (HU de SPEC-013 "/miid sin perfil").
- **P15-05 Vinculacion de empleado (DEC-018)**: el cambio de rol cliente->empleado pertenece a SPEC-013; aqui solo se garantiza que `RegistrarCliente` nunca degrada un rol existente.
- **P15-06 Sin perfil vs desactivada (telegram-dev)**: `SinPerfilEnLavadero` usa el mismo `.codigo` ("sin_perfil_en_lavadero") para ambos casos y solo difiere el texto del mensaje. Supuesto: en `/start` (IniciarBot/RegistrarCliente) solo se lanza con membresia inactiva, asi que alli se muestra "acceso desactivado"; en otros puntos (ResolverContexto/Autorizacion) se muestra "sin acceso, usa el enlace". Sugerencia a backend-dev: codigo o atributo propio (p. ej. `desactivada: bool`) para no depender del contexto.

## Modo demo (backend-dev, fuera de SPEC)
- **PD-01 Historial**: `historial_estado` es solo de reservas (reserva_id NOT NULL); no hay tabla de auditoria de membresias y no se inventa una. El cambio de rol demo se registra solo en el log (`demo.rol`: usuario, lavadero, rol anterior y nuevo).
- **PD-02 Membresia inactiva**: se trata como inexistente (SinMembresiaDemo); el modo demo no reactiva membresias.
