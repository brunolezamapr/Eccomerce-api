"""
tests/test_tarifas.py - Pruebas unitarias puras para el motor de tarifas (Strategy + Decorator).
No depende de FastAPI ni de la base de datos.
"""

import pytest

from store.dominio.tarifas import (
    CotizacionBase,
    CuponDecorador,
    EnvioEstandar,
    EnvioExpress,
    EnvioGratisDecorador,
    ImpuestoDecorador,
    RecogerEnTienda,
)


def test_estrategias_envio_calculo_y_validacion():
    assert EnvioEstandar().calcular_envio(2) == 100.0   # 80 + (10 * 2)
    assert EnvioExpress().calcular_envio(2) == 220.0    # 180 + (20 * 2)
    assert RecogerEnTienda().calcular_envio(5) == 0.0

    with pytest.raises(ValueError):
        EnvioEstandar().calcular_envio(-1)
    with pytest.raises(ValueError):
        EnvioExpress().calcular_envio(-1)
    with pytest.raises(ValueError):
        RecogerEnTienda().calcular_envio(-1)


def test_cadena_completa_con_envio_gratis_cupon_e_iva():
    subtotal = 1200.0
    cantidad = 2
    estrategia = EnvioExpress()  # 220.0

    # Base: 1200 + 220 = 1420.0
    cotizacion = CotizacionBase(subtotal, cantidad, estrategia)
    # Envío gratis (1200 >= 1000): 1420 - 220 = 1200.0
    cotizacion = EnvioGratisDecorador(
        cotizacion,
        subtotal_bruto=subtotal,
        costo_envio=cotizacion.costo_envio,
        umbral_minimo=1000.0,
    )
    # Cupón 10%: 1200 - 120 = 1080.0
    cotizacion = CuponDecorador(cotizacion, porcentaje=10.0)
    # IVA 16%: 1080 + 172.80 = 1252.80
    cotizacion = ImpuestoDecorador(cotizacion, tasa_iva=0.16)

    assert cotizacion.calcular_total() == 1252.80

    desglose = cotizacion.obtener_desglose()
    assert len(desglose) == 5
    assert any("Envio gratis aplicado" in linea for linea in desglose)
    assert any("Descuento cupón (10.0%)" in linea for linea in desglose)
    assert any("IVA (16%)" in linea for linea in desglose)


def test_envio_gratis_no_aplica_debajo_del_umbral():
    subtotal = 500.0
    cantidad = 1
    estrategia = EnvioEstandar()  # 90.0

    # Base: 500 + 90 = 590.0 (no alcanza el umbral de 1000)
    cotizacion = CotizacionBase(subtotal, cantidad, estrategia)
    cotizacion = EnvioGratisDecorador(
        cotizacion,
        subtotal_bruto=subtotal,
        costo_envio=cotizacion.costo_envio,
        umbral_minimo=1000.0,
    )

    assert cotizacion.calcular_total() == 590.0
    desglose = cotizacion.obtener_desglose()
    assert len(desglose) == 2
    assert not any("Envio gratis aplicado" in linea for linea in desglose)


def test_recoger_en_tienda_con_iva_sin_cupon():
    # Base: 1000 + 0 = 1000.0 -> IVA 16% = 1160.0
    cotizacion = CotizacionBase(1000.0, 3, RecogerEnTienda())
    cotizacion = ImpuestoDecorador(cotizacion, tasa_iva=0.16)

    assert cotizacion.calcular_total() == 1160.0
    assert len(cotizacion.obtener_desglose()) == 3