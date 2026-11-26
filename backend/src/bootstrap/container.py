"""Composicion manual de dependencias (sin contenedor DI). Los modulos agregan aqui sus casos de uso."""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.bootstrap.config import Config, cargar_config
from src.modules.atencion.application import AtencionApi, FinalizarAtencion, IniciarAtencion
from src.modules.catalogo.application import (
    ActivarServicio,
    ActivarTipoVehiculo,
    CatalogoApi,
    ConsultarCatalogo,
    ConsultarTarifasServicio,
    CrearServicio,
    CrearTipoVehiculo,
    DefinirTarifa,
    DesactivarServicio,
    DesactivarTipoVehiculo,
    EditarServicio,
    EditarTipoVehiculo,
    ListarServicios,
    ListarTiposVehiculo,
    VerServicio,
    VerTipoVehiculo,
)
from src.modules.catalogo.infrastructure.sql import CatalogoUowSql
from src.modules.configuracion.application import (
    ActualizarDatosLavadero,
    ConfiguracionApi,
    ConfigurarHorario,
    ConfigurarPuestos,
    ConfigurarReglas,
    ConsultarConfiguracion,
    ExisteLavadero,
    LecturaConfiguracionApi,
    VerConfiguracion,
)
from src.modules.configuracion.infrastructure.sql import ConfiguracionUowSql
from src.modules.consultas.application import ConsultasApi, GenerarReporte, PeriodoRapido
from src.modules.consultas.infrastructure.sql import ReportesUowSql
from src.modules.identidad_acceso.application import (
    Autorizacion,
    DesactivarEmpleado,
    IdentidadApi,
    IniciarBot,
    LecturaIdentidad,
    ListarEmpleados,
    ObtenerMiId,
    RegistrarCliente,
    ResolverContexto,
    VincularEmpleado,
)
from src.modules.identidad_acceso.application.demo import CambiarRolDemo
from src.modules.identidad_acceso.infrastructure.demo_sql import MembresiaDemoSql
from src.modules.identidad_acceso.infrastructure.sql import IdentidadUowSql
from src.modules.notificaciones.application import (
    AlCancelar,
    AlConfirmar,
    AlModificar,
    NotificacionesApi,
    ReclamarPendientes,
    RegistrarResultado,
)
from src.modules.notificaciones.infrastructure.sql import NotificacionesUowSql
from src.modules.reservas.application import (
    POLITICA_ADMINISTRADOR,
    CambiarEstadoReserva,
    ConfirmarCancelacion,
    ConfirmarModificacion,
    ConfirmarReserva,
    ConsultarAgenda,
    ConsultarDisponibilidadServicio,
    ConsultarFranjasLibres,
    ConsultarFranjasParaModificar,
    ConsultarSobrecupo,
    ListarMisReservas,
    ObtenerMiReserva,
    ObtenerReservaDeAgenda,
    ObtenerReservaParaAviso,
    PrepararCancelacion,
    PrepararModificacion,
    PrepararReserva,
    ReservasApi,
    SugerirFechasConCupo,
)
from src.modules.reservas.infrastructure.sql import ReservasUowSql
from src.shared.clock import Clock, RelojSistema


def crear_engine(config: Config) -> Engine:
    return create_engine(config.database_url, pool_pre_ping=True, pool_size=config.db_pool_size,
                         max_overflow=config.db_max_overflow)


@dataclass
class Aplicacion:
    config: Config
    engine: Engine
    session_factory: sessionmaker[Session]
    reloj: Clock
    identidad: IdentidadApi
    configuracion: ConfiguracionApi
    catalogo: CatalogoApi
    reservas: ReservasApi
    cambiar_rol_demo: CambiarRolDemo | None = None  # solo si DEMO_MODE=true
    atencion: AtencionApi | None = None  # SPEC-007
    notificaciones: NotificacionesApi | None = None  # SPEC-005 (la interfaz lo consume, ver P05-10)
    consultas: ConsultasApi | None = None  # SPEC-014
    # Specs posteriores: casos de uso por modulo (identidad, catalogo, reservas, ...).


