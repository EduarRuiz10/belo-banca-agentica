from dataclasses import dataclass
from decimal import Decimal


@dataclass
class ResultadoPolitica:
    veredicto: str  # "auto" | "aprobar" | "bloquear"
    regla_activada: str
    razon: str


class PolicyEngine:
    """El LLM propone; este motor determinístico decide si se ejecuta, se pausa o se bloquea."""

    def __init__(self, politicas: dict, saldos: dict, destinatarios_conocidos: list[str]):
        self.politicas = politicas
        self.saldos = saldos
        self.destinatarios_conocidos = [d.lower().strip() for d in destinatarios_conocidos]

    def evaluar(self, actividad: str, monto: Decimal, moneda: str, destino: str) -> ResultadoPolitica:
        if actividad not in self.politicas:
            return ResultadoPolitica(
                veredicto="bloquear",
                regla_activada="ACTIVIDAD_INVALIDA",
                razon=f"La actividad '{actividad}' no está configurada en la política del usuario.",
            )

        regla = self.politicas[actividad]
        if not regla["habilitada"]:
            return ResultadoPolitica(
                veredicto="bloquear",
                regla_activada="ACTIVIDAD_DESHABILITADA",
                razon=f"El usuario deshabilitó explícitamente la actividad '{regla['nombre']}'.",
            )

        saldo_disponible = (
            Decimal(str(self.saldos["USDT"]))
            if moneda == "USDT"
            else Decimal(str(self.saldos["COLt_disponible"]))
        )
        if monto <= Decimal("0"):
            return ResultadoPolitica(
                veredicto="bloquear",
                regla_activada="MONTO_INVALIDO",
                razon="El monto propuesto debe ser mayor a cero.",
            )
        if monto > saldo_disponible:
            return ResultadoPolitica(
                veredicto="bloquear",
                regla_activada="SALDO_INSUFICIENTE",
                razon=f"Saldo insuficiente ({saldo_disponible} {moneda} disponibles frente a {monto} {moneda} solicitados).",
            )

        limite_max = Decimal(str(regla["limite_maximo"]))
        if monto > limite_max:
            return ResultadoPolitica(
                veredicto="bloquear",
                regla_activada="LIMITE_MAXIMO_EXCEDIDO",
                razon=(
                    f"El monto ({monto} {moneda}) supera el límite máximo permitido de "
                    f"{limite_max} {moneda} para '{regla['nombre']}'."
                ),
            )

        if self.politicas.get("aprobar_cada_transaccion", True):
            return ResultadoPolitica(
                veredicto="aprobar",
                regla_activada="AUTORIZACION_OBLIGATORIA_ACTIVADA",
                razon="El usuario activó la regla de autorizar manualmente cada movimiento antes de ejecutarlo.",
            )

        if actividad == "gastos_fijos" and destino.lower().strip() not in self.destinatarios_conocidos:
            return ResultadoPolitica(
                veredicto="aprobar",
                regla_activada="DESTINATARIO_NUEVO",
                razon=f"'{destino}' es un destinatario nuevo. Requiere autorización humana la primera vez.",
            )

        umbral_auto = Decimal(str(regla["umbral_auto"]))
        if monto > umbral_auto:
            return ResultadoPolitica(
                veredicto="aprobar",
                regla_activada="UMBRAL_AUTO_SUPERADO",
                razon=(
                    f"El monto ({monto} {moneda}) supera el umbral automático de {umbral_auto} {moneda}, "
                    f"aunque está dentro del límite máximo ({limite_max} {moneda})."
                ),
            )

        return ResultadoPolitica(
            veredicto="auto",
            regla_activada="DENTRO_DE_UMBRAL_AUTO",
            razon=f"Operación dentro del límite automático ({umbral_auto} {moneda}) y reglas aprobadas.",
        )
