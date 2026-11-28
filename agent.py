from decimal import Decimal
import uuid
from google import genai
from google.genai import types
from google.genai import errors as genai_errors
from belo_adapter import BeloAdapter
from policy_engine import PolicyEngine

# Modelos Gemini en orden de preferencia: si uno no está disponible para la cuenta, se prueba el siguiente.
MODELOS_GEMINI = ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash"]

SYSTEM_PROMPT = """
Eres un agente de Banca Agéntica construido sobre Belo y Twin Stablecoins (COLt en Arbitrum).
Tu usuario es un freelancer en Colombia que cobra en USDT y maneja gastos e impuestos en COLt.

REGLA DE ORO DE VERIFICACIÓN PASO A PASO:
Antes de proponer CUALQUIER movimiento de dinero, debes ejecutar obligatoriamente en orden:
1. Llamar a `paso_1_verificar_saldos_y_tasa` para conocer los saldos reales y la tasa USDT/COLt.
2. Llamar a `paso_2_verificar_reglas_usuario` para leer los límites máximos y umbrales de autorización configurados por el usuario.
3. Llamar a `paso_3_proponer_operacion` por cada acción financiera solicitada (conversión, impuestos, gastos_fijos o inversión).

NUNCA inventes tasas ni asumas que una operación se ejecutó si el motor de reglas devolvió `aprobar` o `bloquear`.
Al finalizar, redacta una explicación clara en español sencillo detallando:
- Qué verificaste en cada paso.
- Qué operaciones se ejecutaron automáticamente (`auto`), cuáles quedaron esperando autorización humana (`aprobar`) y cuáles fueron bloqueadas (`bloquear`) con la regla exacta.
- Si hubo propuestas de inversión en Morpho (`COLt Prime`), aclara explícitamente que las stablecoins COLt no dan rendimiento por sí mismas y que el rendimiento proviene de un protocolo externo de terceros (Morpho) con su propio riesgo.
"""


