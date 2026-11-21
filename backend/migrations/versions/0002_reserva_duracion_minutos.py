"""SPEC-003: snapshot de la duracion en la reserva (DEC-034, DEC-041). Migracion aditiva.

La columna admite NULL para insertar filas sin ella (datos previos y sembrados externos); las existentes se
rellenan con franjas x 30 y la lectura usa COALESCE(duracion_minutos, franjas * 30).
`fin = inicio + franjas x 30 min`.

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("reserva", sa.Column("duracion_minutos", sa.Integer, nullable=True))
    op.execute("UPDATE reserva SET duracion_minutos = franjas * 30 WHERE duracion_minutos IS NULL")
    op.create_check_constraint(
        "ck_reserva_duracion",
        "reserva",
        "duracion_minutos IS NULL OR "
        "(duracion_minutos > (franjas - 1) * 30 AND duracion_minutos <= franjas * 30)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_reserva_duracion", "reserva", type_="check")
    op.drop_column("reserva", "duracion_minutos")
