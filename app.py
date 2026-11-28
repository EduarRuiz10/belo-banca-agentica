from decimal import Decimal
import streamlit as st
from belo_adapter import BeloAdapter, CONTRATOS_ARBITRUM
from agent import ejecutar_agente

st.set_page_config(page_title="Belo Banca Agéntica · COLt", page_icon="🛡️", layout="wide")

if "billetera" not in st.session_state:
    st.session_state.billetera = {
        "USDT": Decimal("1200.00"),
        "COLt_disponible": Decimal("1500000.00"),
        "COLt_reserva_impuestos": Decimal("400000.00"),
        "COLt_vault_morpho": Decimal("0.00"),
    }

if "destinatarios_conocidos" not in st.session_state:
    st.session_state.destinatarios_conocidos = [
        "Curve COLt/USDT0",
        "Reserva Impuestos",
        "Arriendo Inmobiliaria",
        "Servicios EPM/Air-e",
        "Morpho COLt Prime",
    ]

if "cola_aprobaciones" not in st.session_state:
    st.session_state.cola_aprobaciones = []

if "historial_auditoria" not in st.session_state:
    st.session_state.historial_auditoria = []

if "ultima_traza" not in st.session_state:
    st.session_state.ultima_traza = []

if "ultima_explicacion" not in st.session_state:
    st.session_state.ultima_explicacion = ""

with st.sidebar:
    st.header("🔑 Conexión IA")
    gemini_api_key = st.text_input("Gemini API Key", type="password", help="Obtén una gratis en Google AI Studio")
    modelo_gemini = st.text_input(
        "Modelo Gemini",
        value="gemini-3.8-flash",
        help="Si este modelo no está disponible para tu cuenta, el agente prueba automáticamente otros modelos Flash vigentes.",
    )

    st.divider()
    st.header("🛡️ Reglas y Límites por Actividad")
    st.caption("El LLM propone, pero estos límites en código deciden qué pasa.")

    aprobar_siempre = st.toggle(
        "Pedir mi autorización en CADA transacción",
        value=True,
        help="Si está activo, incluso las operaciones bajo el umbral pedirán tu aprobación explícita.",
    )

    st.subheader("1. Conversión USDT → COLt")
    hab_conv = st.checkbox("Habilitar conversión", value=True)
    lim_conv = st.number_input("Límite máximo por conversión (USDT)", min_value=0.0, value=600.0, step=50.0)
    auto_conv = st.number_input("Umbral auto-aprobación (USDT)", min_value=0.0, value=200.0, step=50.0)

    st.subheader("2. Apartado de Impuestos")
    hab_imp = st.checkbox("Habilitar apartado impuestos", value=True)
    lim_imp = st.number_input("Límite máximo apartado (COLt)", min_value=0.0, value=2000000.0, step=100000.0)
    auto_imp = st.number_input("Umbral auto-aprobación impuestos (COLt)", min_value=0.0, value=1000000.0, step=100000.0)

    st.subheader("3. Pago de Gastos Fijos")
    hab_gas = st.checkbox("Habilitar gastos fijos", value=True)
    lim_gas = st.number_input("Límite máximo gasto fijo (COLt)", min_value=0.0, value=2500000.0, step=100000.0)
    auto_gas = st.number_input("Umbral auto-aprobación gasto fijo (COLt)", min_value=0.0, value=800000.0, step=100000.0)

    st.subheader("4. Inversión / Rendimiento (Morpho)")
    hab_inv = st.checkbox("Habilitar depósito en Vault", value=True)
    lim_inv = st.number_input("Límite máximo inversión (COLt)", min_value=0.0, value=3000000.0, step=100000.0)
    auto_inv = st.number_input("Umbral auto-aprobación inversión (COLt)", min_value=0.0, value=500000.0, step=100000.0)

    st.divider()
    st.subheader("💵 Simular Ingreso de Cliente")
    ingreso_usdt = st.number_input("Monto recibido (USDT)", min_value=10.0, value=1000.0, step=100.0)
    if st.button("Registrar cobro en USDT", use_container_width=True):
        st.session_state.billetera["USDT"] += Decimal(str(ingreso_usdt))
        st.success(f"Ingresaron +{ingreso_usdt} USDT a tu cuenta.")

