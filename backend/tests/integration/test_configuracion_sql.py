"""SPEC-009 contra PostgreSQL real (adaptadores SQL, API de lectura, identidad via configuracion)."""
from __future__ import annotations

import time as reloj
from datetime import time
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from src.bootstrap.container import (
    componer_configuracion,
    componer_identidad,
    componer_lectura_configuracion,
)
from src.modules.configuracion.application import (
    ActualizarDatosCmd,
    ConfigurarHorarioCmd,
    ConfigurarReglasCmd,
    DiaHorarioDto,
    TramoDto,
)
from src.modules.configuracion.domain.errores import HorarioInvalido, ReglasInvalidas
from src.modules.identidad_acceso.application import IniciarBotCmd, RegistrarClienteCmd
from src.modules.identidad_acceso.domain.modelo import EnlaceInvalido, SinPerfilEnLavadero
from src.shared.contexto import Contexto, Rol

TG_BASE = 930_000_000 + (uuid4().int % 1_000_000) * 10


@pytest.fixture
def mundo(engine):
    with engine.begin() as cx:
        a = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('CfgA') RETURNING id")).scalar_one()
        b = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('CfgB') RETURNING id")).scalar_one()
        ua = cx.execute(
            text("INSERT INTO usuario (telegram_id, nombre) VALUES (:t, 'AdminA') RETURNING id"), {"t": TG_BASE}
        ).scalar_one()
        ub = cx.execute(
            text("INSERT INTO usuario (telegram_id, nombre) VALUES (:t, 'AdminB') RETURNING id"), {"t": TG_BASE + 1}
        ).scalar_one()
        for u, lav in ((ua, a), (ub, b)):
            cx.execute(
                text("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u, :l, 'administrador')"),
                {"u": u, "l": lav},
            )
    sf = sessionmaker(engine, expire_on_commit=False)
    lectura = componer_lectura_configuracion(sf)
    ident = componer_identidad(sf, lectura)
    api = componer_configuracion(sf, ident, lectura)
    yield api, ident, Contexto(ua, a, Rol.ADMINISTRADOR), Contexto(ub, b, Rol.ADMINISTRADOR), a, b, engine
    with engine.begin() as cx:
        cx.execute(text("DELETE FROM horario_atencion WHERE lavadero_id IN (:a,:b)"), {"a": a, "b": b})
        cx.execute(text("DELETE FROM membresia WHERE lavadero_id IN (:a,:b)"), {"a": a, "b": b})
        cx.execute(text("DELETE FROM usuario WHERE telegram_id BETWEEN :i AND :f"), {"i": TG_BASE, "f": TG_BASE + 9})
        cx.execute(text("DELETE FROM lavadero WHERE id IN (:a,:b)"), {"a": a, "b": b})


def _dia(d, *tramos):
    return DiaHorarioDto(d, tuple(TramoDto(x, y) for x, y in tramos))


@pytest.mark.ac("AC-009-01")
def test_horario_se_persiste_con_varios_tramos_y_se_reemplaza(mundo):
    api, _i, ca, _cb, a, _b, eng = mundo
    api.configurar_horario(ConfigurarHorarioCmd((_dia(0, (time(8), time(12)), (time(14), time(18))),)), ca)
    h = api.lectura.consultar.horario(a)
    assert h.tramos_del_dia(0) == (TramoDto(time(8), time(12)), TramoDto(time(14), time(18)))
    api.configurar_horario(ConfigurarHorarioCmd((_dia(3, (time(9), time(17))),)), ca)
    with eng.connect() as cx:
        n = cx.execute(text("SELECT count(*) FROM horario_atencion WHERE lavadero_id=:l"), {"l": a}).scalar_one()
    assert n == 1


@pytest.mark.ac("AC-009-01")
def test_horario_invalido_no_toca_el_guardado_previo(mundo):
    api, _i, ca, _cb, a, _b, _e = mundo
    api.configurar_horario(ConfigurarHorarioCmd((_dia(0, (time(8), time(12))),)), ca)
    with pytest.raises(HorarioInvalido):
        api.configurar_horario(ConfigurarHorarioCmd((_dia(0, (time(8), time(12)), (time(10), time(13))),)), ca)
    assert len(api.lectura.consultar.horario(a).dias) == 1


