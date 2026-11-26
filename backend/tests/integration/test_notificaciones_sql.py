"""SPEC-005 contra PostgreSQL real: programar, reprogramar y anular avisos; job que reclama y envia.

El reloj de estas pruebas vive en 2001 para que el job (que reclama filas de TODOS los lavaderos) no toque filas
reales de la base de desarrollo; cada prueba solo mira las filas de su lavadero."""
from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text

from src.bootstrap.container import componer_notificaciones
from src.modules.notificaciones.application import (
    AlConfirmar,
    AvisoDto,
    AvisoNoAplicable,
    EstadoAviso,
    ResultadoEnvio,
    TipoAviso,
    avisar_sin_fallar,
)
from src.modules.notificaciones.domain.errores import ErrorGuardado
from src.modules.notificaciones.infrastructure.sql import NotificacionesUowSql, RecordatorioSql
from src.modules.reservas.application import ModificarReservaCmd
from src.shared.clock import RelojFalso
from src.shared.contexto import Contexto
from src.shared.errores import NoAutorizado, NoEncontrado
from tests.spec003_helpers import Escenario, crear_escenario
from tests.spec003_helpers import local as _local

AHORA_N = datetime(2001, 1, 1, 13, 0, tzinfo=UTC)  # lunes 08:00 en Bogota


def local(dias: int, hora: int, minuto: int = 0) -> datetime:
    return _local(dias, hora, minuto, base=AHORA_N)


class EnviadorFalso:
    def __init__(self, resultados: dict[TipoAviso, list[ResultadoEnvio]] | None = None) -> None:
        self.enviados: list[AvisoDto] = []
        self._res = resultados or {}

    async def enviar(self, aviso: AvisoDto) -> ResultadoEnvio:
        self.enviados.append(aviso)
        cola = self._res.get(aviso.tipo)
        return cola.pop(0) if cola else ResultadoEnvio.ENVIADO


@pytest.fixture
def esc(engine):
    e = crear_escenario(engine, puestos=2, reloj=RelojFalso(AHORA_N))
    e.admin = e.nuevo_usuario("administrador")  # type: ignore[attr-defined]
    e.notif = componer_notificaciones(  # type: ignore[attr-defined]
        e.sf, e.identidad, e.configuracion, e.reservas, e.reloj)
    yield e
    e.limpiar()


def _n(esc: Escenario):
    return esc.notif  # type: ignore[attr-defined]


def _filas(esc: Escenario, reserva_id) -> list:
    with NotificacionesUowSql(esc.sf) as uow:
        return uow.repo.por_reserva(esc.lav, reserva_id)


def _pendientes(esc: Escenario, reserva_id) -> dict[TipoAviso, list]:
    out: dict[TipoAviso, list] = {}
    for f in _filas(esc, reserva_id):
        if f.estado is EstadoAviso.PENDIENTE:
            out.setdefault(f.tipo, []).append(f)
    return out


def _reservar(esc: Escenario, inicio: datetime, ctx: Contexto | None = None):
    return esc.confirmar(inicio, ctx=ctx).reserva


def _tick(esc: Escenario, enviador: EnviadorFalso):
    """Un tick del job; solo devuelve los avisos de ESTE lavadero."""
    antes = len(enviador.enviados)
    asyncio.run(_n(esc).procesador(enviador)())
    return [a for a in enviador.enviados[antes:] if a.lavadero_id == esc.lav]


def _telegram_id(esc: Escenario, ctx: Contexto) -> int:
    return int(esc.escalar("SELECT telegram_id FROM usuario WHERE id = :u", u=ctx.usuario_id))  # type: ignore[arg-type]


# ------------------------------------------------------------------ AC-005-01 confirmacion

