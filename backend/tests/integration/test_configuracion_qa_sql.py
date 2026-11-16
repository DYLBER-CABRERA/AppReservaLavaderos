"""QA SPEC-009 (PostgreSQL real): limites de AC, restricciones de la base y cache de ExisteLavadero (P09-07)."""
from __future__ import annotations

import threading
from datetime import time
from uuid import uuid4

import pytest
from sqlalchemy import event, text
from sqlalchemy.orm import sessionmaker

from src.bootstrap.container import componer_configuracion, componer_identidad, componer_lectura_configuracion
from src.modules.configuracion.application import (
    ActualizarDatosCmd,
    ConfigurarHorarioCmd,
    ConfigurarReglasCmd,
    DiaHorarioDto,
    TramoDto,
)
from src.modules.configuracion.domain.errores import DatosLavaderoInvalidos, HorarioInvalido, ReglasInvalidas
from src.modules.identidad_acceso.application import IniciarBotCmd, RegistrarClienteCmd
from src.modules.identidad_acceso.domain.modelo import EnlaceInvalido
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado

TG = 950_000_000 + (uuid4().int % 1_000_000) * 10


@pytest.fixture
def mundo(engine):
    with engine.begin() as cx:
        a = cx.execute(text("INSERT INTO lavadero (nombre) VALUES ('QA-A') RETURNING id")).scalar_one()
        ua = cx.execute(text("INSERT INTO usuario (telegram_id, nombre) VALUES (:t,'adm') RETURNING id"),
                        {"t": TG}).scalar_one()
        uc = cx.execute(text("INSERT INTO usuario (telegram_id, nombre) VALUES (:t,'cli') RETURNING id"),
                        {"t": TG + 1}).scalar_one()
        for u, rol in ((ua, "administrador"), (uc, "cliente")):
            cx.execute(text("INSERT INTO membresia (usuario_id, lavadero_id, rol) VALUES (:u,:l,:r)"),
                       {"u": u, "l": a, "r": rol})
    sf = sessionmaker(engine, expire_on_commit=False)
    lectura = componer_lectura_configuracion(sf)
    ident = componer_identidad(sf, lectura)
    api = componer_configuracion(sf, ident, lectura)
    yield api, ident, lectura, Contexto(ua, a, Rol.ADMINISTRADOR), Contexto(uc, a, Rol.CLIENTE), a, engine, sf
    with engine.begin() as cx:
        cx.execute(text("DELETE FROM horario_atencion WHERE lavadero_id=:a"), {"a": a})
        cx.execute(text("DELETE FROM membresia WHERE lavadero_id=:a"), {"a": a})
        cx.execute(text("DELETE FROM usuario WHERE telegram_id BETWEEN :i AND :f"), {"i": TG, "f": TG + 9})
        cx.execute(text("DELETE FROM lavadero WHERE id=:a"), {"a": a})


def _h(*dias):
    return ConfigurarHorarioCmd(tuple(DiaHorarioDto(d, tuple(TramoDto(x, y) for x, y in ts)) for d, ts in dias))


def _fila(eng, lav):
    with eng.connect() as cx:
        return tuple(cx.execute(text(
            "SELECT nombre, zona_horaria, min_anticipacion_horas, max_anticipacion_dias, limite_cambio_horas,"
            " aviso_1_horas, aviso_2_horas FROM lavadero WHERE id=:l"), {"l": lav}).one())


# ------------------------------------------------------------------ AC-009-01: limites del horario

@pytest.mark.ac("AC-009-01")
@pytest.mark.parametrize("ap,ci", [(time(8), time(8)), (time(9), time(8)), (time(8, 1), time(8))])
def test_sql_cierre_menor_o_igual_apertura_rechazado_y_no_persiste(mundo, ap, ci):
    api, _i, _l, ca, _cc, a, eng, _sf = mundo
    with pytest.raises(HorarioInvalido):
        api.configurar_horario(_h((0, [(ap, ci)])), ca)
    assert api.lectura.consultar.horario(a).dias == ()


@pytest.mark.ac("AC-009-01")
def test_sql_limite_un_minuto_de_diferencia_y_23_59_se_aceptan(mundo):
    api, _i, _l, ca, _cc, a, _e, _sf = mundo
    api.configurar_horario(_h((0, [(time(8), time(8, 1))]), (1, [(time(0), time(23, 59))])), ca)
    h = api.lectura.consultar.horario(a)
    assert h.tramos_del_dia(0) == (TramoDto(time(8), time(8, 1)),)
    assert h.tramos_del_dia(1) == (TramoDto(time(0), time(23, 59)),)


