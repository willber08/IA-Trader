import requests
import pandas as pd
import os
import time
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

API_KEY    = os.getenv("BINANCE_API_KEY")
API_SECRET = os.getenv("BINANCE_API_SECRET")
MODO_REAL  = os.getenv("MODO_REAL", "false").lower() == "true"

ATIVOS      = ["BTCUSDT", "ETHUSDT"]
TIMEFRAMES  = ["15m", "1h", "4h"]
PASTA_DADOS = "../dados"

BTC_THRESHOLD_QUEDA = -5.0
BTC_THRESHOLD_ALTA  =  5.0


def obter_estado_btc(th_queda=BTC_THRESHOLD_QUEDA, th_alta=BTC_THRESHOLD_ALTA):
    try:
        resp = requests.get(
            "https://api.binance.com/api/v3/ticker/24hr",
            params={"symbol": "BTCUSDT"}, timeout=5)
        resp.raise_for_status()
        variacao_pct = float(resp.json()["priceChangePercent"])
    except Exception as e:
        print(f"  \u26a0\ufe0f  Erro ao obter estado do BTC: {e}")
        return "desconhecido", None

    if variacao_pct <= th_queda:
        estado, icone = "queda_forte", "\U0001f4c9"
    elif variacao_pct >= th_alta:
        estado, icone = "alta_forte", "\U0001f4c8"
    else:
        estado, icone = "neutro", "\u27a1\ufe0f "

    print(f"  {icone} Estado BTC: {estado} ({variacao_pct:+.2f}% em 24h)")
    return estado, variacao_pct


def pode_operar_compra(estado_btc: str) -> bool:
    if estado_btc in ("queda_forte", "desconhecido"):
        print("  \U0001f6ab Compra BLOQUEADA \u2014 BTC em queda forte ou sem dados.")
        return False
    return True


def pode_operar_venda(estado_btc: str) -> bool:
    if estado_btc == "alta_forte":
        print("  \U0001f6ab Venda BLOQUEADA \u2014 BTC em alta forte.")
        return False
    return True


def buscar_candles(simbolo, intervalo, limite=500, inicio=None, fim=None, tentativas=3):
    url    = "https://api.binance.com/api/v3/klines"
    params = {"symbol": simbolo, "interval": intervalo, "limit": limite}
    if inicio:
        params["startTime"] = int(datetime.strptime(inicio, "%Y-%m-%d").timestamp() * 1000)
    if fim:
        params["endTime"]   = int(datetime.strptime(fim, "%Y-%m-%d").timestamp() * 1000)

    for tentativa in range(1, tentativas + 1):
        try:
            resposta = requests.get(url, params=params, timeout=10)
            resposta.raise_for_status()
            dados = resposta.json()
            if not dados or isinstance(dados, dict):
                print(f"  \u26a0\ufe0f Resposta vazia ou erro da API: {dados}")
                return pd.DataFrame()
            df = pd.DataFrame(dados, columns=[
                "timestamp", "abertura", "maxima", "minima", "fechamento",
                "volume", "timestamp_fim", "volume_usdt", "num_trades",
                "volume_compra", "volume_compra_usdt", "ignorar"])
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
            for col in ["abertura", "maxima", "minima", "fechamento", "volume"]:
                df[col] = df[col].astype(float)
            df = df[["timestamp", "abertura", "maxima", "minima", "fechamento", "volume"]]
            df.set_index("timestamp", inplace=True)
            return df
        except requests.exceptions.Timeout:
            print(f"  \u23f1\ufe0f Timeout na tentativa {tentativa}/{tentativas}...")
        except requests.exceptions.ConnectionError:
            print(f"  \U0001f50c Erro de conexao na tentativa {tentativa}/{tentativas}...")
        except Exception as e:
            print(f"  \u274c Erro inesperado na tentativa {tentativa}/{tentativas}: {e}")
        if tentativa < tentativas:
            time.sleep(2 * tentativa)

    print(f"  \u274c Falhou apos {tentativas} tentativas.")
    return pd.DataFrame()


def buscar_historico_completo(simbolo, intervalo, inicio, fim):
    todos_dados = []
    inicio_dt   = datetime.strptime(inicio, "%Y-%m-%d")
    fim_dt      = datetime.strptime(fim, "%Y-%m-%d")
    atual       = inicio_dt
    print(f"  \U0001f4c5 Buscando historico: {inicio} \u2192 {fim}")
    while atual < fim_dt:
        df_parte = buscar_candles(simbolo, intervalo, limite=1000,
                                  inicio=atual.strftime("%Y-%m-%d"), fim=fim)
        if df_parte.empty:
            break
        todos_dados.append(df_parte)
        ultimo = df_parte.index[-1].to_pydatetime()
        if ultimo <= atual:
            break
        atual = ultimo
        time.sleep(0.3)
        print(f"    \u2192 Coletados ate {atual.strftime('%Y-%m-%d %H:%M')} ({len(df_parte)} candles)")
    if not todos_dados:
        return pd.DataFrame()
    resultado = pd.concat(todos_dados)
    resultado = resultado[~resultado.index.duplicated(keep="first")]
    resultado = resultado.sort_index()
    return resultado[resultado.index <= fim_dt]


def salvar_csv(df, simbolo, intervalo, sufixo=""):
    if df.empty:
        print(f"  \u26a0\ufe0f Nenhum dado para salvar \u2014 {simbolo} {intervalo}")
        return
    os.makedirs(PASTA_DADOS, exist_ok=True)
    caminho = os.path.join(PASTA_DADOS, f"{simbolo}_{intervalo}{sufixo}.csv")
    df.to_csv(caminho)
    print(f"  \u2705 {len(df)} candles salvos \u2192 {caminho}")
    print(f"     Periodo: {df.index[0]} ate {df.index[-1]}")
    print(f"     Ultimo fechamento: {df['fechamento'].iloc[-1]:.2f} USDT")


if __name__ == "__main__":
    print(f"\U0001f512 Modo real: {'ATIVADO \u26a0\ufe0f' if MODO_REAL else 'DESATIVADO \u2705 (seguro)'}\n")

    print("=" * 55)
    print("\U0001f321\ufe0f  TERMOMETRO DE MERCADO \u2014 BTC")
    print("=" * 55)
    estado_btc, variacao_btc = obter_estado_btc()
    print()

    print("=" * 55)
    print("\U0001f4ca COLETA RECENTE \u2014 multiplos timeframes")
    print("=" * 55)
    for ativo in ATIVOS:
        for tf in TIMEFRAMES:
            print(f"\nBuscando {ativo} [{tf}]...")
            df = buscar_candles(ativo, tf, limite=500)
            salvar_csv(df, ativo, tf, sufixo="_recente")

    print("\n" + "=" * 55)
    print("\U0001f4c5 COLETA HISTORICA \u2014 para backtest")
    print("=" * 55)
    for ativo in ATIVOS:
        print(f"\nBuscando historico {ativo} [15m]...")
        df = buscar_historico_completo(ativo, "15m", "2026-01-01", "2026-04-21")
        salvar_csv(df, ativo, "15m", sufixo="_historico")

    print("\n" + "=" * 55)
    print("\U0001f4cb RESUMO \u2014 Estado do mercado")
    print("=" * 55)
    print(f"  Estado BTC  : {estado_btc}")
    print(f"  Compras OK  : {pode_operar_compra(estado_btc)}")
    print(f"  Vendas OK   : {pode_operar_venda(estado_btc)}")
    print("\n\u2705 Fase 1 concluida \u2014 dados prontos para indicadores!")