def componer_lectura_configuracion(sf: sessionmaker[Session]) -> LecturaConfiguracionApi:
    def uow() -> ConfiguracionUowSql:
        return ConfiguracionUowSql(sf)

    return LecturaConfiguracionApi(existe_lavadero=ExisteLavadero(uow), consultar=ConsultarConfiguracion(uow))


def componer_identidad(
    sf: sessionmaker[Session], lectura_config: LecturaConfiguracionApi | None = None
) -> IdentidadApi:
    """El lavadero se valida por la API de configuracion (P15-01), no leyendo su tabla."""
    existe = (lectura_config or componer_lectura_configuracion(sf)).existe_lavadero

    def uow() -> IdentidadUowSql:
        return IdentidadUowSql(sf, existe)

    autz = Autorizacion(uow)
    return IdentidadApi(
        iniciar_bot=IniciarBot(uow),
        registrar_cliente=RegistrarCliente(uow),
        resolver_contexto=ResolverContexto(uow),
        obtener_mi_id=ObtenerMiId(),
        autorizacion=autz,
        vincular_empleado=VincularEmpleado(uow, autz),
        desactivar_empleado=DesactivarEmpleado(uow, autz),
        listar_empleados=ListarEmpleados(uow, autz),
        lectura=LecturaIdentidad(uow),
    )


def componer_configuracion(
    sf: sessionmaker[Session], identidad: IdentidadApi, lectura: LecturaConfiguracionApi | None = None
) -> ConfiguracionApi:
    def uow() -> ConfiguracionUowSql:
        return ConfiguracionUowSql(sf)

    autz = identidad.autorizacion
    return ConfiguracionApi(
        lectura=lectura or componer_lectura_configuracion(sf),
        ver_configuracion=VerConfiguracion(uow, autz),
        actualizar_datos=ActualizarDatosLavadero(uow, autz),
        configurar_horario=ConfigurarHorario(uow, autz),
        configurar_reglas=ConfigurarReglas(uow, autz),
        configurar_puestos=ConfigurarPuestos(uow, autz),
    )


def componer_catalogo(sf: sessionmaker[Session], identidad: IdentidadApi) -> CatalogoApi:
    def uow() -> CatalogoUowSql:
        return CatalogoUowSql(sf)

    autz = identidad.autorizacion
    return CatalogoApi(
        lectura=ConsultarCatalogo(uow),
        crear_servicio=CrearServicio(uow, autz),
        editar_servicio=EditarServicio(uow, autz),
        desactivar_servicio=DesactivarServicio(uow, autz),
        activar_servicio=ActivarServicio(uow, autz),
        ver_servicio=VerServicio(uow, autz),
        listar_servicios=ListarServicios(uow, autz),
        crear_tipo=CrearTipoVehiculo(uow, autz),
        editar_tipo=EditarTipoVehiculo(uow, autz),
        desactivar_tipo=DesactivarTipoVehiculo(uow, autz),
        activar_tipo=ActivarTipoVehiculo(uow, autz),
        ver_tipo=VerTipoVehiculo(uow, autz),
        listar_tipos=ListarTiposVehiculo(uow, autz),
        definir_tarifa=DefinirTarifa(uow, autz),
        consultar_tarifas_servicio=ConsultarTarifasServicio(uow, autz),
    )


