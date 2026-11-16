"""SPEC-015 con repositorios en memoria (dominio + casos de uso)."""
from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from src.modules.identidad_acceso.application import (
    Autorizacion,
    EstadoInicio,
    IniciarBot,
    IniciarBotCmd,
    ObtenerMiId,
    RegistrarCliente,
    RegistrarClienteCmd,
    ResolverContexto,
)
from src.modules.identidad_acceso.domain.modelo import (
    EnlaceInvalido,
    Membresia,
    MembresiaDesactivada,
    SinPerfilEnLavadero,
    Usuario,
)
from src.shared.contexto import Contexto, Rol
from src.shared.errores import NoAutorizado, NoEncontrado, ValidacionError


class Almacen:
    def __init__(self) -> None:
        self.usuarios: dict[int, Usuario] = {}
        self.membresias: dict[tuple[UUID, UUID], Membresia] = {}
        self.lavaderos: set[UUID] = set()


class _Usuarios:
    def __init__(self, a: Almacen) -> None:
        self.a = a

    def por_telegram_id(self, telegram_id):
        return self.a.usuarios.get(telegram_id)

    def obtener_o_crear(self, telegram_id, nombre):
        return self.a.usuarios.setdefault(telegram_id, Usuario(uuid4(), telegram_id, nombre))


class _Membresias:
    def __init__(self, a: Almacen) -> None:
        self.a = a

    def obtener(self, usuario_id, lavadero_id):
        return self.a.membresias.get((usuario_id, lavadero_id))

    def listar_activas(self, usuario_id):
        return [m for m in self.a.membresias.values() if m.usuario_id == usuario_id and m.activo]

    def obtener_o_crear(self, usuario_id, lavadero_id, rol):
        k = (usuario_id, lavadero_id)
        if k in self.a.membresias:
            return self.a.membresias[k], False
        m = Membresia(uuid4(), usuario_id, lavadero_id, rol, True)
        self.a.membresias[k] = m
        return m, True


class _Lavaderos:
    def __init__(self, a: Almacen) -> None:
        self.a = a

    def existe(self, lavadero_id):
        return lavadero_id in self.a.lavaderos


class UowMem:
    def __init__(self, a: Almacen) -> None:
        self.usuarios, self.membresias, self.lavaderos = _Usuarios(a), _Membresias(a), _Lavaderos(a)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def commit(self):
        return None


@pytest.fixture
def alm() -> Almacen:
    a = Almacen()
    a.lavaderos |= {LAV_A, LAV_B}
    return a


LAV_A, LAV_B = uuid4(), uuid4()


@pytest.fixture
def uow(alm):
    return lambda: UowMem(alm)


@pytest.mark.ac("AC-015-01")
def test_inicio_nuevo_pide_nombre_y_registro_asocia_telegram_id(uow, alm):
    r = IniciarBot(uow)(IniciarBotCmd(111, str(LAV_A)))
    assert r.estado is EstadoInicio.REQUIERE_NOMBRE and r.lavadero_id == LAV_A
    p = RegistrarCliente(uow)(RegistrarClienteCmd(111, LAV_A, "  Ana   Perez "))
    assert p.creado and p.rol is Rol.CLIENTE and p.telegram_id == 111 and p.nombre == "Ana Perez"


@pytest.mark.ac("AC-015-01")
@pytest.mark.parametrize("nombre", ["", "   ", "x" * 121, "a\x00b"])
def test_nombre_invalido_rechazado(uow, nombre):
    with pytest.raises(ValidacionError):
        RegistrarCliente(uow)(RegistrarClienteCmd(111, LAV_A, nombre))


@pytest.mark.ac("AC-015-02")
@pytest.mark.ac("AC-015-05")
@pytest.mark.parametrize("payload", [None, "", "  ", "abc", "123", str(uuid4())])
def test_enlace_sin_lavadero_valido(uow, payload):
    with pytest.raises(EnlaceInvalido):
        IniciarBot(uow)(IniciarBotCmd(111, payload))


@pytest.mark.ac("AC-015-05")
def test_start_sin_payload_con_una_membresia_activa_reconoce(uow, alm):
    RegistrarCliente(uow)(RegistrarClienteCmd(111, LAV_A, "Ana"))
    r = IniciarBot(uow)(IniciarBotCmd(111, None))
    assert r.estado is EstadoInicio.RECONOCIDO and r.lavadero_id == LAV_A
    assert r.rol is Rol.CLIENTE and r.nombre == "Ana" and r.usuario_id is not None


@pytest.mark.ac("AC-015-05")
def test_start_sin_payload_sin_perfil_sigue_siendo_enlace_invalido(uow):
    with pytest.raises(EnlaceInvalido):
        IniciarBot(uow)(IniciarBotCmd(999, None))


@pytest.mark.ac("AC-015-05")
def test_start_sin_payload_con_varias_membresias_sigue_siendo_enlace_invalido(uow, alm):
    RegistrarCliente(uow)(RegistrarClienteCmd(111, LAV_A, "Ana"))
    RegistrarCliente(uow)(RegistrarClienteCmd(111, LAV_B, "Ana"))
    with pytest.raises(EnlaceInvalido):
        IniciarBot(uow)(IniciarBotCmd(111, None))


@pytest.mark.ac("AC-015-02")
def test_registrar_en_lavadero_inexistente(uow):
    with pytest.raises(EnlaceInvalido):
        RegistrarCliente(uow)(RegistrarClienteCmd(111, uuid4(), "Ana"))