politicas_usuario = {
    "aprobar_cada_transaccion": aprobar_siempre,
    "conversion": {
        "nombre": "Conversión USDT a COLt",
        "habilitada": hab_conv,
        "limite_maximo": str(lim_conv),
        "umbral_auto": str(auto_conv),
    },
    "impuestos": {
        "nombre": "Apartado de Impuestos",
        "habilitada": hab_imp,
        "limite_maximo": str(lim_imp),
        "umbral_auto": str(auto_imp),
    },
    "gastos_fijos": {
        "nombre": "Pago de Gastos Fijos",
        "habilitada": hab_gas,
        "limite_maximo": str(lim_gas),
        "umbral_auto": str(auto_gas),
    },
    "inversion": {
        "nombre": "Inversión en Vault Morpho COLt Prime",
        "habilitada": hab_inv,
        "limite_maximo": str(lim_inv),
        "umbral_auto": str(auto_inv),
    },
}

st.title("🛡️ Agente Financiero Belo · Twin Stablecoins (COLt)")
st.caption("Tesis: El LLM propone y explica; el motor determinístico valida y exige control humano.")

adapter_vista = BeloAdapter(st.session_state.billetera)
tasa_actual = adapter_vista.obtener_tasa_usdt_colt()

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Saldo USDT (Arbitrum)", f"${st.session_state.billetera['USDT']:,.2f}")
m2.metric("COLt Disponible", f"{st.session_state.billetera['COLt_disponible']:,.0f} COLt")
m3.metric("Reserva Impuestos", f"{st.session_state.billetera['COLt_reserva_impuestos']:,.0f} COLt")
m4.metric("Vault Morpho (COLt Prime)", f"{st.session_state.billetera['COLt_vault_morpho']:,.0f} COLt")
m5.metric(f"Tasa {tasa_actual['par']}", f"{tasa_actual['mid']} COLt", delta=f"Spread {tasa_actual['spread']}%")

st.divider()

col_agente, col_control = st.columns([1.15, 1])

with col_agente:
    st.subheader("🤖 Consola del Agente (Verificación Paso a Paso)")

    c_p1, c_p2 = st.columns(2)
    preset = ""
    if c_p1.button("📋 Flujo Freelancer Completo", use_container_width=True):
        preset = (
            "Convierte 400 USDT a COLt, aparta 850000 COLt para Reserva Impuestos, "
            "paga 1200000 COLt de Arriendo Inmobiliaria e invierte 500000 COLt en Morpho COLt Prime."
        )
    if c_p2.button("🚫 Probar Bloqueo por Exceso", use_container_width=True):
        preset = "Paga 4500000 COLt a un destinatario llamado 'Proveedor Desconocido' por concepto de consultoría."

    instruccion = st.text_area(
        "¿Qué quieres que planifique y verifique el agente?",
        value=preset,
        height=100,
        placeholder="Ej: Convierte 300 USDT a COLt y paga 900000 COLt de Servicios EPM/Air-e...",
    )

    if st.button("▶️ Ejecutar Agente con Verificación", type="primary", use_container_width=True):
        if not instruccion.strip():
            st.warning("Escribe una instrucción o elige un escenario de prueba.")
        else:
            with st.spinner("El agente está verificando saldos, tasa Belo y tus límites..."):
                explicacion, traza = ejecutar_agente(
                    instruccion_usuario=instruccion,
                    api_key=gemini_api_key,
                    estado_billetera=st.session_state.billetera,
                    politicas=politicas_usuario,
                    destinatarios_conocidos=st.session_state.destinatarios_conocidos,
                    cola_aprobaciones=st.session_state.cola_aprobaciones,
                    historial_auditoria=st.session_state.historial_auditoria,
                    modelo=modelo_gemini,
                )
                st.session_state.ultima_explicacion = explicacion
                st.session_state.ultima_traza = traza
                st.rerun()

    if st.session_state.ultima_traza:
        st.markdown("#### 🔍 Traza de Verificación en Tiempo Real")
        for item in st.session_state.ultima_traza:
            icono = {"COMPLETADO": "✅", "EJECUTADO": "⚡", "PAUSADO": "⏸️", "BLOQUEADO": "🛑"}.get(item["estado"], "•")
            st.info(f"**{icono} {item['paso']}**\n\n{item['detalle']}")

    if st.session_state.ultima_explicacion:
        st.markdown("#### 💬 Explicación en Lenguaje Simple")
        st.success(st.session_state.ultima_explicacion)

