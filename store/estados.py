
class GestorEstadoOrden:

    TRANSICIONES_VALIDAS =  {
        "PENDIENTE": {"PAGADA","CANCELADA"},
        "PAGADA": {"ENVIADA","CANCELADA","REEMBOLSADA"},
        "ENVIADA": {"ENTREGADA"},
        "ENTREGADA": set(),
        "CANCELADA": set(),
        "REEMBOLSADA": set(), 
    }

    @staticmethod
    def validar_transicion(estado_actual:str,nuevo_estado:str) -> None:
        if nuevo_estado not in GestorEstadoOrden.TRANSICIONES_VALIDAS.get(estado_actual,set()):
            raise ValueError("No se puede pasar de estado actual a nuevo_estado")

