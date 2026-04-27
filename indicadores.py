import pandas as pd
import numpy as np
import os

PASTA_DADOS   = "../dados"
PASTA_SINAIS  = "../sinais"
SCORE_MINIMO  = 5
MM_TENDENCIA  = 200
VOLUME_JANELA = 20


def calcular_rsi(serie, periodo=14):
    delta = serie.diff()
    ganho = delta.clip(lower=0)
    perda = -delta.clip(upper=0)
    media_ganho = ganho.ewm(com=periodo - 1, min_periods=periodo).mean()
    media_perda = perda.ewm(com=periodo - 1, min_periods=periodo).mean()
    rs  = media_ganho / media_perda
    return 100 - (100 / (1 + rs))


def calcular_macd(serie, rapida=12, lenta=26, sinal=9):
    ema_rapida  = serie.ewm(span=rapida, adjust=False).mean()
    ema_lenta   = serie.ewm(span=lenta,  adjust=False).mean()
    macd        = ema_rapida - ema_lenta
    linha_sinal = macd.ewm(span=sinal, adjust=False).mean()
    histograma  = macd - linha_sinal
    return macd, linha_sinal, histograma


def calcular_medias_moveis(serie):
    return {
        "mm9":   serie.rolling(9).mean(),
        "mm21":  serie.rolling(21).mean(),
        "mm50":  serie.rolling(50).mean(),
        "mm200": serie.rolling(MM_TENDENCIA).mean(),
    }


def calcular_volume_score(volume, volume_medio):
    ratio = volume / volume_medio
    if ratio >= 1.5:
        return 1
    elif ratio < 0.7:
        return -1
    return 0


def calcular_score(df):
    ultimo   = df.iloc[-1]
    anterior = df.iloc[-2]
    score    = 0
    detalhes = []

    rsi = ultimo["rsi"]
    if rsi < 30:
        score += 2
        detalhes.append(f"RSI sobrevendido ({rsi:.1f}) +2")
    elif rsi < 45:
        score += 1
        detalhes.append(f"RSI zona recuperacao ({rsi:.1f}) +1")
    elif rsi > 70:
        score -= 2
        detalhes.append(f"RSI sobrecomprado ({rsi:.1f}) -2")
    elif rsi > 55:
        score -= 1
        detalhes.append(f"RSI zona exaustao ({rsi:.1f}) -1")

    macd_atual     = ultimo["macd"]
    sinal_atual    = ultimo["macd_sinal"]
    macd_anterior  = anterior["macd"]
    sinal_anterior = anterior["macd_sinal"]

    if (macd_anterior < sinal_anterior) and (macd_atual >= sinal_atual):
        score += 2
        detalhes.append("MACD cruzou acima do sinal +2")
    elif (macd_anterior > sinal_anterior) and (macd_atual <= sinal_atual):
        score -= 2
        detalhes.append("MACD cruzou abaixo do sinal -2")

    preco = ultimo["fechamento"]
    mm9   = ultimo["mm9"]
    mm21  = ultimo["mm21"]

    if preco > mm21:
        score += 1
        detalhes.append("Preco acima MM21 +1")
    else:
        score -= 1
        detalhes.append("Preco abaixo MM21 -1")

    if mm9 > mm21:
        score += 1
        detalhes.append("MM9 > MM21 (tendencia curta positiva) +1")
    else:
        score -= 1
        detalhes.append("MM9 < MM21 (tendencia curta negativa) -1")

    vol_score = calcular_volume_score(ultimo["volume"], ultimo["volume_medio"])
    score += vol_score
    if vol_score == 1:
        detalhes.append("Volume alto confirma movimento +1")
    elif vol_score == -1:
        detalhes.append("Volume fraco, sem conviccao -1")

    mm200 = ultimo.get("mm200", None)
    bloqueio_mm200 = None
    if pd.notna(mm200):
        if preco < mm200 and score > 0:
            bloqueio_mm200 = "COMPRA BLOQUEADA - preco abaixo da MM200 (tendencia baixista)"
            score = 0
        elif preco > mm200 and score < 0:
            bloqueio_mm200 = "VENDA BLOQUEADA - preco acima da MM200 (tendencia altista)"
            score = 0

    if score >= SCORE_MINIMO:
        direcao = "COMPRA"
    elif score <= -SCORE_MINIMO:
        direcao = "VENDA"
    else:
        direcao = "NEUTRO"

    return {
        "score":          score,
        "direcao":        direcao,
        "rsi":            round(rsi, 2),
        "macd":           round(macd_atual, 4),
        "mm9":            round(mm9, 2) if pd.notna(mm9) else None,
        "mm21":           round(mm21, 2) if pd.notna(mm21) else None,
        "mm200":          round(mm200, 2) if pd.notna(mm200) else None,
        "preco":          round(preco, 2),
        "detalhes":       detalhes,
        "bloqueio_mm200": bloqueio_mm200,
    }