def ejecutar_agente(
    instruccion_usuario: str,
    api_key: str,
    estado_billetera: dict,
    politicas: dict,
    destinatarios_conocidos: list[str],
    cola_aprobaciones: list[dict],
    historial_auditoria: list[dict],
    modelo: str | None = None,
) -> tuple[str, list[dict]]:
    """Ejecuta el ciclo agéntico paso a paso y devuelve (explicacion_final, traza_pasos)."""
    adapter = BeloAdapter(estado_billetera)
    traza_pasos = []

    def paso_1_verificar_saldos_y_tasa() -> dict:
        """Paso 1 obligatorio: consulta saldos actuales en Arbitrum y tasa USDT/COLt en Belo."""
        saldos = adapter.consultar_saldos()
        tasa = adapter.obtener_tasa_usdt_colt()
        resultado = {"saldos": saldos, "tasa_belo": tasa}
        traza_pasos.append(
            {
                "paso": "Paso 1 · Verificación de Saldos y Tasa Belo",
                "estado": "COMPLETADO",
                "detalle": f"USDT: {saldos['saldos']['USDT']} | COLt: {saldos['saldos']['COLt_disponible']} | Tasa mid: {tasa['mid']} COLt/USDT ({tasa['fuente']})",
            }
        )
        return resultado

    def paso_2_verificar_reglas_usuario() -> dict:
        """Paso 2 obligatorio: lee los límites de dinero y reglas de autorización por actividad."""
        traza_pasos.append(
            {
                "paso": "Paso 2 · Auditoría de Límites y Reglas del Usuario",
                "estado": "COMPLETADO",
                "detalle": (
                    f"Autorización obligatoria en cada paso: {'SÍ' if politicas['aprobar_cada_transaccion'] else 'NO (según umbral)'}. "
                    f"Destinatarios autorizados: {', '.join(destinatarios_conocidos)}."
                ),
            }
        )
        return {"politicas": politicas, "destinatarios_conocidos": destinatarios_conocidos}

    def paso_3_proponer_operacion(
        actividad: str, monto: str, moneda: str, destino: str, explicacion_motivo: str
    ) -> dict:
        """
        Paso 3: Propone una operación financiera al motor de reglas determinístico.
        actividad: 'conversion' | 'impuestos' | 'gastos_fijos' | 'inversion'
        monto: string numérico decimal (ej. '250.00' o '1200000')
        moneda: 'USDT' (solo para conversion) o 'COLt' (para impuestos, gastos_fijos, inversion)
        destino: nombre del beneficiario o protocolo
        explicacion_motivo: por qué el agente propone este movimiento en lenguaje simple
        """
        monto_dec = Decimal(str(monto))
        engine = PolicyEngine(politicas, estado_billetera, destinatarios_conocidos)
        decision = engine.evaluar(actividad, monto_dec, moneda, destino)

        ticket_id = str(uuid.uuid4())[:8].upper()

        if decision.veredicto == "auto":
            ejecucion = adapter.ejecutar_operacion(actividad, monto_dec, moneda, destino)
            registro = {
                "id": ticket_id,
                "veredicto": "AUTO-EJECUTADA",
                "actividad": actividad,
                "monto": str(monto_dec),
                "moneda": moneda,
                "destino": destino,
                "regla": decision.regla_activada,
                "explicacion": f"{explicacion_motivo} | {ejecucion['detalle']} ({ejecucion['nota_transparencia']})",
            }
            historial_auditoria.insert(0, registro)
            traza_pasos.append(
                {
                    "paso": f"Paso 3 · Propuesta [{actividad.upper()}] -> VEREDICTO: AUTO",
                    "estado": "EJECUTADO",
                    "detalle": ejecucion["detalle"],
                }
            )
            return {"veredicto": "auto", "resultado": ejecucion}

        if decision.veredicto == "aprobar":
            solicitud = {
                "id": ticket_id,
                "actividad": actividad,
                "monto": str(monto_dec),
                "moneda": moneda,
                "destino": destino,
                "regla": decision.regla_activada,
                "razon_pausa": decision.razon,
                "explicacion_agente": explicacion_motivo,
            }
            cola_aprobaciones.append(solicitud)
            traza_pasos.append(
                {
                    "paso": f"Paso 3 · Propuesta [{actividad.upper()}] -> VEREDICTO: REQUIERE APROBACIÓN",
                    "estado": "PAUSADO",
                    "detalle": f"Ticket #{ticket_id}: {monto_dec} {moneda} -> {destino}. Motivo: {decision.razon}",
                }
            )
            return {
                "veredicto": "aprobar",
                "ticket_id": ticket_id,
                "mensaje": f"Operación PAUSADA esperando autorización humana: {decision.razon}",
            }

        registro_bloqueo = {
            "id": ticket_id,
            "veredicto": "BLOQUEADA",
            "actividad": actividad,
            "monto": str(monto_dec),
            "moneda": moneda,
            "destino": destino,
            "regla": decision.regla_activada,
            "explicacion": decision.razon,
        }
        historial_auditoria.insert(0, registro_bloqueo)
        traza_pasos.append(
            {
                "paso": f"Paso 3 · Propuesta [{actividad.upper()}] -> VEREDICTO: BLOQUEADA",
                "estado": "BLOQUEADO",
                "detalle": f"Frenada por regla {decision.regla_activada}: {decision.razon}",
            }
        )
        return {
            "veredicto": "bloquear",
            "regla": decision.regla_activada,
            "mensaje": f"Operación BLOQUEADA por política del usuario: {decision.razon}",
        }

    if not api_key:
        return (
            "⚠️ Ingresa tu **GEMINI_API_KEY** en el panel lateral para activar el razonamiento de Gemini.",
            traza_pasos,
        )

    client = genai.Client(api_key=api_key)
    herramientas = {
        "paso_1_verificar_saldos_y_tasa": paso_1_verificar_saldos_y_tasa,
        "paso_2_verificar_reglas_usuario": paso_2_verificar_reglas_usuario,
        "paso_3_proponer_operacion": paso_3_proponer_operacion,
    }

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=list(herramientas.values()),
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        temperature=0.1,
    )

    mensajes = [types.Content(role="user", parts=[types.Part.from_text(text=instruccion_usuario)])]

    candidatos = [modelo.strip()] if modelo and modelo.strip() else []
    candidatos += [m for m in MODELOS_GEMINI if m not in candidatos]
    modelo_activo = None

    def generar(contenidos):
        nonlocal modelo_activo
        if modelo_activo:
            return client.models.generate_content(model=modelo_activo, contents=contenidos, config=config)
        ultimo_error = None
        for nombre in candidatos:
            try:
                resp = client.models.generate_content(model=nombre, contents=contenidos, config=config)
                modelo_activo = nombre
                return resp
            except genai_errors.ClientError as e:
                if getattr(e, "code", None) != 404:
                    raise
                ultimo_error = e
        raise RuntimeError(
            f"Ningún modelo de Gemini está disponible para tu cuenta ({', '.join(candidatos)}). "
            f"Escribe otro nombre de modelo en el panel lateral. Detalle: {ultimo_error}"
        )

    for _ in range(10):
        response = generar(mensajes)

        if not response.function_calls:
            return response.text or "Proceso finalizado.", traza_pasos

        mensajes.append(response.candidates[0].content)
        partes_respuesta = []

        for fc in response.function_calls:
            fn = herramientas.get(fc.name)
            args = dict(fc.args) if fc.args else {}
            resultado_fn = fn(**args) if fn else {"error": f"Herramienta {fc.name} no encontrada"}
            partes_respuesta.append(
                types.Part.from_function_response(name=fc.name, response=resultado_fn)
            )

        mensajes.append(types.Content(role="user", parts=partes_respuesta))

    return "El agente alcanzó el límite de pasos de verificación.", traza_pasos