@pytest.mark.ac("AC-009-01")
def test_sql_solape_en_un_dia_rechaza_toda_la_semana_y_conserva_la_anterior(mundo):
    api, _i, _l, ca, _cc, a, _e, _sf = mundo
    api.configurar_horario(_h((2, [(time(8), time(12))])), ca)
    with pytest.raises(HorarioInvalido):
        api.configurar_horario(_h((0, [(time(8), time(9))]), (1, [(time(8), time(12)), (time(11), time(13))])), ca)
    assert [d.dia_semana for d in api.lectura.consultar.horario(a).dias] == [2]


# ------------------------------------------------------------------ AC-009-02

@pytest.mark.ac("AC-009-02")
@pytest.mark.parametrize("nombre,zona", [("", "America/Bogota"), ("   ", "America/Bogota"), (None, "America/Bogota"),
                                         ("Lav", ""), ("Lav", None), ("Lav", "No/Existe"), ("x" * 121, "America/Bogota")])
def test_sql_datos_obligatorios_faltantes_se_rechazan_y_no_persisten(mundo, nombre, zona):
    api, _i, _l, ca, _cc, a, eng, _sf = mundo
    antes = _fila(eng, a)
    with pytest.raises(DatosLavaderoInvalidos):
        api.actualizar_datos(ActualizarDatosCmd(nombre, zona), ca)
    assert _fila(eng, a) == antes


@pytest.mark.ac("AC-009-02")
def test_sql_nombre_de_120_caracteres_es_el_limite_valido(mundo):
    api, _i, _l, ca, _cc, a, eng, _sf = mundo
    api.actualizar_datos(ActualizarDatosCmd("n" * 120, "America/Bogota"), ca)
    assert _fila(eng, a)[0] == "n" * 120


# ------------------------------------------------------------------ AC-009-03 / AC-009-04: limites de reglas

@pytest.mark.ac("AC-009-03")
def test_sql_limite_minimo_vs_maximo(mundo):
    api, _i, _l, ca, _cc, a, eng, _sf = mundo
    antes = _fila(eng, a)
    with pytest.raises(ReglasInvalidas):  # 48 h == 2 dias: igualdad rechazada (P09-02)
        api.configurar_reglas(ConfigurarReglasCmd(48, 2, 2, 24, 1), ca)
    with pytest.raises(ReglasInvalidas):  # 49 h > 2 dias
        api.configurar_reglas(ConfigurarReglasCmd(49, 2, 2, 24, 1), ca)
    assert _fila(eng, a) == antes
    api.configurar_reglas(ConfigurarReglasCmd(47, 2, 2, 24, 1), ca)  # 47 h < 48 h
    assert _fila(eng, a)[2] == 47


@pytest.mark.ac("AC-009-04")
@pytest.mark.parametrize("campo", ["min_anticipacion_horas", "max_anticipacion_dias", "limite_cambio_horas",
                                   "aviso_1_horas", "aviso_2_horas"])
@pytest.mark.parametrize("valor", [0, -1])
def test_sql_no_positivos_y_avisos_no_anteriores_a_la_cita_se_rechazan(mundo, campo, valor):
    api, _i, _l, ca, _cc, a, eng, _sf = mundo
    antes = _fila(eng, a)
    kw = dict(min_anticipacion_horas=2, max_anticipacion_dias=30, limite_cambio_horas=2, aviso_1_horas=24,
              aviso_2_horas=1)
    kw[campo] = valor
    with pytest.raises(ReglasInvalidas):
        api.configurar_reglas(ConfigurarReglasCmd(**kw), ca)
    assert _fila(eng, a) == antes


@pytest.mark.ac("AC-009-04")
def test_sql_el_valor_positivo_minimo_1_es_valido_en_todas_las_reglas(mundo):
    api, _i, _l, ca, _cc, a, eng, _sf = mundo
    api.configurar_reglas(ConfigurarReglasCmd(1, 1, 1, 1, 1), ca)
    assert _fila(eng, a)[2:] == (1, 1, 1, 1, 1)


# ------------------------------------------------------------------ BR-04: rol (SQL real)

@pytest.mark.ac("AC-009-01")
def test_sql_cliente_no_puede_configurar_nada(mundo):
    api, _i, _l, _ca, cc, a, eng, _sf = mundo
    antes = _fila(eng, a)
    for op in (
        lambda: api.ver_configuracion(cc),
        lambda: api.actualizar_datos(ActualizarDatosCmd("X", "America/Lima"), cc),
        lambda: api.configurar_horario(_h((0, [(time(8), time(9))])), cc),
        lambda: api.configurar_reglas(ConfigurarReglasCmd(5, 5, 5, 5, 5), cc),
    ):
        with pytest.raises(NoAutorizado):
            op()
    assert _fila(eng, a) == antes and api.lectura.consultar.horario(a).dias == ()