def processar_ativo(simbolo, intervalo, sufixo="_recente"):
    caminho = os.path.join(PASTA_DADOS, f"{simbolo}_{intervalo}{sufixo}.csv")

    if not os.path.exists(caminho):
        print(f"  Arquivo nao encontrado: {caminho}")
        return None

    df = pd.read_csv(caminho, index_col="timestamp", parse_dates=True)

    df["rsi"] = calcular_rsi(df["fechamento"])
    df["macd"], df["macd_sinal"], df["macd_hist"] = calcular_macd(df["fechamento"])

    mms = calcular_medias_moveis(df["fechamento"])
    for nome, valores in mms.items():
        df[nome] = valores

    df["volume_medio"] = df["volume"].rolling(VOLUME_JANELA).mean()
    df.dropna(subset=["rsi", "macd", "mm21", "volume_medio"], inplace=True)

    if len(df) < 2:
        print(f"  Dados insuficientes para {simbolo} [{intervalo}]")
        return None

    resultado = calcular_score(df)
    resultado["simbolo"]   = simbolo
    resultado["intervalo"] = intervalo
    resultado["timestamp"] = str(df.index[-1])

    return resultado, df


def exibir_resultado(resultado):
    if resultado is None:
        return
    r = resultado
    print(f"\n{'=' * 55}")
    print(f"  {r['simbolo']} [{r['intervalo']}] -- {r['timestamp']}")
    print(f"{'=' * 55}")
    print(f"  Preco atual : ${r['preco']:,.2f}")
    print(f"  RSI         : {r['rsi']}")
    print(f"  MACD        : {r['macd']}")
    print(f"  MM9 / MM21  : {r['mm9']} / {r['mm21']}")
    print(f"  MM200       : {r['mm200']}")
    print(f"  Score       : {r['score']:+d}")
    if r['direcao'] == "COMPRA":
        icone = "COMPRA"
    elif r['direcao'] == "VENDA":
        icone = "VENDA"
    else:
        icone = "NEUTRO"
    print(f"  Direcao     : {icone}")
    if r['bloqueio_mm200']:
        print(f"  {r['bloqueio_mm200']}")
    print("\n  Detalhes do score:")
    for d in r['detalhes']:
        print(f"    - {d}")


def salvar_sinal(resultado):
    if resultado is None or resultado["direcao"] == "NEUTRO":
        return
    os.makedirs(PASTA_SINAIS, exist_ok=True)
    caminho = os.path.join(PASTA_SINAIS, "sinais_gerados.csv")
    linha = pd.DataFrame([{
        "timestamp": resultado["timestamp"],
        "simbolo":   resultado["simbolo"],
        "intervalo": resultado["intervalo"],
        "direcao":   resultado["direcao"],
        "score":     resultado["score"],
        "rsi":       resultado["rsi"],
        "preco":     resultado["preco"],
        "mm200":     resultado["mm200"],
    }])
    linha.to_csv(caminho, mode="a", header=not os.path.exists(caminho), index=False)
    print(f"  Sinal salvo --> {caminho}")


if __name__ == "__main__":
    ATIVOS     = ["BTCUSDT", "ETHUSDT"]
    TIMEFRAMES = ["15m", "1h", "4h"]

    print("=" * 55)
    print("ANALISE DE INDICADORES -- Score de Sinais")
    print("=" * 55)
    print(f"  Score minimo para sinal: +/-{SCORE_MINIMO}")
    print(f"  Filtro MM200: ATIVO")
    print(f"  Volume no score: ATIVO")

    sinais_gerados = 0

    for ativo in ATIVOS:
        for tf in TIMEFRAMES:
            print(f"\nProcessando {ativo} [{tf}]...")
            retorno = processar_ativo(ativo, tf)
            if retorno:
                resultado, _ = retorno
                exibir_resultado(resultado)
                salvar_sinal(resultado)
                if resultado["direcao"] != "NEUTRO":
                    sinais_gerados += 1

    print(f"\n{'=' * 55}")
    print(f"Analise concluida -- {sinais_gerados} sinal(is) gerado(s)")
    print(f"{'=' * 55}")