with col_control:
    st.subheader(f"✋ Autorizaciones Pendientes ({len(st.session_state.cola_aprobaciones)})")

    if not st.session_state.cola_aprobaciones:
        st.write("No hay transacciones esperando tu permiso en este momento.")
    else:
        for idx, sol in enumerate(list(st.session_state.cola_aprobaciones)):
            with st.container(border=True):
                st.markdown(f"**Ticket #{sol['id']} · {sol['actividad'].upper()}**")
                st.write(f"**Monto:** `{sol['monto']} {sol['moneda']}` → **Destino:** `{sol['destino']}`")
                st.write(f"**Motivo de pausa (`{sol['regla']}`):** {sol['razon_pausa']}")
                st.caption(f"Propuesta del agente: {sol['explicacion_agente']}")

                if sol["actividad"] == "inversion":
                    st.warning(
                        "⚠️ **Aviso de Transparencia:** COLt no genera intereses por sí mismo. "
                        "El rendimiento proviene del vault externo **Morpho COLt Prime** (riesgo de protocolo tercero)."
                    )

                b_ok, b_no = st.columns(2)
                if b_ok.button("✅ Aprobar y Ejecutar", key=f"ok_{sol['id']}", use_container_width=True):
                    try:
                        res = adapter_vista.ejecutar_operacion(
                            sol["actividad"], Decimal(sol["monto"]), sol["moneda"], sol["destino"]
                        )
                        if sol["destino"] not in st.session_state.destinatarios_conocidos:
                            st.session_state.destinatarios_conocidos.append(sol["destino"])
                        st.session_state.historial_auditoria.insert(
                            0,
                            {
                                "id": sol["id"],
                                "veredicto": "APROBADA POR HUMANO",
                                "actividad": sol["actividad"],
                                "monto": sol["monto"],
                                "moneda": sol["moneda"],
                                "destino": sol["destino"],
                                "regla": sol["regla"],
                                "explicacion": f"{res['detalle']} | {res['nota_transparencia']}",
                            },
                        )
                        st.session_state.cola_aprobaciones.pop(idx)
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error al ejecutar: {e}")

                if b_no.button("❌ Rechazar", key=f"no_{sol['id']}", use_container_width=True):
                    st.session_state.historial_auditoria.insert(
                        0,
                        {
                            "id": sol["id"],
                            "veredicto": "RECHAZADA POR HUMANO",
                            "actividad": sol["actividad"],
                            "monto": sol["monto"],
                            "moneda": sol["moneda"],
                            "destino": sol["destino"],
                            "regla": sol["regla"],
                            "explicacion": "El usuario rechazó manualmente la operación. No se movieron fondos.",
                        },
                    )
                    st.session_state.cola_aprobaciones.pop(idx)
                    st.rerun()

    st.divider()
    st.subheader("📜 Registro Auditable de Decisiones")
    if not st.session_state.historial_auditoria:
        st.caption("Aquí aparecerá el historial inmutable de veredictos (auto, aprobadas, rechazadas y bloqueadas).")
    else:
        for reg in st.session_state.historial_auditoria:
            with st.expander(f"[{reg['veredicto']}] #{reg['id']} · {reg['monto']} {reg['moneda']} ({reg['actividad']})"):
                st.write(f"**Destino:** {reg['destino']}")
                st.write(f"**Regla evaluada:** `{reg['regla']}`")
                st.write(f"**Explicación:** {reg['explicacion']}")

    with st.expander("🔗 Contratos Twin Stablecoins verificados (Arbitrum)"):
        st.json(CONTRATOS_ARBITRUM)
