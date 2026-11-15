---
name: modulo-hexagonal
description: Cómo estructurar un módulo del monolito modular ReservaLavadero (domain, application con puertos, infrastructure) respetando la regla de dependencias. Úsalo al crear o modificar código en backend/src/modules.
---
# Módulo hexagonal ligero

```
modules/<modulo>/
  domain/          entidades, value objects, reglas puras, errores. Sin frameworks.
  application/     casos de uso + puertos (Protocol) + DTOs. Única API pública del módulo.
  infrastructure/  repositorios SQLAlchemy, mapeos, adaptadores. Implementa los puertos.
```

## Reglas
- Un puerto por dependencia externa (repositorio por agregado, `Notificador`, `Clock`). No una interfaz por clase.
- Un módulo usa a otro solo importando su `application` (p. ej. `atencion` → `reservas.application`).
- Casos de uso: reciben DTO + contexto (`usuario_id`, `lavadero_id`), autorizan primero, validan reglas, persisten, devuelven DTO o lanzan error de dominio tipado.
- Composición manual de dependencias en `bootstrap/`; sin contenedor de DI.
- Máquina de estados de la reserva como tabla de transiciones en el dominio (BR-13).

## Plantilla de caso de uso
```python
class CrearReserva:
    def __init__(self, reservas: ReservaRepo, catalogo: CatalogoApi, config: ConfigApi,
                 autz: Autorizacion, reloj: Clock): ...
    def __call__(self, cmd: CrearReservaCmd, ctx: Contexto) -> ReservaDto:
        self._autz.exigir(ctx, rol="cliente")
        ...
```
Verifica con `cd backend && lint-imports`.
