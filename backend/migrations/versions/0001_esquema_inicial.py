"""Esquema inicial (ER de docs/ARQUITECTURA.md)

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _id() -> sa.Column:
    return sa.Column(
        "id", pg.UUID(as_uuid=True), primary_key=True,
        server_default=sa.text("gen_random_uuid()"), nullable=False,
    )


def _fk(nombre: str, destino: str, nullable: bool = False) -> sa.Column:
    return sa.Column(nombre, pg.UUID(as_uuid=True), sa.ForeignKey(f"{destino}.id"), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "lavadero",
        _id(),
        sa.Column("nombre", sa.String(120), nullable=False),
        sa.Column("zona_horaria", sa.String(64), nullable=False, server_default="America/Bogota"),
        sa.Column("puestos", sa.Integer, nullable=False, server_default="1"),
        sa.Column("min_anticipacion_horas", sa.Integer, nullable=False, server_default="2"),
        sa.Column("max_anticipacion_dias", sa.Integer, nullable=False, server_default="30"),
        sa.Column("limite_cambio_horas", sa.Integer, nullable=False, server_default="2"),
        sa.Column("aviso_1_horas", sa.Integer, nullable=False, server_default="24"),
        sa.Column("aviso_2_horas", sa.Integer, nullable=False, server_default="1"),
        sa.CheckConstraint("puestos > 0", name="ck_lavadero_puestos"),
        sa.CheckConstraint("min_anticipacion_horas >= 0", name="ck_lavadero_min_antic"),
        sa.CheckConstraint("max_anticipacion_dias > 0", name="ck_lavadero_max_antic"),
        sa.CheckConstraint("limite_cambio_horas >= 0", name="ck_lavadero_limite_cambio"),
        sa.CheckConstraint("aviso_1_horas > 0 AND aviso_2_horas > 0", name="ck_lavadero_avisos"),
    )
    op.create_table(
        "horario_atencion",
        _id(),
        _fk("lavadero_id", "lavadero"),
        sa.Column("dia_semana", sa.Integer, nullable=False),
        sa.Column("apertura", sa.Time, nullable=False),
        sa.Column("cierre", sa.Time, nullable=False),
        sa.CheckConstraint("dia_semana BETWEEN 0 AND 6", name="ck_horario_dia"),
        sa.CheckConstraint("apertura < cierre", name="ck_horario_rango"),
    )
    op.create_index("ix_horario_lavadero_dia", "horario_atencion", ["lavadero_id", "dia_semana"])
    op.create_table(
        "usuario",
        _id(),
        sa.Column("telegram_id", sa.BigInteger, nullable=False, unique=True),
        sa.Column("nombre", sa.String(120), nullable=False),
    )
    op.create_table(
        "membresia",
        _id(),
        _fk("usuario_id", "usuario"),
        _fk("lavadero_id", "lavadero"),
        sa.Column("rol", sa.String(20), nullable=False),
        sa.Column("activo", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("usuario_id", "lavadero_id", name="uq_membresia_usuario_lavadero"),
        sa.CheckConstraint("rol IN ('cliente','empleado','administrador')", name="ck_membresia_rol"),
    )
    op.create_index("ix_membresia_lavadero", "membresia", ["lavadero_id"])
    op.create_table(
        "servicio",
        _id(),
        _fk("lavadero_id", "lavadero"),
        sa.Column("nombre", sa.String(120), nullable=False),
        sa.Column("descripcion", sa.Text, nullable=True),
        sa.Column("duracion_min", sa.Integer, nullable=False),
        sa.Column("activo", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.CheckConstraint("duracion_min > 0", name="ck_servicio_duracion"),
    )
    op.create_index("ix_servicio_lavadero", "servicio", ["lavadero_id"])
    op.create_table(
        "tipo_vehiculo",
        _id(),
        _fk("lavadero_id", "lavadero"),
        sa.Column("nombre", sa.String(120), nullable=False),
        sa.Column("activo", sa.Boolean, nullable=False, server_default=sa.true()),
    )
    op.create_index("ix_tipo_vehiculo_lavadero", "tipo_vehiculo", ["lavadero_id"])
    op.create_table(
        "tarifa",
        _id(),
        _fk("lavadero_id", "lavadero"),
        _fk("servicio_id", "servicio"),
        _fk("tipo_vehiculo_id", "tipo_vehiculo"),
        sa.Column("precio", sa.Numeric(12, 2), nullable=False),
        sa.UniqueConstraint("servicio_id", "tipo_vehiculo_id", name="uq_tarifa_servicio_tipo"),
        sa.CheckConstraint("precio > 0", name="ck_tarifa_precio"),
    )
    op.create_index("ix_tarifa_lavadero", "tarifa", ["lavadero_id"])
    op.create_table(
        "reserva",
        _id(),
        _fk("lavadero_id", "lavadero"),
        _fk("cliente_membresia_id", "membresia"),
        _fk("servicio_id", "servicio"),
        _fk("tipo_vehiculo_id", "tipo_vehiculo"),
        sa.Column("inicio", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fin", sa.DateTime(timezone=True), nullable=False),
        sa.Column("franjas", sa.Integer, nullable=False),
        sa.Column("precio", sa.Numeric(12, 2), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False, server_default="confirmada"),
        sa.Column("observaciones", sa.Text, nullable=True),
        sa.Column("clave_idempotencia", sa.String(100), nullable=False),
        sa.UniqueConstraint("lavadero_id", "clave_idempotencia", name="uq_reserva_idempotencia"),
        sa.CheckConstraint("fin > inicio", name="ck_reserva_rango"),
        sa.CheckConstraint("franjas > 0", name="ck_reserva_franjas"),
        sa.CheckConstraint("precio > 0", name="ck_reserva_precio"),
        sa.CheckConstraint(
            "estado IN ('confirmada','en atencion','finalizada','cancelada')", name="ck_reserva_estado"
        ),
    )
    op.create_index("ix_reserva_lavadero_inicio", "reserva", ["lavadero_id", "inicio"])
    op.create_index("ix_reserva_cliente", "reserva", ["cliente_membresia_id"])
    op.create_table(
        "historial_estado",
        _id(),
        _fk("reserva_id", "reserva"),
        _fk("lavadero_id", "lavadero"),
        sa.Column("estado_anterior", sa.String(20), nullable=True),
        sa.Column("estado_nuevo", sa.String(20), nullable=False),
        _fk("responsable_membresia_id", "membresia"),
        sa.Column("fecha", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_historial_reserva", "historial_estado", ["reserva_id"])
    op.create_table(
        "recordatorio",
        _id(),
        _fk("lavadero_id", "lavadero"),
        _fk("reserva_id", "reserva"),
        sa.Column("tipo", sa.String(30), nullable=False),
        sa.Column("programado_para", sa.DateTime(timezone=True), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False, server_default="pendiente"),
        sa.Column("intentos", sa.Integer, nullable=False, server_default="0"),
        sa.Column("enviado_en", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_recordatorio_pendientes", "recordatorio", ["estado", "programado_para"])
    op.create_index("ix_recordatorio_reserva", "recordatorio", ["reserva_id"])


def downgrade() -> None:
    for t in (
        "recordatorio", "historial_estado", "reserva", "tarifa", "tipo_vehiculo",
        "servicio", "membresia", "usuario", "horario_atencion", "lavadero",
    ):
        op.drop_table(t)
