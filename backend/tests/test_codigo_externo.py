import unittest
import uuid
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.controllers.routes import create_external_code, update_external_code
from app.core.database import Base
from app.models.entities import Categoria, CodigoExterno, Porcentaje, Producto
from app.schemas.dto import ExternalCodeInput, ExternalCodeOutput


class TestCodigoExterno(unittest.TestCase):
    def test_codigo_externo_model(self) -> None:
        uid = uuid.uuid4()
        prod_id = uuid.uuid4()
        pct_id = uuid.uuid4()
        entity = CodigoExterno(
            id=uid,
            codigo_externo=1001,
            producto_id=prod_id,
            porcentaje_id=pct_id,
            activo=True,
        )
        self.assertEqual(entity.id, uid)
        self.assertEqual(entity.codigo_externo, 1001)
        self.assertEqual(entity.producto_id, prod_id)
        self.assertEqual(entity.porcentaje_id, pct_id)
        self.assertTrue(entity.activo)

    def test_external_code_input_standard(self) -> None:
        prod_id = uuid.uuid4()
        pct_id = uuid.uuid4()
        payload = ExternalCodeInput(
            codigo_externo=2002,
            producto_id=prod_id,
            porcentaje_id=pct_id,
            activo=True,
        )
        self.assertEqual(payload.codigo_externo, 2002)
        self.assertEqual(payload.producto_id, prod_id)
        self.assertEqual(payload.porcentaje_id, pct_id)

    def test_external_code_input_aliases(self) -> None:
        prod_id = uuid.uuid4()
        pct_id = uuid.uuid4()
        payload = ExternalCodeInput.model_validate(
            {
                "codoexterno": 3003,
                "idproducto": prod_id,
                "idporcentaje": pct_id,
                "activo": False,
            }
        )
        self.assertEqual(payload.codigo_externo, 3003)
        self.assertEqual(payload.producto_id, prod_id)
        self.assertEqual(payload.porcentaje_id, pct_id)
        self.assertFalse(payload.activo)

    def test_external_code_output(self) -> None:
        uid = uuid.uuid4()
        prod_id = uuid.uuid4()
        pct_id = uuid.uuid4()
        output = ExternalCodeOutput(
            id=uid,
            codigo_externo=4004,
            producto_id=prod_id,
            porcentaje_id=pct_id,
            activo=True,
        )
        self.assertEqual(output.id, uid)
        self.assertEqual(output.codigo_externo, 4004)


class TestCodigoExternoValidations(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        session_factory = sessionmaker(bind=self.engine)
        self.db: Session = session_factory()

        self.categoria = Categoria(id=uuid.uuid4(), nombre="TABACOS", activo=True)
        self.pct_2 = Porcentaje(id=uuid.uuid4(), valor=Decimal("2.00"), nombre="2%", activo=True)
        self.pct_3 = Porcentaje(id=uuid.uuid4(), valor=Decimal("3.00"), nombre="3%", activo=True)
        self.prod_a = Producto(
            id=uuid.uuid4(),
            categoria_id=self.categoria.id,
            codigointerno="INT-0001",
            nombre="KENT 8",
            precio=Decimal("54635.00"),
            cantidad=Decimal("0.00"),
            activo=True,
        )
        self.prod_b = Producto(
            id=uuid.uuid4(),
            categoria_id=self.categoria.id,
            codigointerno="INT-0002",
            nombre="KENT 4",
            precio=Decimal("54635.00"),
            cantidad=Decimal("0.00"),
            activo=True,
        )
        self.db.add_all([self.categoria, self.pct_2, self.pct_3, self.prod_a, self.prod_b])
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_create_external_code_success_and_different_percentage_allowed(self) -> None:
        created_2 = create_external_code(
            ExternalCodeInput(
                codigo_externo=703,
                producto_id=self.prod_a.id,
                porcentaje_id=self.pct_2.id,
                activo=True,
            ),
            self.db,
            None,
        )
        created_3 = create_external_code(
            ExternalCodeInput(
                codigo_externo=3,
                producto_id=self.prod_a.id,
                porcentaje_id=self.pct_3.id,
                activo=True,
            ),
            self.db,
            None,
        )
        self.assertEqual(created_2.codigo_externo, 703)
        self.assertEqual(created_3.codigo_externo, 3)

    def test_create_external_code_rejects_duplicate_codigo_externo(self) -> None:
        create_external_code(
            ExternalCodeInput(
                codigo_externo=703,
                producto_id=self.prod_a.id,
                porcentaje_id=self.pct_2.id,
                activo=True,
            ),
            self.db,
            None,
        )

        with self.assertRaises(HTTPException) as ctx:
            create_external_code(
                ExternalCodeInput(
                    codigo_externo=703,
                    producto_id=self.prod_b.id,
                    porcentaje_id=self.pct_3.id,
                    activo=True,
                ),
                self.db,
                None,
            )
        self.assertEqual(ctx.exception.status_code, status.HTTP_409_CONFLICT)
        self.assertIn("ya está registrado", ctx.exception.detail)

    def test_create_external_code_rejects_duplicate_producto_porcentaje(self) -> None:
        create_external_code(
            ExternalCodeInput(
                codigo_externo=703,
                producto_id=self.prod_a.id,
                porcentaje_id=self.pct_2.id,
                activo=True,
            ),
            self.db,
            None,
        )

        with self.assertRaises(HTTPException) as ctx:
            create_external_code(
                ExternalCodeInput(
                    codigo_externo=999,
                    producto_id=self.prod_a.id,
                    porcentaje_id=self.pct_2.id,
                    activo=True,
                ),
                self.db,
                None,
            )
        self.assertEqual(ctx.exception.status_code, status.HTTP_409_CONFLICT)
        self.assertIn("producto y porcentaje", ctx.exception.detail)

    def test_update_external_code_rejects_duplicates_and_allows_self(self) -> None:
        first = create_external_code(
            ExternalCodeInput(
                codigo_externo=703,
                producto_id=self.prod_a.id,
                porcentaje_id=self.pct_2.id,
                activo=True,
            ),
            self.db,
            None,
        )
        second = create_external_code(
            ExternalCodeInput(
                codigo_externo=704,
                producto_id=self.prod_b.id,
                porcentaje_id=self.pct_2.id,
                activo=True,
            ),
            self.db,
            None,
        )

        # Updating second with first's codigo_externo -> 409
        with self.assertRaises(HTTPException) as ctx_code:
            update_external_code(
                second.id,
                ExternalCodeInput(
                    codigo_externo=703,
                    producto_id=self.prod_b.id,
                    porcentaje_id=self.pct_2.id,
                    activo=True,
                ),
                self.db,
                None,
            )
        self.assertEqual(ctx_code.exception.status_code, status.HTTP_409_CONFLICT)

        # Updating second with first's (producto_id, porcentaje_id) -> 409
        with self.assertRaises(HTTPException) as ctx_pair:
            update_external_code(
                second.id,
                ExternalCodeInput(
                    codigo_externo=704,
                    producto_id=self.prod_a.id,
                    porcentaje_id=self.pct_2.id,
                    activo=True,
                ),
                self.db,
                None,
            )
        self.assertEqual(ctx_pair.exception.status_code, status.HTTP_409_CONFLICT)

        # Updating second keeping its own code and changing active flag -> ok
        updated = update_external_code(
            second.id,
            ExternalCodeInput(
                codigo_externo=704,
                producto_id=self.prod_b.id,
                porcentaje_id=self.pct_2.id,
                activo=False,
            ),
            self.db,
            None,
        )
        self.assertFalse(updated.activo)


if __name__ == "__main__":
    unittest.main()
