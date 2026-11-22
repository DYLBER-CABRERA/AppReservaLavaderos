"""Casos de uso de SPEC-009. API publica del modulo (junto con dto/puertos)."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from uuid import UUID

from src.modules.configuracion.application.dto import (
    ActualizarDatosCmd,
    ConfiguracionDto,
    ConfigurarHorarioCmd,
    ConfigurarPuestosCmd,
    ConfigurarReglasCmd,
    DatosLavaderoDto,
    DiaHorarioDto,
    HorarioDto,
    PuestosDto,
    ReglasDto,
    TramoDto,
)
from src.modules.configuracion.application.puertos import ConfiguracionUoW
from src.modules.configuracion.domain.modelo import (
    DatosLavadero,
    ReglasReserva,
    Tramo,
    construir_horario,
    construir_reglas,
    normalizar_nombre,
    validar_puestos,
    validar_zona_horaria,
)
from src.modules.identidad_acceso.application import Autorizacion
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoEncontrado

UowFactory = Callable[[], ConfiguracionUoW]


def _horario_dto(lavadero_id: UUID, zona: str, tramos: list[Tramo]) -> HorarioDto:
    por_dia: dict[int, list[TramoDto]] = defaultdict(list)
    for t in sorted(tramos, key=lambda t: (t.dia_semana, t.apertura)):
        por_dia[t.dia_semana].append(TramoDto(t.apertura, t.cierre))
    dias = tuple(DiaHorarioDto(d, tuple(ts)) for d, ts in sorted(por_dia.items()))
    return HorarioDto(lavadero_id, zona, dias)


def _reglas_dto(lavadero_id: UUID, r: ReglasReserva) -> ReglasDto:
    return ReglasDto(
        lavadero_id, r.min_anticipacion_horas, r.max_anticipacion_dias,
        r.limite_cambio_horas, r.aviso_1_horas, r.aviso_2_horas,
    )


def _cargar(
    uow: ConfiguracionUoW, lavadero_id: UUID, bloquear: bool = False
) -> tuple[DatosLavadero, ReglasReserva]:
    r = uow.repo.obtener(lavadero_id, bloquear)
    if r is None:
        raise NoEncontrado("Lavadero no encontrado")
    return r


def _configuracion(uow: ConfiguracionUoW, lavadero_id: UUID) -> ConfiguracionDto:
    datos, reglas = _cargar(uow, lavadero_id)
    tramos = uow.repo.listar_horario(lavadero_id)
    return ConfiguracionDto(
        lavadero_id, datos.nombre, datos.zona_horaria,
        _reglas_dto(lavadero_id, reglas), _horario_dto(lavadero_id, datos.zona_horaria, tramos),
        datos.puestos,
    )


# ---------------------------------------------------------------- lectura para otros modulos

class ExisteLavadero:
    """API interna: True si el lavadero existe (lo usa identidad_acceso, BR-19).

    Los lavaderos no se eliminan (no hay caso de uso de baja), por lo que las respuestas positivas se
    recuerdan en memoria y evitan una conexion extra en cada `/start` (RNF-015-01). Las negativas no.
    """

    def __init__(self, uow: UowFactory) -> None:
        self._uow = uow
        self._conocidos: set[UUID] = set()

    def __call__(self, lavadero_id: UUID) -> bool:
        if lavadero_id in self._conocidos:
            return True
        with self._uow() as uow:
            existe = uow.repo.obtener(lavadero_id) is not None
        if existe:
            self._conocidos.add(lavadero_id)
        return existe


class ConsultarConfiguracion:
    """API interna para SPEC-002/003/004 y otros: datos, zona horaria, horarios y reglas de un lavadero.

    Sin autorizacion de rol (la invocan casos de uso que ya autorizaron). Errores: NoEncontrado.
    """

    def __init__(self, uow: UowFactory) -> None:
        self._uow = uow

    def __call__(self, lavadero_id: UUID) -> ConfiguracionDto:
        with self._uow() as uow:
            return _configuracion(uow, lavadero_id)

    def horario(self, lavadero_id: UUID) -> HorarioDto:
        return self(lavadero_id).horario

    def reglas(self, lavadero_id: UUID) -> ReglasDto:
        return self(lavadero_id).reglas

    def puestos(self, lavadero_id: UUID) -> int:
        """Puestos del lavadero (DEC-039). Se cambian con `ConfigurarPuestos` (SPEC-012)."""
        return self(lavadero_id).puestos


# ---------------------------------------------------------------- casos de uso del administrador

class VerConfiguracion:
    """Muestra la configuracion al administrador del lavadero del contexto.

    Errores: SinPerfilEnLavadero, MembresiaDesactivada, NoAutorizado (no es administrador), NoEncontrado.
    """

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(self, ctx: Contexto) -> ConfiguracionDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        with self._uow() as uow:
            datos, _ = _cargar(uow, ctx.lavadero_id)
            self._autz.exigir_recurso(ctx, datos.lavadero_id)
            return _configuracion(uow, ctx.lavadero_id)


class ActualizarDatosLavadero:
    """HU-A01: nombre y zona horaria (obligatorios). Errores: DatosLavaderoInvalidos (AC-009-02),
    ErrorGuardado, NoAutorizado/SinPerfilEnLavadero/MembresiaDesactivada, NoEncontrado."""

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(self, cmd: ActualizarDatosCmd, ctx: Contexto) -> DatosLavaderoDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        nombre = normalizar_nombre(cmd.nombre)
        zona = validar_zona_horaria(cmd.zona_horaria)
        with self._uow() as uow:
            datos, _ = _cargar(uow, ctx.lavadero_id, bloquear=True)
            self._autz.exigir_recurso(ctx, datos.lavadero_id)
            uow.repo.guardar_datos(ctx.lavadero_id, nombre, zona)
            uow.commit()
        return DatosLavaderoDto(ctx.lavadero_id, nombre, zona)


class ConfigurarHorario:
    """HU-A01: reemplaza el horario semanal (varios tramos por dia). Errores: HorarioInvalido
    (cierre <= apertura, solapes, datos faltantes; AC-009-01), ErrorGuardado, errores de autorizacion."""

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(self, cmd: ConfigurarHorarioCmd, ctx: Contexto) -> HorarioDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        tramos = construir_horario(
            [(d.dia_semana, [(t.apertura, t.cierre) for t in d.tramos]) for d in cmd.dias]
        )
        with self._uow() as uow:
            datos, _ = _cargar(uow, ctx.lavadero_id, bloquear=True)
            self._autz.exigir_recurso(ctx, datos.lavadero_id)
            uow.repo.reemplazar_horario(ctx.lavadero_id, tramos)
            uow.commit()
        return _horario_dto(ctx.lavadero_id, datos.zona_horaria, tramos)


class ConfigurarPuestos:
    """HU-A06 (SPEC-012): numero de puestos del lavadero, entero de 1 a 50 (DEC-043).

    Solo administrador (BR-04, AC-012-07). Toma `FOR UPDATE` del lavadero (DEC-045) y es idempotente: el mismo
    valor no escribe nada (`PuestosDto.cambio` False, AC-012-05). Reducir NO cancela ni modifica reservas
    (BR-23, AC-012-10): la interfaz llama despues a `reservas.consultar_sobrecupo` para advertir. No lee
    `reserva` (DEC-045). Errores: PuestosInvalidos (AC-012-04), ErrorGuardado (AC-012-09, valor anterior
    intacto), NoAutorizado/SinPerfilEnLavadero/MembresiaDesactivada, NoEncontrado.
    """

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(self, cmd: ConfigurarPuestosCmd, ctx: Contexto) -> PuestosDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        puestos = validar_puestos(cmd.puestos)
        with self._uow() as uow:
            datos, _ = _cargar(uow, ctx.lavadero_id, bloquear=True)
            self._autz.exigir_recurso(ctx, datos.lavadero_id)
            if puestos != datos.puestos:
                uow.repo.guardar_puestos(ctx.lavadero_id, puestos)
                uow.commit()
        return PuestosDto(ctx.lavadero_id, puestos, datos.puestos)


class ConfigurarReglas:
    """HU-A07: anticipacion, limite de cambio y avisos. Errores: ReglasInvalidas (minimo >= maximo,
    no positivos; AC-009-03/04), ErrorGuardado, errores de autorizacion."""

    def __init__(self, uow: UowFactory, autz: Autorizacion) -> None:
        self._uow, self._autz = uow, autz

    def __call__(self, cmd: ConfigurarReglasCmd, ctx: Contexto) -> ReglasDto:
        self._autz.exigir(ctx, Rol.ADMINISTRADOR)
        reglas = construir_reglas(
            cmd.min_anticipacion_horas, cmd.max_anticipacion_dias, cmd.limite_cambio_horas,
            cmd.aviso_1_horas, cmd.aviso_2_horas,
        )
        with self._uow() as uow:
            datos, _ = _cargar(uow, ctx.lavadero_id, bloquear=True)
            self._autz.exigir_recurso(ctx, datos.lavadero_id)
            uow.repo.guardar_reglas(ctx.lavadero_id, reglas)
            uow.commit()
        return _reglas_dto(ctx.lavadero_id, reglas)