@pytest.mark.ac("AC-009-01")
def test_sql_ctx_que_afirma_rol_admin_siendo_cliente_es_rechazado(mundo):
    """El rol se verifica contra la base, no contra lo que declare el Contexto."""
    api, _i, _l, _ca, cc, a, _e, _sf = mundo
    mentiroso = Contexto(cc.usuario_id, a, Rol.ADMINISTRADOR)
    with pytest.raises(NoAutorizado):
        api.configurar_reglas(ConfigurarReglasCmd(5, 5, 5, 5, 5), mentiroso)


# ------------------------------------------------------------------ P09-07: cache de ExisteLavadero

class _Contador:
    def __init__(self, eng) -> None:
        self.n = 0
        self._eng = eng
        event.listen(eng, "before_cursor_execute", self._cuenta)

    def _cuenta(self, _c, _cur, sentencia, *_a):
        if "FROM lavadero" in sentencia:
            self.n += 1

    def cerrar(self) -> None:
        event.remove(self._eng, "before_cursor_execute", self._cuenta)


@pytest.mark.ac("AC-015-01")
def test_cache_existe_lavadero_primer_start_correcto_y_siguientes_sin_consulta(mundo):
    """Sin cache (primer uso) consulta la base y es correcto; con cache no vuelve a consultar."""
    _api, ident, lectura, _ca, _cc, a, eng, _sf = mundo
    c = _Contador(eng)
    try:
        assert lectura.existe_lavadero(a) is True
        assert c.n == 1  # primer uso: consulta real
        for _ in range(5):
            assert lectura.existe_lavadero(a) is True
        assert c.n == 1  # cache caliente: 0 consultas extra
        # /start completo con cache fria (otra composicion) tambien resuelve correctamente.
        r = ident.iniciar_bot(IniciarBotCmd(TG + 5, str(a)))
        assert r.lavadero_id == a
        assert ident.registrar_cliente(RegistrarClienteCmd(TG + 5, a, "Ana")).creado
    finally:
        c.cerrar()


@pytest.mark.ac("AC-015-02")
def test_cache_no_guarda_negativos_lavadero_creado_despues_pasa_a_existir(mundo):
    _api, ident, lectura, _ca, _cc, _a, eng, _sf = mundo
    futuro = uuid4()
    assert lectura.existe_lavadero(futuro) is False
    with pytest.raises(EnlaceInvalido):
        ident.iniciar_bot(IniciarBotCmd(TG + 6, str(futuro)))
    with eng.begin() as cx:
        cx.execute(text("INSERT INTO lavadero (id, nombre) VALUES (:i,'QA-tardio')"), {"i": futuro})
    try:
        assert lectura.existe_lavadero(futuro) is True
        assert ident.iniciar_bot(IniciarBotCmd(TG + 6, str(futuro))).lavadero_id == futuro
    finally:
        with eng.begin() as cx:
            cx.execute(text("DELETE FROM lavadero WHERE id=:i"), {"i": futuro})


@pytest.mark.ac("AC-015-02")
def test_cache_no_confunde_lavaderos_inexistentes_con_conocidos(mundo):
    _api, ident, lectura, _ca, _cc, a, _e, _sf = mundo
    assert lectura.existe_lavadero(a) is True  # A queda en cache
    assert lectura.existe_lavadero(uuid4()) is False
    with pytest.raises(EnlaceInvalido):
        ident.iniciar_bot(IniciarBotCmd(TG + 7, str(uuid4())))


@pytest.mark.ac("AC-015-01")
def test_cache_es_segura_con_hilos_cold_start_simultaneo(mundo):
    _api, _i, lectura, _ca, _cc, a, _e, _sf = mundo
    res: list[bool] = []
    barrera = threading.Barrier(20)

    def worker():
        barrera.wait()
        res.append(lectura.existe_lavadero(a))

    ts = [threading.Thread(target=worker) for _ in range(20)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert res == [True] * 20


@pytest.mark.ac("AC-009-01")
def test_lectura_de_lavadero_inexistente_es_no_encontrado(mundo):
    _api, _i, lectura, _ca, _cc, _a, _e, _sf = mundo
    with pytest.raises(NoEncontrado):
        lectura.consultar(uuid4())
