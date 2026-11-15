from datetime import UTC, datetime, timedelta

import pytest

from src.shared.clock import RelojFalso, RelojSistema
from src.shared.errores import ErrorDominio, NoAutorizado
from src.shared.paginacion import paginar, paginar_texto


def test_reloj_falso_avanza():
    r = RelojFalso(datetime(2026, 1, 1, 10, tzinfo=UTC))
    r.avanzar(timedelta(hours=2))
    assert r.ahora() == datetime(2026, 1, 1, 12, tzinfo=UTC)
    with pytest.raises(ValueError):
        RelojFalso(datetime(2026, 1, 1))


def test_reloj_sistema_con_zona():
    assert RelojSistema().ahora().tzinfo is not None


def test_errores_jerarquia():
    assert issubclass(NoAutorizado, ErrorDominio)
    assert NoAutorizado().codigo == "no_autorizado"


def test_paginar():
    p = paginar(list(range(25)), pagina=2, tamano=10)
    assert p.items == (20, 21, 22, 23, 24) and not p.hay_siguiente and p.hay_anterior
    assert paginar([], 5).total_paginas == 1


def test_paginar_texto_respeta_limite():
    pags = paginar_texto(["x" * 40] * 10, limite=100)
    assert all(len(p) <= 100 for p in pags) and len(pags) > 1