def componer_reservas(
    sf: sessionmaker[Session], identidad: IdentidadApi, catalogo: CatalogoApi,
    configuracion: ConfiguracionApi, reloj: Clock,
) -> ReservasApi:
    def uow() -> ReservasUowSql:
        return ReservasUowSql(sf)

    args = (uow, catalogo.lectura, configuracion.lectura, identidad.autorizacion, reloj)
    admin = POLITICA_ADMINISTRADOR  # SPEC-008 (DEC-074)
    return ReservasApi(
        consultar_franjas_libres=ConsultarFranjasLibres(*args),
        preparar_reserva=PrepararReserva(*args),
        confirmar_reserva=ConfirmarReserva(*args),
        consultar_sobrecupo=ConsultarSobrecupo(uow, configuracion.lectura, identidad.autorizacion, reloj),
        listar_mis_reservas=ListarMisReservas(*args),
        obtener_mi_reserva=ObtenerMiReserva(*args),
        consultar_franjas_para_modificar=ConsultarFranjasParaModificar(*args),
        preparar_modificacion=PrepararModificacion(*args),
        confirmar_modificacion=ConfirmarModificacion(*args),
        preparar_cancelacion=PrepararCancelacion(*args),
        confirmar_cancelacion=ConfirmarCancelacion(*args),
        consultar_agenda=ConsultarAgenda(*args, identidad.lectura),
        obtener_reserva_de_agenda=ObtenerReservaDeAgenda(*args, identidad.lectura),
        cambiar_estado_reserva=CambiarEstadoReserva(*args, identidad.lectura),
        consultar_franjas_para_modificar_negocio=ConsultarFranjasParaModificar(*args, politica=admin),
        preparar_modificacion_negocio=PrepararModificacion(*args, politica=admin),
        confirmar_modificacion_negocio=ConfirmarModificacion(*args, politica=admin),
        preparar_cancelacion_negocio=PrepararCancelacion(*args, politica=admin),
        confirmar_cancelacion_negocio=ConfirmarCancelacion(*args, politica=admin),
        obtener_para_aviso=ObtenerReservaParaAviso(*args),
        consultar_disponibilidad=ConsultarDisponibilidadServicio(*args),
        sugerir_fechas_con_cupo=SugerirFechasConCupo(*args),
    )


def componer_atencion(reservas: ReservasApi) -> AtencionApi:
    return AtencionApi(
        consultar_agenda=reservas.consultar_agenda,
        ver_reserva=reservas.obtener_reserva_de_agenda,
        iniciar_atencion=IniciarAtencion(reservas.cambiar_estado_reserva),
        finalizar_atencion=FinalizarAtencion(reservas.cambiar_estado_reserva),
    )


def componer_notificaciones(
    sf: sessionmaker[Session], identidad: IdentidadApi, configuracion: ConfiguracionApi,
    reservas: ReservasApi, reloj: Clock,
) -> NotificacionesApi:
    def uow() -> NotificacionesUowSql:
        return NotificacionesUowSql(sf)

    args = (uow, reservas.obtener_para_aviso, configuracion.lectura, identidad.autorizacion, reloj)
    return NotificacionesApi(
        al_confirmar=AlConfirmar(*args),
        al_modificar=AlModificar(*args),
        al_cancelar=AlCancelar(*args),
        reclamar_pendientes=ReclamarPendientes(
            uow, reservas.obtener_para_aviso, identidad.lectura, configuracion.lectura, reloj
        ),
        registrar_resultado=RegistrarResultado(uow, reloj),
    )


def componer_consultas(
    sf: sessionmaker[Session], identidad: IdentidadApi, configuracion: ConfiguracionApi, reloj: Clock
) -> ConsultasApi:
    def uow() -> ReportesUowSql:
        return ReportesUowSql(sf)

    autz = identidad.autorizacion
    return ConsultasApi(
        generar_reporte=GenerarReporte(uow, configuracion.lectura, autz, reloj),
        periodo_rapido=PeriodoRapido(configuracion.lectura, autz, reloj),
    )


def componer(config: Config | None = None, reloj: Clock | None = None) -> Aplicacion:
    config = config or cargar_config()
    engine = crear_engine(config)
    sf = sessionmaker(engine, expire_on_commit=False)
    cambiar_rol_demo = (
        CambiarRolDemo(MembresiaDemoSql(sf), True, config.demo_lavadero_id)
        if config.demo_mode
        else None
    )
    lectura = componer_lectura_configuracion(sf)
    identidad = componer_identidad(sf, lectura)
    reloj = reloj or RelojSistema()
    configuracion = componer_configuracion(sf, identidad, lectura)
    catalogo = componer_catalogo(sf, identidad)
    reservas = componer_reservas(sf, identidad, catalogo, configuracion, reloj)
    return Aplicacion(
        config=config,
        engine=engine,
        session_factory=sf,
        identidad=identidad,
        configuracion=configuracion,
        catalogo=catalogo,
        reservas=reservas,
        atencion=componer_atencion(reservas),
        notificaciones=componer_notificaciones(sf, identidad, configuracion, reservas, reloj),
        consultas=componer_consultas(sf, identidad, configuracion, reloj),
        cambiar_rol_demo=cambiar_rol_demo,
        reloj=reloj,
    )
