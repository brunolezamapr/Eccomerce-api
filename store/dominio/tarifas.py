from abc import abstractmethod,ABC 

class EstrategiaEnvio(ABC):


    @abstractmethod
    def calcular_envio(self,cantidad_items: int) -> float:
        pass

class EnvioEstandar(EstrategiaEnvio):

    def calcular_envio(self, cantidad_items:int) -> float:
        if not cantidad_items >= 0:
            raise ValueError("La cantidad de items debe ser mayor a 0")
        return 80.0 + (10.0 * cantidad_items) 

class EnvioExpress(EstrategiaEnvio):

    def calcular_envio(self, cantidad_items:int) -> float: 

        if not cantidad_items >= 0:
                raise ValueError("La cantidad de items debe ser mayor o igual a 0")

        return 180.0 + (20.0 * cantidad_items) 

class RecogerEnTienda(EstrategiaEnvio):

    def calcular_envio(self, cantidad_items:int) -> float:

        if not cantidad_items >= 0:
            raise ValueError("La cantidad de items debe ser mayor a 0")
        return 0.0


class ComponenteCotizacion(ABC): 

    @abstractmethod
    def calcular_total(self) -> float:
        pass

    @abstractmethod
    def obtener_desglose(self) -> list[str]:
        pass


class CotizacionBase(ComponenteCotizacion): 

    def __init__(self,subtotal_bruto:float,cantidad_items:int,estrategia_envio:EstrategiaEnvio):
        self.subtotal_bruto = subtotal_bruto 
        self.cantidad_items = cantidad_items
        self.estrategia_envio = estrategia_envio
        self.costo_envio = estrategia_envio.calcular_envio(cantidad_items)


    def calcular_total(self) -> float:
        return self.subtotal_bruto + self.costo_envio

    
    def obtener_desglose(self) -> list[str]:
        return [
        f"Subtotal bruto: ${self.subtotal_bruto:.2f}",
        f"Envío: +${self.costo_envio:.2f}",
        ]


class DecoradorCotizacion(ComponenteCotizacion):

    def __init__(self,componente:ComponenteCotizacion):
        self._componente = componente

    def calcular_total(self):
        return self._componente.calcular_total()

    def obtener_desglose(self):
        return self._componente.obtener_desglose()

    

class CuponDecorador(DecoradorCotizacion): 

    def __init__(self, componente,porcentaje:float):
        super().__init__(componente)
        self.porcentaje = porcentaje

    def calcular_total(self):
        total = super().calcular_total()
        descuento = total * (self.porcentaje / 100) 
        return round(total - descuento,2)

    def obtener_desglose(self): 
        lineas = super().obtener_desglose()
        descuento = super().calcular_total() * (self.porcentaje / 100)
        lineas.append(f"Descuento cupón ({self.porcentaje}%): -${descuento:.2f}")
        return lineas

class EnvioGratisDecorador(DecoradorCotizacion): 

    def __init__(self, componente,subtotal_bruto:float,costo_envio:float,umbral_minimo:float = 1000.0):
        super().__init__(componente)
        self.subtotal_bruto = subtotal_bruto
        self.costo_envio = costo_envio
        self.umbral_minimo = umbral_minimo

    @property
    def aplicar_envio_gratis(self) -> bool:
        return self.subtotal_bruto >= self.umbral_minimo and self.costo_envio > 0

    def calcular_total(self):
        total = super().calcular_total()  
        if self.aplicar_envio_gratis:
            return round(total - self.costo_envio,2)
        return round(total,2)

    def obtener_desglose(self):
        lineas =  super().obtener_desglose()
        if self.aplicar_envio_gratis:
            lineas.append(f"Envio gratis aplicado: -{self.costo_envio:.2f}")
        return lineas


class ImpuestoDecorador(DecoradorCotizacion):

    def __init__(self, componente,tasa_iva:float = 0.16):
        super().__init__(componente)
        self.tasa_iva = tasa_iva

    def calcular_total(self):
        base =  super().calcular_total() 
        impuesto = base * self.tasa_iva 
        return round(base + impuesto,2)

    def obtener_desglose(self):
        lineas = super().obtener_desglose()
        base = super().calcular_total()

        impuesto = base * self.tasa_iva
        lineas.append(f"IVA ({self.tasa_iva * 100:.0f}%): +${impuesto:.2f}")
        return lineas

       