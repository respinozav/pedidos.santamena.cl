from __future__ import annotations

import csv
import os
import re
import uuid
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import psycopg

SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
REPO_ROOT = BACKEND_DIR.parent
CSV_PATH = SCRIPT_DIR / "prducto.csv"

INT_CODE_RE = re.compile(r"^INT-(\d+)$")


def _load_env() -> dict[str, str]:
    """Load environment variables from backend/.env or repo-root .env, with os.environ taking precedence."""
    env_values: dict[str, str] = {}
    for env_path in (REPO_ROOT / ".env", BACKEND_DIR / ".env"):
        if not env_path.is_file():
            continue
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            env_values[key.strip()] = value.strip()

    for key, value in os.environ.items():
        env_values[key] = value
    return env_values


def _get_db_connection_params(env: dict[str, str]) -> dict[str, object]:
    host = env.get("DATABASE_HOST") or env.get("AWS_HOST_BD") or "localhost"
    port = int(env.get("DATABASE_PORT") or 5432)
    dbname = env.get("DATABASE_NAME") or "santamena"
    user = env.get("DATABASE_USER") or env.get("AWS_USER_BD") or "postgres"
    password = env.get("DATABASE_PASSWORD") or env.get("AWS_PASSWORD_BD") or ""
    sslmode = env.get("DATABASE_SSLMODE") or ("require" if host not in {"localhost", "127.0.0.1"} else "prefer")
    return {
        "host": host,
        "port": port,
        "dbname": dbname,
        "user": user,
        "password": password,
        "sslmode": sslmode,
    }


def _read_csv_rows(csv_path: Path) -> list[tuple[int, str, str, Decimal, Decimal]]:
    if not csv_path.is_file():
        raise FileNotFoundError(f"No se encontró el archivo CSV en: {csv_path}")

    deduped_rows: list[tuple[int, str, str, Decimal, Decimal]] = []
    seen: set[tuple[int, str, str, Decimal, Decimal]] = set()

    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required_columns = {"CODIGO EXTERNO", "Producto", "CATEGORIA", "PRECIO", "PORCENTAJE"}
        if not reader.fieldnames or not required_columns.issubset(set(reader.fieldnames)):
            raise ValueError(
                f"El CSV no tiene las columnas requeridas {sorted(required_columns)}. "
                f"Columnas encontradas: {reader.fieldnames}"
            )

        for line_num, raw_row in enumerate(reader, start=2):
            codigo_externo_str = (raw_row["CODIGO EXTERNO"] or "").strip()
            producto = (raw_row["Producto"] or "").strip()
            categoria = (raw_row["CATEGORIA"] or "").strip().upper()
            precio_str = (raw_row["PRECIO"] or "").strip()
            porcentaje_str = (raw_row["PORCENTAJE"] or "").strip()

            if not (codigo_externo_str and producto and categoria and precio_str and porcentaje_str):
                raise ValueError(f"Fila {line_num} del CSV tiene campos vacíos: {raw_row}")

            codigo_externo = int(codigo_externo_str)
            precio = Decimal(precio_str).quantize(Decimal("0.00"), rounding=ROUND_HALF_UP)
            porcentaje = (Decimal(porcentaje_str) * Decimal("100")).quantize(
                Decimal("0.00"), rounding=ROUND_HALF_UP
            )

            key = (codigo_externo, producto, categoria, precio, porcentaje)
            if key not in seen:
                seen.add(key)
                deduped_rows.append(key)

    return deduped_rows


def _next_codigo_interno_start(conn: psycopg.Connection) -> int:
    rows = conn.execute("SELECT codigointerno FROM bdsantamena.productos").fetchall()
    max_num = 0
    for (codigo,) in rows:
        if not codigo:
            continue
        match = INT_CODE_RE.match(codigo.strip())
        if match:
            max_num = max(max_num, int(match.group(1)))
    return max_num + 1