@pytest.mark.ac("AC-015-03")
def test_ya_registrado_se_reconoce_sin_duplicar(uow, alm):
    RegistrarCliente(uow)(RegistrarClienteCmd(111, LAV_A, "Ana"))
    r = IniciarBot(uow)(IniciarBotCmd(111, str(LAV_A)))
    assert r.estado is EstadoInicio.RECONOCIDO and r.rol is Rol.CLIENTE and r.nombre == "Ana"
    p2 = RegistrarCliente(uow)(RegistrarClienteCmd(111, LAV_A, "Otro"))
    assert not p2.creado and p2.nombre == "Ana"
    assert len(alm.membresias) == 1 and len(alm.usuarios) == 1


@pytest.mark.ac("AC-015-03")
def test_un_rol_por_lavadero_no_degrada_empleado(uow, alm):
    u = alm.usuarios.setdefault(222, Usuario(uuid4(), 222, "Emp"))
    alm.membresias[(u.id, LAV_A)] = Membresia(uuid4(), u.id, LAV_A, Rol.EMPLEADO, True)
    p = RegistrarCliente(uow)(RegistrarClienteCmd(222, LAV_A, "Emp"))
    assert p.rol is Rol.EMPLEADO and not p.creado


@pytest.mark.ac("AC-015-03")
def test_cliente_en_dos_lavaderos_crea_perfil_nuevo(uow, alm):
    RegistrarCliente(uow)(RegistrarClienteCmd(111, LAV_A, "Ana"))
    assert IniciarBot(uow)(IniciarBotCmd(111, str(LAV_B))).estado is EstadoInicio.REQUIERE_NOMBRE
    p = RegistrarCliente(uow)(RegistrarClienteCmd(111, LAV_B, "Ana"))
    assert p.creado and len(alm.usuarios) == 1 and len(alm.membresias) == 2


@pytest.mark.ac("AC-015-04")
def test_sin_perfil_es_rechazado_con_lavadero_para_el_enlace(uow):
    with pytest.raises(SinPerfilEnLavadero) as e:
        ResolverContexto(uow)(999, LAV_A)
    assert e.value.lavadero_id == LAV_A and isinstance(e.value, NoAutorizado)
    ctx = Contexto(uuid4(), LAV_A, Rol.CLIENTE)
    with pytest.raises(SinPerfilEnLavadero):
        Autorizacion(uow).exigir(ctx, Rol.CLIENTE)


@pytest.mark.ac("AC-015-04")
def test_membresia_desactivada_rechazada(uow, alm):
    u = alm.usuarios.setdefault(222, Usuario(uuid4(), 222, "Emp"))
    alm.membresias[(u.id, LAV_A)] = Membresia(uuid4(), u.id, LAV_A, Rol.EMPLEADO, False)
    with pytest.raises(MembresiaDesactivada):
        ResolverContexto(uow)(222, LAV_A)
    with pytest.raises(MembresiaDesactivada):
        IniciarBot(uow)(IniciarBotCmd(222, str(LAV_A)))
    with pytest.raises(MembresiaDesactivada):
        Autorizacion(uow).exigir(Contexto(u.id, LAV_A, Rol.EMPLEADO), Rol.EMPLEADO)
    with pytest.raises(MembresiaDesactivada) as e:
        ResolverContexto(uow)(222, LAV_A)
    assert e.value.codigo == "membresia_desactivada" != SinPerfilEnLavadero.codigo
    assert isinstance(e.value, NoAutorizado) and not isinstance(e.value, SinPerfilEnLavadero)
    with pytest.raises(MembresiaDesactivada):
        RegistrarCliente(uow)(RegistrarClienteCmd(222, LAV_A, "Emp"))


@pytest.mark.ac("AC-015-04")
def test_autorizacion_por_rol_y_ctx_falsificado(uow):
    p = RegistrarCliente(uow)(RegistrarClienteCmd(111, LAV_A, "Ana"))
    autz = Autorizacion(uow)
    ctx = ResolverContexto(uow)(111, LAV_A)
    autz.exigir(ctx, Rol.CLIENTE)
    autz.exigir(ctx)  # cualquier rol activo
    with pytest.raises(NoAutorizado):
        autz.exigir(ctx, Rol.ADMINISTRADOR, Rol.EMPLEADO)
    with pytest.raises(SinPerfilEnLavadero):  # ctx dice administrador pero la BD dice cliente
        autz.exigir(Contexto(p.usuario_id, LAV_A, Rol.ADMINISTRADOR), Rol.ADMINISTRADOR)


@pytest.mark.ac("AC-015-04")
def test_otro_lavadero_no_hereda_acceso_ni_ve_recursos(uow):
    RegistrarCliente(uow)(RegistrarClienteCmd(111, LAV_A, "Ana"))
    ctx_a = ResolverContexto(uow)(111, LAV_A)
    with pytest.raises(SinPerfilEnLavadero):
        ResolverContexto(uow)(111, LAV_B)
    with pytest.raises(SinPerfilEnLavadero):  # ctx de A reutilizado contra B
        Autorizacion(uow).exigir(Contexto(ctx_a.usuario_id, LAV_B, Rol.CLIENTE), Rol.CLIENTE)
    Autorizacion.exigir_recurso(ctx_a, LAV_A)
    with pytest.raises(NoEncontrado):
        Autorizacion.exigir_recurso(ctx_a, LAV_B)


@pytest.mark.ac("RF-015-01")
def test_miid_devuelve_telegram_id_sin_perfil():
    assert ObtenerMiId()(123456) == 123456
