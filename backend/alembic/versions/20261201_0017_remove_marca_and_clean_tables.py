"""Elimina tabla marcas, restaura relacion directa categoria_id en productos y limpia pedidos, productos y codigo_externo."""

import sqlalchemy as sa
from alembic import op

from app.core.config import get_settings


revision = "20261201_0017"
down_revision = "20261124_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    schema = get_settings().database_schema
    bind = op.get_bind()
    table_prefix = f'"{schema}".' if schema else ""

    # 1. Limpiar tablas dependientes y solicitadas: creditos, detalle_pedidos, pedidos, codigo_externo, inventario_stock, productos
    for table_name in ("creditos", "detalle_pedidos", "pedidos", "codigo_externo", "inventario_stock", "productos"):
        exists = bind.execute(
            sa.text(
                "SELECT 1 FROM information_schema.tables WHERE table_schema = :schema AND table_name = :table"
            ),
            {"schema": schema or "public", "table": table_name},
        ).scalar()
        if exists:
            bind.execute(sa.text(f"DELETE FROM {table_prefix}{table_name}"))

    # 2. Restaurar categoria_id en productos
    op.add_column(
        "productos",
        sa.Column("categoria_id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=False),
        schema=schema,
    )
    op.create_foreign_key(
        "productos_categoria_id_fkey",
        "productos",
        "categorias",
        ["categoria_id"],
        ["id"],
        source_schema=schema,
        referent_schema=schema,
    )
    op.create_index("ix_productos_categoria_id", "productos", ["categoria_id"], schema=schema)

    # 3. Eliminar marca_id de productos (independiente del nombre de constraint/indice)
    op.drop_index("ix_productos_marca_id", table_name="productos", schema=schema, if_exists=True)
    bind.execute(sa.text(f"ALTER TABLE {table_prefix}productos DROP CONSTRAINT IF EXISTS fk_productos_marca_id_marcas"))
    bind.execute(sa.text(f"ALTER TABLE {table_prefix}productos DROP CONSTRAINT IF EXISTS productos_marca_id_fkey"))
    op.drop_column("productos", "marca_id", schema=schema)

    # 4. Eliminar tabla marcas
    op.drop_index("ix_marcas_nombre_categoria", table_name="marcas", schema=schema, if_exists=True)
    op.drop_index("ix_marcas_categoria_id", table_name="marcas", schema=schema, if_exists=True)
    op.drop_index("ix_marcas_nombre", table_name="marcas", schema=schema, if_exists=True)
    bind.execute(sa.text(f"DROP TABLE IF EXISTS {table_prefix}marcas CASCADE"))


def downgrade() -> None:
    schema = get_settings().database_schema
    op.create_table(
        "marcas",
        sa.Column("id", sa.dialects.postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("categoria_id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("nombre", sa.String(120), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("eliminado_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.Column("created_by", sa.dialects.postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", sa.dialects.postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["categoria_id"], [f"{schema}.categorias.id"] if schema else ["categorias.id"]),
        schema=schema,
    )
    op.create_index("ix_marcas_nombre_categoria", "marcas", ["nombre", "categoria_id"], schema=schema)
    op.add_column("productos", sa.Column("marca_id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=True), schema=schema)
    op.create_foreign_key("productos_marca_id_fkey", "productos", "marcas", ["marca_id"], ["id"], source_schema=schema, referent_schema=schema)
    op.create_index("ix_productos_marca_id", "productos", ["marca_id"], schema=schema)
    op.drop_index("ix_productos_categoria_id", table_name="productos", schema=schema, if_exists=True)
    op.drop_constraint("productos_categoria_id_fkey", "productos", schema=schema, type_="foreignkey")
    op.drop_column("productos", "categoria_id", schema=schema)