@pytest.mark.ac("AC-009-03")
@pytest.mark.ac("AC-009-04")
def test_reglas_y_datos_se_persisten_y_defaults(mundo):
    api, _i, ca, _cb, a, _b, _e = mundo
    c = api.lectura.consultar(a)
    assert (c.reglas.min_anticipacion_horas, c.reglas.max_anticipacion_dias, c.reglas.limite_cambio_horas) == (2, 30, 2)
    assert (c.reglas.aviso_1_horas, c.reglas.aviso_2_horas, c.zona_horaria) == (24, 1, "America/Bogota")
    api.configurar_reglas(ConfigurarReglasCmd(3, 10, 4, 48, 2), ca)
    api.actualizar_datos(ActualizarDatosCmd("Nuevo Nombre", "America/Mexico_City"), ca)
    c = api.ver_configuracion(ca)
    assert (c.nombre, c.zona_horaria, c.reglas.max_anticipacion_dias, c.reglas.aviso_1_horas) == (
        "Nuevo Nombre", "America/Mexico_City", 10, 48,
    )
    with pytest.raises(ReglasInvalidas):
        api.configurar_reglas(ConfigurarReglasCmd(24 * 10, 10, 4, 48, 2), ca)
    assert api.lectura.consultar.reglas(a).max_anticipacion_dias == 10


@pytest.mark.ac("AC-009-01")
@pytest.mark.ac("AC-009-03")
def test_otro_lavadero_sql(mundo):
    api, _i, ca, cb, a, b, _e = mundo
    falso = Contexto(ca.usuario_id, b, Rol.ADMINISTRADOR)
    with pytest.raises(SinPerfilEnLavadero):
        api.configurar_reglas(ConfigurarReglasCmd(5, 5, 5, 5, 5), falso)
    with pytest.raises(SinPerfilEnLavadero):
        api.configurar_horario(ConfigurarHorarioCmd((_dia(0, (time(8), time(9))),)), falso)
    assert api.lectura.consultar(b).reglas.min_anticipacion_horas == 2
    assert api.lectura.consultar.horario(b).dias == ()
    api.configurar_reglas(ConfigurarReglasCmd(5, 5, 5, 5, 5), cb)
    assert api.lectura.consultar(a).reglas.min_anticipacion_horas == 2  # A intacto


@pytest.mark.ac("AC-009-01")
def test_identidad_valida_el_lavadero_por_la_api_de_configuracion(mundo):
    _api, ident, _ca, _cb, a, _b, _e = mundo
    tg = TG_BASE + 2
    assert ident.iniciar_bot(IniciarBotCmd(tg, str(a))).lavadero_id == a
    assert ident.registrar_cliente(RegistrarClienteCmd(tg, a, "Ana")).creado
    with pytest.raises(EnlaceInvalido):
        ident.iniciar_bot(IniciarBotCmd(tg, str(uuid4())))


@pytest.mark.ac("RNF-009-01")
def test_rendimiento_configuracion_max_1_5s(mundo):
    """RNF-009-01: cada operacion de configuracion <= 1.5 s (medido en proceso)."""
    api, _i, ca, _cb, _a, _b, _e = mundo
    peor = 0.0
    for op in (
        lambda: api.ver_configuracion(ca),
        lambda: api.configurar_horario(ConfigurarHorarioCmd(tuple(_dia(d, (time(8), time(18))) for d in range(7))), ca),
        lambda: api.configurar_reglas(ConfigurarReglasCmd(2, 30, 2, 24, 1), ca),
        lambda: api.actualizar_datos(ActualizarDatosCmd("Rapido", "America/Bogota"), ca),
    ):
        t0 = reloj.perf_counter()
        op()
        peor = max(peor, reloj.perf_counter() - t0)
    assert peor <= 1.5
