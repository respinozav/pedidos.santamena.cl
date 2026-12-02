import base64
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator



class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel):
    items: list[ORMModel]
    total: int


class CategoryInput(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    usa_porcentaje_cliente: bool = True
    porcentaje: Decimal = Field(default=0, ge=0, le=100, max_digits=5, decimal_places=2)
    activo: bool = True


class CategoryOutput(CategoryInput, ORMModel):
    id: UUID


class ProductInput(BaseModel):
    categoria_id: UUID
    codigointerno: str | None = Field(
        default=None,
        max_length=50,
        validation_alias=AliasChoices("codigointerno", "codigo"),
    )
    nombre: str = Field(min_length=2, max_length=180)
    precio: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    cantidad: Decimal = Field(max_digits=12, decimal_places=2)
    imagen_url: str | None = Field(default=None, max_length=7_000_000)
    afecto: bool = True
    activo: bool = True

    @field_validator("cantidad")
    @classmethod
    def validate_stock_half_unit(cls, value: Decimal) -> Decimal:
        if value % Decimal("0.5"):
            raise ValueError("El stock debe avanzar en incrementos de 0.5")
        return value

    @field_validator("nombre")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return value.strip()

    @field_validator("codigointerno")
    @classmethod
    def normalize_code(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else None

    @field_validator("imagen_url")
    @classmethod
    def validate_jpeg_base64(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            image = base64.b64decode(value, validate=True)
        except ValueError as error:
            raise ValueError("La imagen debe estar codificada en Base64") from error
        if not image.startswith(b"\xff\xd8\xff"):
            raise ValueError("La imagen debe ser un archivo JPG")
        if len(image) > 400 * 1024:
            raise ValueError("La imagen JPG no puede superar 400 KB")
        return value


class ProductImageOptimizeInput(BaseModel):
    imagen_url: str

    @field_validator("imagen_url")
    @classmethod
    def validate_jpeg_input(cls, value: str) -> str:
        try:
            image = base64.b64decode(value, validate=True)
        except ValueError as error:
            raise ValueError("La imagen debe estar codificada en Base64") from error
        if not image.startswith(b"\xff\xd8\xff"):
            raise ValueError("La imagen debe ser un archivo JPG")
        if len(image) > 10 * 1024 * 1024:
            raise ValueError("La imagen original no puede superar 10 MB")
        return value


class ProductImageOptimizeOutput(BaseModel):
    imagen_url: str
    original_bytes: int
    compressed_bytes: int
    reduced: bool


class ProductExternalCodeSummary(ORMModel):
    id: UUID
    codigo_externo: int
    porcentaje_id: UUID
    porcentaje_valor: Decimal | None = None
    porcentaje_nombre: str | None = None
    activo: bool = True


class ProductOutput(ProductInput, ORMModel):
    id: UUID
    codigointerno: str
    codigo: str | None = None
    categoria_id: UUID
    categoria: CategoryOutput | None = None
    precio_cliente: Decimal | None = None
    codigos_externos: list[ProductExternalCodeSummary] = Field(default_factory=list)

    @model_validator(mode="after")
    def sync_legacy_fields(self) -> "ProductOutput":
        if not self.codigo and self.codigointerno:
            self.codigo = self.codigointerno
        return self


class ProductPage(BaseModel):
    items: list[ProductOutput]
    total: int
    page: int
    page_size: int


class AddressInput(BaseModel):
    direccion: str = Field(min_length=3)
    comuna: str | None = Field(default=None, max_length=100)
    principal: bool = False
    activo: bool = True


class AddressOutput(AddressInput, ORMModel):
    id: UUID
    cliente_id: UUID


class PercentageInput(BaseModel):
    valor: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    nombre: str | None = Field(default=None, max_length=50)
    activo: bool = True

    @field_validator("nombre")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        return value.strip() if value else None


class PercentageOutput(PercentageInput, ORMModel):
    id: UUID


class ExternalCodeInput(BaseModel):
    codigo_externo: int = Field(gt=0, validation_alias=AliasChoices("codigo_externo", "codoexterno"))
    producto_id: UUID = Field(validation_alias=AliasChoices("producto_id", "idproducto"))
    porcentaje_id: UUID = Field(validation_alias=AliasChoices("porcentaje_id", "idporcentaje"))
    activo: bool = True


class ExternalCodeOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    codigo_externo: int
    producto_id: UUID
    porcentaje_id: UUID
    activo: bool
    producto: ProductOutput | None = None
    porcentaje: PercentageOutput | None = None


class CustomerInput(BaseModel):
    rut: str | None = Field(default=None, max_length=20)
    nombre: str | None = Field(default=None, max_length=180)
    celular: str | None = Field(default=None, max_length=30)
    correo: EmailStr | None = None
    porcentaje: Decimal = Field(default=0, ge=0, le=100, max_digits=5, decimal_places=2)
    porcentaje_id: UUID | None = None
    con_decimal: bool = False
    activo: bool = True

    @field_validator("rut", "nombre", "celular", mode="before")
    @classmethod
    def empty_values_to_none(cls, value: str | None) -> str | None:
        return value.strip() or None if isinstance(value, str) else value

    def model_post_init(self, __context: object) -> None:
        if not any((self.rut, self.nombre, self.celular)):
            raise ValueError("Debes indicar RUT, nombre o celular")


class CustomerOutput(CustomerInput, ORMModel):
    id: UUID
    porcentaje_id: UUID | None = None
    porcentaje_rel: PercentageOutput | None = None
    direcciones: list[AddressOutput] = []


class CustomerAccessRequest(BaseModel):
    identificador: str = Field(min_length=2, max_length=180)


class UserLogin(BaseModel):
    correo: EmailStr
    password: str = Field(min_length=8)


class RoleOutput(ORMModel):
    id: UUID
    nombre: str
    activo: bool


class UserInput(BaseModel):
    nombre: str = Field(min_length=2, max_length=150)
    correo: EmailStr
    rol_id: UUID
    porcentaje_id: UUID | None = None
    activo: bool = True


class UserCreate(UserInput):
    password: str = Field(min_length=8, max_length=128)


class UserUpdate(UserInput):
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserOutput(UserInput, ORMModel):
    id: UUID
    rol: RoleOutput
    porcentaje: PercentageOutput | None = None


class TokenOutput(BaseModel):
    access_token: str
    token_type: str = "bearer"


class OrderLineInput(BaseModel):
    producto_id: UUID
    cantidad: Decimal = Field(ge=Decimal("0.5"), max_digits=12, decimal_places=2)

    @field_validator("cantidad")
    @classmethod
    def validate_half_unit(cls, value: Decimal) -> Decimal:
        if value % Decimal("0.5"):
            raise ValueError("La cantidad debe avanzar en incrementos de 0.5")
        return value


class OrderCreate(BaseModel):
    direccion_id: UUID
    productos: list[OrderLineInput] = Field(min_length=1)


class OrderLineOutput(ORMModel):
    producto_id: UUID
    codigo_producto: str
    codigo_externo: int | None = None
    nombre_producto: str
    afecto: bool
    precio_unitario: Decimal
    cantidad: Decimal
    subtotal: Decimal


class OrderStateOutput(ORMModel):
    id: UUID
    nombre: str


class OrderCustomerOutput(ORMModel):
    id: UUID
    rut: str | None
    nombre: str | None
    celular: str | None


class OrderAddressOutput(ORMModel):
    id: UUID
    direccion: str
    comuna: str | None


class OrderOutput(ORMModel):
    id: UUID
    created_at: datetime
    cliente_id: UUID
    direccion_id: UUID
    estado_id: UUID
    estado: OrderStateOutput
    cliente: OrderCustomerOutput
    direccion: OrderAddressOutput
    subtotal: Decimal
    total: Decimal
    detalles: list[OrderLineOutput] = []
    tiene_credito: bool


class OrderStatusUpdate(BaseModel):
    estado_id: UUID
    pagado: bool | None = None
    dias_credito: int | None = Field(default=None, ge=1, le=365)


class OrderCreditCreate(BaseModel):
    dias_credito: int = Field(ge=1, le=365)


class CreditCustomerOutput(ORMModel):
    id: UUID
    rut: str | None
    nombre: str | None
    celular: str | None


class CreditOrderOutput(ORMModel):
    id: UUID
    total: Decimal


class CreditOutput(ORMModel):
    id: UUID
    cliente_id: UUID
    pedido_id: UUID
    dias_credito: int
    fecha_entrega: datetime
    fecha_vencimiento: datetime
    pagado: bool
    fecha_pago: datetime | None
    cliente: CreditCustomerOutput
    pedido: CreditOrderOutput


class CreditPaymentInput(BaseModel):
    fecha_pago: date