@pytest.mark.ac("AC-005-01")
def test_al_confirmar_programa_confirmacion_y_el_job_la_entrega_al_dueno(esc: Escenario):
    r = _reservar(esc, local(2, 10, 0))
    res = _n(esc).al_confirmar(esc.cliente, r.id)
    assert res.creados == (TipoAviso.CONFIRMACION, TipoAviso.RECORDATORIO_1, TipoAviso.RECORDATORIO_2)
    filas = {f.tipo: f for f in _filas(esc, r.id)}
    assert filas[TipoAviso.CONFIRMACION].programado_para == AHORA_N
    enviados = _tick(esc, EnviadorFalso())
    assert len(enviados) == 1
    a = enviados[0]
    assert (a.tipo, a.telegram_id) == (TipoAviso.CONFIRMACION, _telegram_id(esc, esc.cliente))
    assert (a.servicio_nombre, a.tipo_vehiculo_nombre, a.precio, a.lavadero_nombre) == (
        "Srv", "Tipo", r.precio, "S003")
    assert a.inicio == local(2, 10, 0) and str(a.inicio.tzinfo) == "America/Bogota"
    assert {f.tipo: f.estado for f in _filas(esc, r.id)}[TipoAviso.CONFIRMACION] is EstadoAviso.ENVIADO


@pytest.mark.ac("AC-005-01")
def test_doble_al_confirmar_no_genera_segundo_aviso(esc: Escenario):
    r = _reservar(esc, local(2, 10, 0))
    _n(esc).al_confirmar(esc.cliente, r.id)
    assert _n(esc).al_confirmar(esc.cliente, r.id).creados == ()
    assert len(_filas(esc, r.id)) == 3


# ------------------------------------------------------------------ AC-005-02 recordatorios

@pytest.mark.ac("AC-005-02")
def test_recordatorios_se_envian_en_el_primer_tick_tras_su_hora(esc: Escenario):
    r = _reservar(esc, local(3, 10, 0))
    _n(esc).al_confirmar(esc.cliente, r.id)
    _tick(esc, EnviadorFalso())  # confirmacion
    esc.reloj.fijar(local(2, 10, 0) - timedelta(seconds=1))
    assert _tick(esc, EnviadorFalso()) == []
    esc.reloj.fijar(local(2, 10, 0))
    env = _tick(esc, EnviadorFalso())
    assert [a.tipo for a in env] == [TipoAviso.RECORDATORIO_1]
    esc.reloj.fijar(local(3, 9, 0) + timedelta(seconds=30))  # 30 s tarde (un tick)
    env = _tick(esc, EnviadorFalso())
    assert [a.tipo for a in env] == [TipoAviso.RECORDATORIO_2]
    assert all(f.estado is EstadoAviso.ENVIADO for f in _filas(esc, r.id))


# ------------------------------------------------------------------ AC-005-03 / AC-005-04 cambios

@pytest.mark.ac("AC-005-03")
@pytest.mark.ac("AC-005-04")
def test_modificar_reprograma_recordatorios_y_avisa_el_cambio(esc: Escenario):
    r = _reservar(esc, local(3, 10, 0))
    _n(esc).al_confirmar(esc.cliente, r.id)
    esc.reservas.confirmar_modificacion(ModificarReservaCmd(r.id, local(4, 15, 0)), esc.cliente)  # type: ignore[attr-defined]
    res = _n(esc).al_modificar(esc.cliente, r.id)
    assert res.anulados == 2 and res.creados == (TipoAviso.RECORDATORIO_1, TipoAviso.RECORDATORIO_2, TipoAviso.CAMBIO)
    pend = _pendientes(esc, r.id)
    assert all(len(v) == 1 for v in pend.values())  # nunca dos pendientes del mismo tipo
    assert pend[TipoAviso.RECORDATORIO_1][0].programado_para == local(3, 15, 0)
    assert pend[TipoAviso.RECORDATORIO_2][0].programado_para == local(4, 14, 0)
    anulados = [f for f in _filas(esc, r.id) if f.estado is EstadoAviso.ANULADO]
    assert sorted(f.tipo for f in anulados) == [TipoAviso.RECORDATORIO_1, TipoAviso.RECORDATORIO_2]
    env = _tick(esc, EnviadorFalso())
    cambio = [a for a in env if a.tipo is TipoAviso.CAMBIO][0]
    assert cambio.inicio == local(4, 15, 0)


