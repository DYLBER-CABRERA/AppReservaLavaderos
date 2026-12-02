# Modo demo (`/demo_rol`)

Herramienta de demostracion. **No es parte del producto ni de las SPEC.** Permite, durante una demo, que quien ya tiene perfil en el lavadero demo cambie su propio rol (cliente, empleado, administrador) sin tocar la base de datos.

## Activacion
Apagada por defecto. En `.env` (nunca se commitea):

```
DEMO_MODE=true
DEMO_LAVADERO_ID=<uuid del lavadero demo>
```

Con `DEMO_MODE=false` (o ausente) el caso de uso no se compone y el comando `/demo_rol` no existe: ni se registra, ni aparece en `/ayuda` ni en los comandos del bot.

## Uso
`/demo_rol` (con botones) o `/demo_rol <cliente|empleado|administrador>`

Sin argumento, el bot muestra tres botones (Cliente, Empleado, Administrador); al tocar uno se aplica el cambio con el mismo caso de uso y se responde "Listo. Tu rol paso de ... a ...". Con mas de un argumento, el bot responde con el uso; con un rol invalido, responde que no es valido y el uso. Siempre actua sobre quien escribe (su `telegram_id`); no acepta ids ajenos. Los botones usan `callback_data` `dm:<rol>`; un boton viejo con el modo apagado responde que el modo demo no esta activo.

## Alcance
- Solo la membresia **propia** y **activa** del usuario.
- Solo en el lavadero indicado por `DEMO_LAVADERO_ID`.
- No crea membresias (si no tienes perfil, abre antes `/start <lavadero_id>`) ni reactiva inactivas.
- No modifica a otros usuarios ni a otros lavaderos.

## Registro
Cada cambio se registra en el log `demo.rol` (usuario, lavadero, rol anterior y nuevo). No va al historial: `historial_estado` es solo de reservas (ver PD-01 en `docs/PREGUNTAS.md`).

## Relacion con las reglas
- **DEC-018** (un rol por usuario por lavadero): el cambio reemplaza el rol de la unica membresia; no genera dos roles simultaneos.
- **BR-17** (todo lleva `lavadero_id`, sin super-admin): el modo demo **no es un super-admin**; esta acotado a un lavadero y a la membresia propia. Por eso debe estar apagado fuera de las demos.

## Advertencia
No activar en produccion: cualquier usuario con perfil en el lavadero demo podria volverse administrador. Usar solo en entornos de demostracion y apagar al terminar.
