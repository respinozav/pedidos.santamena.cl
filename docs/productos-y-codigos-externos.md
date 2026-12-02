# Lógica de Productos, Porcentajes y Códigos Externos

Este documento resume el modelo de datos y las reglas de negocio para productos, categorías, porcentajes y códigos externos en `bdsantamena`, así como el proceso de carga idempotente desde CSV.

## 1. Modelo de datos (`bdsantamena`)

Definido en `backend/app/models/entities.py`:

- **`bdsantamena.categorias`**:
  - Catálogo de categorías (`TABACOS`, `ABARROTES`, etc.).
  - Campos clave: `id` (UUID), `nombre` (único), `usa_porcentaje_cliente`, `porcentaje`, `activo`, `eliminado_at`.
- **`bdsantamena.porcentajes`**:
  - Catálogo de tramos/porcentajes de descuento o margen (`0.00`, `2.00`, `3.00`, `3.50`).
  - Campos clave: `id` (UUID), `valor` (`Numeric(5, 2)`, único), `nombre`, `activo`, `eliminado_at`.
- **`bdsantamena.productos`**:
  - Representa cada producto único del catálogo.
  - Campos clave: `id` (UUID), `categoria_id` (FK a `categorias.id`), `codigointerno` (`String(50)`, único, formato secuencial `INT-0001`, `INT-0002`, ...), `nombre` (`String(180)`), `precio` (`Numeric(12, 2)`), `cantidad` (`Numeric(12, 2)`, default `0`), `afecto` (`Boolean`, default `true`), `activo` (`Boolean`, default `true`), `eliminado_at`.
- **`bdsantamena.codigo_externo`**:
  - Tabla puente que vincula un producto con un código externo del proveedor/sistema externo y un tramo de porcentaje.
  - Campos clave: `id` (UUID), `codigo_externo` (`Integer`), `producto_id` (FK a `productos.id`), `porcentaje_id` (FK a `porcentajes.id`), `activo` (`Boolean`, default `true`), `eliminado_at`.

## 2. Reglas de negocio de identidad y agrupación

1. **Unicidad de producto por `(nombre, categoria_id, precio)`**:
   - Un mismo producto físico puede aparecer múltiples veces en el archivo de origen con distintos `CODIGO EXTERNO` y distintos `PORCENTAJE` (por ejemplo, en `TABACOS`, los tramos `0.02`, `0.03` y `0.035` corresponden al mismo producto base). Todos esos tramos se consolidan bajo un **único `producto_id`**.
   - Si dos entradas tienen el mismo `nombre` y `categoria_id` pero **distinto `precio`** (por ejemplo, `PILAS DURACELL DISPLAY` con precios `8682.24`, `4342.31` y `4287.57`), se mantienen como **productos separados** (cada uno con su propio `id` y `codigointerno`).
2. **Códigos internos (`codigointerno`)**:
   - Son únicos y autogenerados secuencialmente (`INT-0001`, `INT-0002`, ...), continuando desde el máximo número existente en `bdsantamena.productos`.
3. **Códigos externos (`bdsantamena.codigo_externo`)**:
   - Un mismo `producto_id` puede tener múltiples registros en `codigo_externo` (uno por cada tramo de porcentaje, e.g. `2.00%`, `3.00%`, `3.50%`).
   - Un mismo número de `codigo_externo` puede repetirse entre distintos productos (por ejemplo, distintos sabores de `BLUNT` comparten `407` con `porcentaje = 0.00`).
   - La clave de unicidad lógica para evitar duplicados al importar es la tupla **`(codigo_externo, producto_id, porcentaje_id)`**.
4. **Normalización de porcentajes del CSV**:
   - En el CSV (`backend/scripts/prducto.csv`), la columna `PORCENTAJE` viene expresada como fracción decimal (`0.0`, `0.02`, `0.03`, `0.035`).
   - En BD (`bdsantamena.porcentajes.valor`), se almacena multiplicado por `100` con 2 decimales (`0.00`, `2.00`, `3.00`, `3.50`).

## 3. Carga idempotente desde CSV

El script `backend/scripts/import_productos_csv.py` implementa la importación de `backend/scripts/prducto.csv` dentro de **una sola transacción (`BEGIN / COMMIT`)**:

1. **Solo lectura de catálogos**: Consulta `bdsantamena.categorias` y `bdsantamena.porcentajes` (`eliminado_at IS NULL AND activo = true`). No inserta en catálogos; si falta alguna categoría o porcentaje del CSV, lanza excepción y aborta antes de escribir.
2. **Limpieza y deduplicación**:
   - Lee el CSV en `utf-8-sig`.
   - Limpia `Producto` (`.strip()`) y `CATEGORIA` (`.strip().upper()`).
   - Deduplica filas exactas en `(CODIGO EXTERNO, Producto, CATEGORIA, PRECIO, PORCENTAJE)`.
3. **Poblado de `productos`**:
   - Agrupa por `(nombre, categoria_id, precio)`. Reutiliza el `id` si ya existe; si no, inserta con `uuid4()`, siguiente `INT-XXXX`, `cantidad = 0`, `afecto = true`, `activo = true`.
4. **Poblado de `codigo_externo`**:
   - Inserta `(id=uuid4(), codigo_externo, producto_id, porcentaje_id, activo=true)` únicamente si la combinación `(codigo_externo, producto_id, porcentaje_id)` no existe todavía.

### Ejecución

```bash
.venv\Scripts\python.exe backend/scripts/import_productos_csv.py
```

El script es seguro para re-ejecutarse múltiples veces: en corridas posteriores reutiliza los productos existentes y omite los códigos externos ya registrados.