@pytest.mark.ac("AC-005-04")
def test_modificar_no_toca_recordatorios_ya_enviados(esc: Escenario):
    r = _reservar(esc, local(3, 10, 0))
    _n(esc).al_confirmar(esc.cliente, r.id)
    esc.reloj.fijar(local(2, 10, 0))
    _tick(esc, EnviadorFalso())  # confirmacion + recordatorio_1
    esc.reservas.confirmar_modificacion(ModificarReservaCmd(r.id, local(3, 9, 0)), esc.cliente)  # type: ignore[attr-defined]
    _n(esc).al_modificar(esc.cliente, r.id)
    estados = [(f.tipo, f.estado) for f in _filas(esc, r.id)]
    assert (TipoAviso.RECORDATORIO_1, EstadoAviso.ENVIADO) in estados
    assert (TipoAviso.RECORDATORIO_2, EstadoAviso.ANULADO) in estados
    pend = _pendientes(esc, r.id)
    assert set(pend) == {TipoAviso.RECORDATORIO_2, TipoAviso.CAMBIO}  # recordatorio_1 ya paso: no se crea


@pytest.mark.ac("AC-005-03")
@pytest.mark.ac("AC-005-04")
def test_cancelar_por_el_admin_anula_pendientes_y_avisa_al_cliente_aunque_llegue_tarde(esc: Escenario):
    r = _reservar(esc, local(3, 10, 0))
    _n(esc).al_confirmar(esc.cliente, r.id)
    _tick(esc, EnviadorFalso())
    esc.reservas.confirmar_cancelacion_negocio(r.id, esc.admin)  # type: ignore[attr-defined]
    res = _n(esc).al_cancelar(esc.admin, r.id)  # type: ignore[attr-defined]
    assert res.anulados == 2 and res.creados == (TipoAviso.CANCELACION,)
    assert _n(esc).al_cancelar(esc.admin, r.id).creados == ()  # type: ignore[attr-defined]
    esc.reloj.avanzar(timedelta(hours=3))  # llega tarde: igual se envia
    env = _tick(esc, EnviadorFalso())
    assert [a.tipo for a in env] == [TipoAviso.CANCELACION]
    assert env[0].telegram_id == _telegram_id(esc, esc.cliente)  # al cliente, nunca al administrador


@pytest.mark.ac("AC-005-03")
def test_al_cancelar_exige_reserva_cancelada(esc: Escenario):
    r = _reservar(esc, local(3, 10, 0))
    with pytest.raises(AvisoNoAplicable):
        _n(esc).al_cancelar(esc.cliente, r.id)
    assert _filas(esc, r.id) == []


# ------------------------------------------------------------------ AC-005-05 / AC-005-06 programacion

@pytest.mark.ac("AC-005-05")
def test_cita_a_1_h_30_solo_programa_el_de_1_h(esc: Escenario):
    esc.sql("UPDATE lavadero SET min_anticipacion_horas = 1 WHERE id = :l", l=esc.lav)
    r = _reservar(esc, local(0, 9, 30))
    assert _n(esc).al_confirmar(esc.cliente, r.id).creados == (TipoAviso.CONFIRMACION, TipoAviso.RECORDATORIO_2)


@pytest.mark.ac("AC-005-05")
def test_cita_exactamente_a_24_h_programa_el_recordatorio_para_ahora(esc: Escenario):
    r = _reservar(esc, local(1, 8, 0))
    _n(esc).al_confirmar(esc.cliente, r.id)
    pend = _pendientes(esc, r.id)
    assert pend[TipoAviso.RECORDATORIO_1][0].programado_para == AHORA_N


@pytest.mark.ac("AC-005-06")
def test_usa_los_avisos_configurados_y_cambiarlos_no_reprograma(esc: Escenario):
    esc.sql("UPDATE lavadero SET aviso_1_horas = 48, aviso_2_horas = 3 WHERE id = :l", l=esc.lav)
    r = _reservar(esc, local(5, 10, 0))
    _n(esc).al_confirmar(esc.cliente, r.id)
    esc.sql("UPDATE lavadero SET aviso_1_horas = 24, aviso_2_horas = 1 WHERE id = :l", l=esc.lav)
    pend = _pendientes(esc, r.id)
    assert pend[TipoAviso.RECORDATORIO_1][0].programado_para == local(3, 10, 0)
    assert pend[TipoAviso.RECORDATORIO_2][0].programado_para == local(5, 7, 0)


# ------------------------------------------------------------------ AC-005-07 vigencia

