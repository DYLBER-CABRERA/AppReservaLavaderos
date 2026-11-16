"""Modo demo (fuera de SPEC): sin marca AC."""
from uuid import UUID, uuid4

import pytest

from src.bootstrap.config import Config
from src.bootstrap.container import componer
from src.modules.identidad_acceso.application.demo import CambiarRolDemo, CambioAplicado
from src.modules.identidad_acceso.domain.errores_demo import (
    LavaderoDemoNoConfigurado,
    ModoDemoDesactivado,
    RolInvalido,
    SinMembresiaDemo,
)
from src.shared.contexto import Rol

DB = "postgresql+psycopg://x:x@localhost:1/x"


class RepoFalso:
    """Membresias en memoria: (telegram_id, lavadero_id) -> [usuario_id, rol]."""

    def __init__(self) -> None:
        self.datos: dict[tuple[int, UUID], list] = {}

    def cambiar_rol_propio(self, telegram_id, lavadero_id, rol):
        m = self.datos.get((telegram_id, lavadero_id))
        if m is None:
            return None
        anterior, m[1] = m[1], rol
        return CambioAplicado(m[0], anterior)


def test_modo_apagado_no_se_compone():
    app = componer(Config(database_url=DB, demo_mode=False, demo_lavadero_id=uuid4()))
    assert app.cambiar_rol_demo is None


def test_modo_encendido_se_compone():
    app = componer(Config(database_url=DB, demo_mode=True, demo_lavadero_id=uuid4()))
    assert app.cambiar_rol_demo is not None


def test_modo_apagado_rechaza_aunque_se_construya():
    with pytest.raises(ModoDemoDesactivado):
        CambiarRolDemo(RepoFalso(), False, uuid4())(1, "cliente")


def test_sin_lavadero_demo():
    with pytest.raises(LavaderoDemoNoConfigurado):
        CambiarRolDemo(RepoFalso(), True, None)(1, "cliente")


def test_solo_cambia_membresia_propia():
    demo, otro_lav = uuid4(), uuid4()
    repo = RepoFalso()
    repo.datos[(1, demo)] = [uuid4(), Rol.CLIENTE]
    repo.datos[(2, demo)] = [uuid4(), Rol.CLIENTE]  # otro usuario
    repo.datos[(1, otro_lav)] = [uuid4(), Rol.CLIENTE]  # otro lavadero
    r = CambiarRolDemo(repo, True, demo)(1, " Administrador ")
    assert (r.rol_anterior, r.rol_nuevo, r.lavadero_id) == (Rol.CLIENTE, Rol.ADMINISTRADOR, demo)
    assert repo.datos[(1, demo)][1] == Rol.ADMINISTRADOR
    assert repo.datos[(2, demo)][1] == Rol.CLIENTE
    assert repo.datos[(1, otro_lav)][1] == Rol.CLIENTE


def test_rol_invalido_no_toca_nada():
    demo = uuid4()
    repo = RepoFalso()
    repo.datos[(1, demo)] = [uuid4(), Rol.CLIENTE]
    with pytest.raises(RolInvalido):
        CambiarRolDemo(repo, True, demo)(1, "superadmin")
    assert repo.datos[(1, demo)][1] == Rol.CLIENTE


def test_usuario_sin_membresia():
    with pytest.raises(SinMembresiaDemo):
        CambiarRolDemo(RepoFalso(), True, uuid4())(99, "empleado")


def test_registra_log(caplog):
    demo = uuid4()
    repo = RepoFalso()
    repo.datos[(1, demo)] = [uuid4(), Rol.CLIENTE]
    with caplog.at_level("INFO", logger="demo.rol"):
        CambiarRolDemo(repo, True, demo)(1, "empleado")
    assert "rol_anterior=cliente" in caplog.text and "rol_nuevo=empleado" in caplog.text
