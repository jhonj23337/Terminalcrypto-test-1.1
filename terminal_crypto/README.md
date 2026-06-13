# TerminalCrypto

Plataforma profesional de inteligencia de mercado para criptomonedas.
Nucleo: **TradingView VMC Cipher B** replicado en Python + Binance OHLCV via CCXT.

---

## Arquitectura

```
terminal_crypto/
├── analysis_engine/
│   ├── vmc_core_engine/        # NUCLEO — replica Pine Script VMC Cipher B
│   │   ├── calculator.py       # Wave Trend + MFI
│   │   ├── signal_detector.py  # Buy/Sell signals
│   │   ├── divergence_detector.py  # Bull/Bear/Hidden divergences
│   │   ├── multi_timeframe_analyzer.py  # 1D/1W/1M + jerarquia A+/A/B/C
│   │   └── engine.py           # Punto de entrada del nucleo
│   └── conviction_score/
│       └── engine.py           # Score final 0-100
├── backend/
│   ├── core/config.py          # Configuracion central (.env)
│   └── services/
│       ├── data_provider.py    # Binance OHLCV via CCXT
│       ├── cmc_provider.py     # CoinMarketCap top 1000
│       └── asset_scanner.py    # Scanner principal
├── tests/
│   └── unit/test_vmc_core_engine.py
├── main.py                     # Punto de entrada
├── requirements.txt
└── .env.example
```

---

## Instalacion rapida

```bash
# 1. Clonar el repositorio
git clone https://github.com/tu-usuario/terminal-crypto.git
cd terminal-crypto

# 2. Crear entorno virtual
python -m venv venv
source venv/bin/activate        # Linux/Mac
venv\Scripts\activate           # Windows

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. Configurar variables de entorno
cp .env.example .env
# Editar .env con tus API keys
```

---

## Configuracion de APIs

### Binance (OHLCV — gratis)
1. Crear cuenta en https://www.binance.com
2. Ir a: Perfil → Gestion de API → Crear API
3. Copiar `BINANCE_API_KEY` y `BINANCE_API_SECRET` en `.env`

> Los datos OHLCV de Binance son identicos a los que usa TradingView internamente.

### CoinMarketCap (rankings — gratis basico)
1. Registrarse en https://pro.coinmarketcap.com/signup
2. Copiar `COINMARKETCAP_API_KEY` en `.env`

> Sin API key funciona con lista demo de 10 activos para desarrollo.

---

## Uso

```bash
# Escanear top 200 CoinMarketCap
python main.py top200

# Escanear mercado emergente (posiciones 200-500)
python main.py emerging

# Escanear top 1000 completo
python main.py all

# Escanear un simbolo especifico
python main.py symbol SOL
python main.py symbol BTC
python main.py symbol ETH
```

### Ejemplo de salida

```
2024-01-15 10:30:00 | INFO | SENALES DETECTADAS: 3

[ 1] SOL | Rank #4
     Jerarquia: A+  | Conviction: 87.5/100
     Tipo: BUY  | Precio: 98.4500 | Divergencia: bullish
     Desglose: VMC=72.0 Div=10.0 Vol=3.0 OI=5.0 Fund=2.0 Dom=1.5 Narr=0.0

[ 2] AVAX | Rank #12
     Jerarquia: A   | Conviction: 74.2/100
     Tipo: BUY  | Precio: 38.2100 | Divergencia: hidden_bullish
     Desglose: VMC=65.0 Div=3.0 Vol=1.5 OI=3.0 Fund=0.0 Dom=2.0 Narr=0.0
```

---

## Jerarquia de senales

| Nivel | Condicion                        | Prioridad       |
|-------|----------------------------------|-----------------|
| A+    | Senal 1D + 1W + 1M + contexto   | Maxima          |
| A     | Senal 1D + 1W                   | Alta            |
| B     | Senal solo en 1D                | Media           |
| C     | Sin confirmacion multitemporal  | Baja            |

---

## Conviction Score (0-100)

| Componente      | Peso maximo |
|-----------------|-------------|
| VMC Core        | 75 pts      |
| Divergencias    | 10 pts      |
| Volumen         | 5 pts       |
| Open Interest   | 5 pts       |
| Funding Rate    | 5 pts       |
| Dominancias     | 5 pts       |
| Narrative Score | 5 pts       |

> USBCOI y USCBBS **no afectan** el Conviction Score (definido en PRD).
> Solo proveen contexto visual en el dashboard.

---

## Tests

```bash
# Ejecutar todos los tests
python -m pytest tests/ -v

# Solo tests del nucleo VMC
python -m pytest tests/unit/test_vmc_core_engine.py -v

# Con cobertura
python -m pytest tests/ --cov=analysis_engine --cov-report=term-missing
```

---

## Proximas fases

- [ ] Fase 4: Narrative Scanner + Smart Money Tracker + Dominancias
- [ ] Fase 5: Dashboard React + FastAPI
- [ ] Fase 6: Alertas Telegram / Discord
- [ ] Fase 7: Backtesting Engine
- [ ] Fase 8: Machine Learning

---

## Stack tecnologico

| Capa              | Tecnologia                        |
|-------------------|-----------------------------------|
| Datos OHLCV       | CCXT + Binance                    |
| Rankings          | CoinMarketCap API                 |
| Analisis tecnico  | pandas + numpy (logica Pine Script) |
| Backend API       | FastAPI + Uvicorn                 |
| Base de datos     | PostgreSQL + TimescaleDB          |
| Scheduler         | Celery + Redis                    |
| Frontend          | React + TypeScript                |
| Alertas           | Telegram + Discord                |

---

## Nota importante

Este proyecto **no reemplaza** la logica del VMC Cipher B.
Replica exactamente la matematica del Pine Script en Python para poder
ejecutarla sobre cientos de activos de forma automatica.
TradingView sigue siendo la fuente de verdad visual para el analista.

---

## Fase 5 — Dashboard + API

### Iniciar el backend (FastAPI)

```bash
# Instalar dependencias
pip install -r requirements.txt

# Configurar .env
cp .env.example .env
# Editar .env con tus API keys

# Iniciar API
uvicorn backend.api.app:app --reload --host 0.0.0.0 --port 8000
```

API disponible en:
- http://localhost:8000/docs — Swagger UI interactivo
- http://localhost:8000/api/v1/signals — Señales activas
- http://localhost:8000/api/v1/market/dominance — Dominancias

### Iniciar el frontend (React + Vite)

```bash
cd frontend

# Instalar dependencias
npm install

# Modo desarrollo
npm run dev
# → http://localhost:3000

# Build producción
npm run build
```

### Flujo completo de uso

```bash
# Terminal 1 — API
uvicorn backend.api.app:app --reload

# Terminal 2 — Escaneo (carga señales en el store)
python main.py top200

# Terminal 3 — Frontend
cd frontend && npm run dev
```

### Endpoints disponibles

| Método | Endpoint                    | Descripción                    |
|--------|-----------------------------|--------------------------------|
| GET    | /api/v1/health              | Estado del sistema             |
| GET    | /api/v1/signals             | Todas las señales activas      |
| GET    | /api/v1/signals/top200      | Solo top 200 CMC               |
| GET    | /api/v1/signals/emerging    | Posiciones 200-1000            |
| GET    | /api/v1/signals/{symbol}    | Señal de un activo específico  |
| GET    | /api/v1/market/dominance    | BTC.D, ETH.D, OTHERSBTC        |
| GET    | /api/v1/market/liquidity    | USCBBS / Fed Balance Sheet     |
| GET    | /api/v1/dashboard/summary   | Resumen para el Home           |