@pytest.mark.ac("AC-005-07")
@pytest.mark.parametrize("estado", ["cancelada", "finalizada", "en atencion"])
def test_recordatorio_de_reserva_no_vigente_se_anula_sin_enviar(esc: Escenario, estado: str):
    r = _reservar(esc, local(3, 10, 0))
    _n(esc).al_confirmar(esc.cliente, r.id)
    _tick(esc, EnviadorFalso())
    esc.sql("UPDATE reserva SET estado = :e WHERE id = :r", e=estado, r=r.id)
    esc.reloj.fijar(local(2, 10, 0))
    assert _tick(esc, EnviadorFalso()) == []
    estados = {f.tipo: f.estado for f in _filas(esc, r.id)}
    assert estados[TipoAviso.RECORDATORIO_1] is EstadoAviso.ANULADO


@pytest.mark.ac("AC-005-07")
def test_recordatorio_cuya_cita_ya_paso_se_anula(esc: Escenario):
    r = _reservar(esc, local(3, 10, 0))
    _n(esc).al_confirmar(esc.cliente, r.id)
    _tick(esc, EnviadorFalso())
    esc.sql("UPDATE recordatorio SET programado_para = :p WHERE reserva_id = :r AND tipo = 'recordatorio_2'",
            p=local(3, 10, 5), r=r.id)  # forzado: su hora es posterior a la cita
    esc.reloj.fijar(local(3, 10, 10))
    env = _tick(esc, EnviadorFalso())
    assert TipoAviso.RECORDATORIO_2 not in [a.tipo for a in env]
    assert {f.tipo: f.estado for f in _filas(esc, r.id)}[TipoAviso.RECORDATORIO_2] is EstadoAviso.ANULADO


# ------------------------------------------------------------------ AC-005-08 / 09 / 10 resultado del envio

@pytest.mark.ac("AC-005-08")
def test_envio_correcto_queda_enviado_y_no_se_repite(esc: Escenario):
    r = _reservar(esc, local(3, 10, 0))
    _n(esc).al_confirmar(esc.cliente, r.id)
    assert len(_tick(esc, EnviadorFalso())) == 1
    f = [x for x in _filas(esc, r.id) if x.tipo is TipoAviso.CONFIRMACION][0]
    assert (f.estado, f.intentos, f.enviado_en) == (EstadoAviso.ENVIADO, 1, AHORA_N)
    esc.reloj.avanzar(timedelta(minutes=5))
    assert _tick(esc, EnviadorFalso()) == []


@pytest.mark.ac("AC-005-09")
def test_bot_bloqueado_queda_fallido_sin_reintento_y_sigue_con_las_demas(esc: Escenario, caplog):
    otro = esc.nuevo_usuario()
    r1 = _reservar(esc, local(3, 10, 0))
    r2 = _reservar(esc, local(3, 12, 0), ctx=otro)
    _n(esc).al_confirmar(esc.cliente, r1.id)
    _n(esc).al_confirmar(otro, r2.id)
    tg1 = _telegram_id(esc, esc.cliente)

    class Bloqueado(EnviadorFalso):
        async def enviar(self, aviso: AvisoDto) -> ResultadoEnvio:
            self.enviados.append(aviso)
            return ResultadoEnvio.BLOQUEADO if aviso.telegram_id == tg1 else ResultadoEnvio.ENVIADO

    with caplog.at_level(logging.DEBUG):
        env = _tick(esc, Bloqueado())
    assert len(env) == 2
    f1 = [x for x in _filas(esc, r1.id) if x.tipo is TipoAviso.CONFIRMACION][0]
    f2 = [x for x in _filas(esc, r2.id) if x.tipo is TipoAviso.CONFIRMACION][0]
    assert (f1.estado, f1.intentos) == (EstadoAviso.FALLIDO, 1)
    assert f2.estado is EstadoAviso.ENVIADO
    assert str(tg1) not in caplog.text  # el log no lleva el telegram_id (ni el nombre)
    esc.reloj.avanzar(timedelta(minutes=5))
    assert _tick(esc, EnviadorFalso()) == []