def import_productos(csv_path: Path = CSV_PATH) -> dict[str, int]:
    rows = _read_csv_rows(csv_path)
    env = _load_env()
    conn_params = _get_db_connection_params(env)

    inserted_productos = 0
    reused_productos = 0
    inserted_codigos = 0
    skipped_codigos = 0

    with psycopg.connect(**conn_params) as conn:
        with conn.transaction():
            # 1. Leer catálogos existentes (SOLO SELECT)
            categoria_rows = conn.execute(
                """
                SELECT id, UPPER(TRIM(nombre))
                FROM bdsantamena.categorias
                WHERE eliminado_at IS NULL AND activo = true
                """
            ).fetchall()
            categorias_map: dict[str, uuid.UUID] = {
                nombre: cat_id for cat_id, nombre in categoria_rows
            }

            porcentaje_rows = conn.execute(
                """
                SELECT id, valor
                FROM bdsantamena.porcentajes
                WHERE eliminado_at IS NULL AND activo = true
                """
            ).fetchall()
            porcentajes_map: dict[Decimal, uuid.UUID] = {
                Decimal(str(valor)).quantize(Decimal("0.00")): pct_id
                for pct_id, valor in porcentaje_rows
            }

            # Validar catálogos antes de insertar nada
            csv_categorias = {categoria for _, _, categoria, _, _ in rows}
            missing_categorias = sorted(csv_categorias - set(categorias_map.keys()))
            if missing_categorias:
                raise ValueError(
                    f"Las siguientes categorías del CSV no existen activas en bdsantamena.categorias: "
                    f"{missing_categorias}"
                )

            csv_porcentajes = {porcentaje for _, _, _, _, porcentaje in rows}
            missing_porcentajes = sorted(csv_porcentajes - set(porcentajes_map.keys()))
            if missing_porcentajes:
                raise ValueError(
                    f"Los siguientes porcentajes del CSV no existen activos en bdsantamena.porcentajes: "
                    f"{[str(p) for p in missing_porcentajes]}"
                )

            # 2. Poblar bdsantamena.productos
            existing_productos_rows = conn.execute(
                """
                SELECT id, nombre, categoria_id, precio
                FROM bdsantamena.productos
                """
            ).fetchall()
            productos_map: dict[tuple[str, uuid.UUID, Decimal], uuid.UUID] = {
                (nombre, cat_id, Decimal(str(precio)).quantize(Decimal("0.00"))): prod_id
                for prod_id, nombre, cat_id, precio in existing_productos_rows
            }

            next_num = _next_codigo_interno_start(conn)

            unique_products: list[tuple[str, uuid.UUID, Decimal]] = []
            seen_products: set[tuple[str, uuid.UUID, Decimal]] = set()
            for _, producto, categoria, precio, _ in rows:
                prod_key = (producto, categorias_map[categoria], precio)
                if prod_key not in seen_products:
                    seen_products.add(prod_key)
                    unique_products.append(prod_key)

            for nombre, categoria_id, precio in unique_products:
                prod_key = (nombre, categoria_id, precio)
                if prod_key in productos_map:
                    reused_productos += 1
                    continue

                producto_id = uuid.uuid4()
                codigointerno = f"INT-{next_num:04d}"
                next_num += 1

                conn.execute(
                    """
                    INSERT INTO bdsantamena.productos (
                        id,
                        categoria_id,
                        codigointerno,
                        nombre,
                        precio,
                        cantidad,
                        afecto,
                        activo
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        producto_id,
                        categoria_id,
                        codigointerno,
                        nombre,
                        precio,
                        Decimal("0.00"),
                        True,
                        True,
                    ),
                )
                productos_map[prod_key] = producto_id
                inserted_productos += 1

            # 3. Poblar bdsantamena.codigo_externo
            existing_codigos_rows = conn.execute(
                """
                SELECT codigo_externo, producto_id, porcentaje_id
                FROM bdsantamena.codigo_externo
                """
            ).fetchall()
            existing_codigos: set[tuple[int, uuid.UUID, uuid.UUID]] = {
                (int(cod_ext), prod_id, pct_id)
                for cod_ext, prod_id, pct_id in existing_codigos_rows
            }

            for codigo_externo, producto, categoria, precio, porcentaje in rows:
                producto_id = productos_map[(producto, categorias_map[categoria], precio)]
                porcentaje_id = porcentajes_map[porcentaje]
                cod_key = (codigo_externo, producto_id, porcentaje_id)

                if cod_key in existing_codigos:
                    skipped_codigos += 1
                    continue

                conn.execute(
                    """
                    INSERT INTO bdsantamena.codigo_externo (
                        id,
                        codigo_externo,
                        producto_id,
                        porcentaje_id,
                        activo
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        uuid.uuid4(),
                        codigo_externo,
                        producto_id,
                        porcentaje_id,
                        True,
                    ),
                )
                existing_codigos.add(cod_key)
                inserted_codigos += 1

            total_productos = conn.execute("SELECT COUNT(*) FROM bdsantamena.productos").fetchone()[0]
            total_codigos = conn.execute("SELECT COUNT(*) FROM bdsantamena.codigo_externo").fetchone()[0]

    return {
        "csv_deduplicated_rows": len(rows),
        "inserted_productos": inserted_productos,
        "reused_productos": reused_productos,
        "inserted_codigos": inserted_codigos,
        "skipped_codigos": skipped_codigos,
        "total_productos": total_productos,
        "total_codigos": total_codigos,
    }


def main() -> None:
    summary = import_productos()
    print("=== Importación completada ===")
    print(f"Filas deduplicadas leídas del CSV : {summary['csv_deduplicated_rows']}")
    print(f"Productos nuevos insertados       : {summary['inserted_productos']}")
    print(f"Productos existentes reutilizados : {summary['reused_productos']}")
    print(f"Códigos externos nuevos insertados: {summary['inserted_codigos']}")
    print(f"Códigos externos ya existentes    : {summary['skipped_codigos']}")
    print(f"Total final bdsantamena.productos : {summary['total_productos']}")
    print(f"Total final bdsantamena.codigo_externo: {summary['total_codigos']}")


if __name__ == "__main__":
    main()
