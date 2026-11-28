# 🛡️ Belo Banca Agéntica · Twin Stablecoins (`COLt`)

Prototipo funcional de **Banca Agéntica** para freelancers en Latinoamérica construido para el Hackathon de Belo.

## Tesis de Diseño: "El LLM propone, el código decide"
Un límite financiero que vive únicamente en un *prompt* no es un límite real (es vulnerable a alucinaciones o *prompt injection*). Este sistema separa el razonamiento de la ejecución:
1. **El Agente (Gemini Flash, modelo configurable)** verifica paso a paso los saldos, la tasa real de Belo ([`https://api.belo.app/public/price`](https://api.belo.app/public/price)) y las reglas del usuario antes de proponer cualquier movimiento.
2. **El Motor de Reglas Determinístico (`PolicyEngine`)** audita en código cada propuesta y emite uno de tres veredictos:
   - **`auto`**: Cumple todas las reglas y está debajo del umbral automático.
   - **`aprobar`**: Cumple las reglas duras, pero supera el umbral automático, es un destinatario nuevo o el usuario activó la aprobación obligatoria en cada paso.
   - **`bloquear`**: Viola una regla dura (supera el límite máximo por actividad, saldo insuficiente o actividad deshabilitada).
3. **Capa Adaptadora Aislada (`BeloAdapter`)**: Conecta con la API pública real de precios de Belo (calculando `mid = (bid + ask) / 2` con precisión `Decimal`) y simula los contratos de **Twin Stablecoins (`COLt`) en Arbitrum** (`Curve COLt/USDT0` y `Morpho COLt Prime`), lista para reemplazarse por el MCP oficial de Belo.

## Instalación y ejecución local
```bash
pip install -r requirements.txt
streamlit run app.py
```