@pytest.mark.ac("AC-005-10")
def test_error_transitorio_reintenta_a_los_60_s_y_el_segundo_envio_funciona(esc: Escenario):
    r = _reservar(esc, local(3, 10, 0))
    _n(esc).al_confirmar(esc.cliente, r.id)
    falla_una = EnviadorFalso({TipoAviso.CONFIRMACION: [ResultadoEnvio.ERROR_TRANSITORIO]})
    _tick(esc, falla_una)
    f = [x for x in _filas(esc, r.id) if x.tipo is TipoAviso.CONFIRMACION][0]
    assert (f.estado, f.intentos, f.programado_para) == (EstadoAviso.PENDIENTE, 1, AHORA_N + timedelta(seconds=60))
    esc.reloj.avanzar(timedelta(seconds=59))
    assert _tick(esc, falla_una) == [] and len(falla_una.enviados) == 1  # aun no pasan 60 s
    esc.reloj.avanzar(timedelta(seconds=1))
    _tick(esc, falla_una)
    assert len([a for a in falla_una.enviados if a.lavadero_id == esc.lav]) == 2
    f = [x for x in _filas(esc, r.id) if x.tipo is TipoAviso.CONFIRMACION][0]
    assert (f.estado, f.intentos) == (EstadoAviso.ENVIADO, 2)


@pytest.mark.ac("AC-005-10")
def test_tres_errores_transitorios_dejan_la_fila_fallida(esc: Escenario):
    r = _reservar(esc, local(3, 10, 0))
    _n(esc).al_confirmar(esc.cliente, r.id)
    siempre = EnviadorFalso({TipoAviso.CONFIRMACION: [ResultadoEnvio.ERROR_TRANSITORIO] * 5})
    for _ in range(5):
        _tick(esc, siempre)
        esc.reloj.avanzar(timedelta(seconds=61))
    propios = [a for a in siempre.enviados if a.lavadero_id == esc.lav and a.tipo is TipoAviso.CONFIRMACION]
    assert [a.intentos for a in propios] == [1, 2, 3]
    f = [x for x in _filas(esc, r.id) if x.tipo is TipoAviso.CONFIRMACION][0]
    assert (f.estado, f.intentos) == (EstadoAviso.FALLIDO, 3)


# ------------------------------------------------------------------ AC-005-11 reinicio

@pytest.mark.ac("AC-005-11")
def test_tras_un_reinicio_se_anulan_recordatorios_atrasados_y_se_envian_los_demas(esc: Escenario):
    r = _reservar(esc, local(3, 10, 0))
    _n(esc).al_confirmar(esc.cliente, r.id)
    # el bot estuvo caido: nada se proceso y ahora es 20 min despues del recordatorio_1
    esc.reloj.fijar(local(2, 10, 20))
    env = _tick(esc, EnviadorFalso())  # un componer nuevo equivale al arranque: lo pendiente esta en la base
    assert [a.tipo for a in env] == [TipoAviso.CONFIRMACION]
    estados = {f.tipo: f.estado for f in _filas(esc, r.id)}
    assert estados[TipoAviso.RECORDATORIO_1] is EstadoAviso.ANULADO
    assert estados[TipoAviso.RECORDATORIO_2] is EstadoAviso.PENDIENTE


# ------------------------------------------------------------------ AC-005-13 / AC-005-14 aislamiento y destinatario

@pytest.mark.ac("AC-005-13")
def test_fila_con_reserva_de_otro_lavadero_o_inexistente_se_anula(esc: Escenario):
    otro = esc.otro_lavadero()
    r = _reservar(esc, local(3, 10, 0))
    with esc.sf() as s:  # filas manipuladas
        repo = RecordatorioSql(s)
        repo.insertar(otro, r.id, TipoAviso.CAMBIO, AHORA_N)
        s.commit()
    env = EnviadorFalso()
    asyncio.run(_n(esc).procesador(env)())
    assert [a for a in env.enviados if a.lavadero_id == otro] == []
    with NotificacionesUowSql(esc.sf) as uow:
        filas = uow.repo.por_reserva(otro, r.id)
    assert [f.estado for f in filas] == [EstadoAviso.ANULADO]
    esc.sql("DELETE FROM recordatorio WHERE lavadero_id = :l", l=otro)  # la fila manipulada apunta a otra reserva


@pytest.mark.ac("AC-005-13")
@pytest.mark.ac("AC-005-14")
def test_programar_solo_con_reservas_propias_del_lavadero(esc: Escenario):
    r = _reservar(esc, local(3, 10, 0))
    otro_cliente = esc.nuevo_usuario()
    with pytest.raises(NoEncontrado):
        _n(esc).al_confirmar(otro_cliente, r.id)
    with pytest.raises(NoAutorizado):
        _n(esc).al_confirmar(esc.nuevo_usuario("empleado"), r.id)
    admin_b = esc.nuevo_usuario("administrador", lav=esc.otro_lavadero())
    esc.sql("UPDATE reserva SET estado = 'cancelada' WHERE id = :r", r=r.id)
    with pytest.raises(NoEncontrado):
        _n(esc).al_cancelar(admin_b, r.id)
    with pytest.raises(NoEncontrado):
        _n(esc).al_modificar(esc.admin, uuid4())  # type: ignore[attr-defined]
    assert _filas(esc, r.id) == []


@pytest.mark.ac("AC-005-14")
def test_aviso_sin_uuid_visibles_en_la_zona_del_lavadero_y_solo_al_dueno(esc: Escenario):
    r = _reservar(esc, local(3, 10, 0))
    esc.reservas.confirmar_modificacion_negocio(ModificarReservaCmd(r.id, local(3, 14, 0)), esc.admin)  # type: ignore[attr-defined]
    _n(esc).al_modificar(esc.admin, r.id)  # type: ignore[attr-defined]
    a = _tick(esc, EnviadorFalso())[0]
    assert a.telegram_id == _telegram_id(esc, esc.cliente) != _telegram_id(esc, esc.admin)  # type: ignore[attr-defined]
    visibles = (a.lavadero_nombre, a.servicio_nombre, a.tipo_vehiculo_nombre, a.zona_horaria)
    assert not any(str(x) in " ".join(visibles) for x in (r.id, esc.lav, r.servicio_id, r.tipo_vehiculo_id))
    assert a.zona_horaria == "America/Bogota" and a.inicio.utcoffset() == timedelta(hours=-5)


# ------------------------------------------------------------------ AC-005-16 mejor esfuerzo

class _UowQueFalla(NotificacionesUowSql):
    def __enter__(self):  # type: ignore[no-untyped-def]
        super().__enter__()

        class _Repo(RecordatorioSql):
            def insertar(self, *a, **k):  # type: ignore[no-untyped-def]
                raise ErrorGuardado("fallo simulado")

        self.repo = _Repo(self._s)
        return self


@pytest.mark.ac("AC-005-16")
def test_fallo_al_programar_no_revierte_la_reserva_y_se_registra(esc: Escenario, caplog):
    r = _reservar(esc, local(3, 10, 0))
    al = AlConfirmar(lambda: _UowQueFalla(esc.sf), esc.reservas.obtener_para_aviso,  # type: ignore[attr-defined]
                     esc.configuracion.lectura, esc.identidad.autorizacion, esc.reloj)  # type: ignore[attr-defined]
    with caplog.at_level(logging.WARNING):
        assert avisar_sin_fallar(al, esc.cliente, r.id) is False
    assert "avisos" in caplog.text
    assert esc.escalar("SELECT estado FROM reserva WHERE id = :r", r=r.id) == "confirmada"
    assert _filas(esc, r.id) == []
    assert avisar_sin_fallar(_n(esc).al_confirmar, esc.cliente, r.id) is True


# ------------------------------------------------------------------ AC-005-17 tipos y estados

@pytest.mark.ac("AC-005-17")
def test_filas_con_tipos_estados_validos_y_lavadero(esc: Escenario):
    r = _reservar(esc, local(3, 10, 0))
    _n(esc).al_confirmar(esc.cliente, r.id)
    esc.reservas.confirmar_cancelacion(r.id, esc.cliente)  # type: ignore[attr-defined]
    _n(esc).al_cancelar(esc.cliente, r.id)
    with esc.engine.connect() as cx:
        filas = cx.execute(text("SELECT lavadero_id, tipo, estado FROM recordatorio WHERE reserva_id = :r"),
                           {"r": r.id}).all()
    assert {f.lavadero_id for f in filas} == {esc.lav}
    assert {f.tipo for f in filas} <= {t.value for t in TipoAviso}
    assert {f.estado for f in filas} <= {e.value for e in EstadoAviso}

