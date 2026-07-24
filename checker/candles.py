"""Calcula os horários de entrada/gale1/gale2 de um sinal e decide o
resultado (win/loss + em qual vela) a partir dos candles reais do ativo.

Não executa nenhuma operação — só compara open/close de candles públicos.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

BRAZIL_UTC_OFFSET_HOURS = -3

# TIMEFRAME (ex: "M5", "M1", "M15") -> duração da vela em segundos.
_TIMEFRAME_UNIT_SECONDS = {"S": 1, "M": 60, "H": 3600}


def timeframe_to_seconds(timeframe: str) -> int:
    unit = timeframe[0].upper()
    amount = int(timeframe[1:])
    if unit not in _TIMEFRAME_UNIT_SECONDS:
        raise ValueError(f"Timeframe não reconhecido: {timeframe!r}")
    return amount * _TIMEFRAME_UNIT_SECONDS[unit]


def signal_pair_to_quotex_asset(pair: str, category: str) -> str:
    """Converte o par salvo no banco (ex: "USDCOP-OTC", "GBPAUD", formato
    de exibição vindo do parser em src/lib/signals/parser.ts) pro nome
    interno que a Quotex usa nos candles (ex: "USDCOP_otc", "GBPAUD").

    A Quotex usa maiúsculo + sufixo "_otc" em minúsculo pra OTC, sem
    sufixo pra mercado aberto — confirmado consultando get_all_assets()
    (ex: existem "EURUSD" e "EURUSD_otc", mas só "USDCOP_otc").
    """
    base = pair.replace("-OTC", "").replace("-otc", "").upper()
    if category == "OTC":
        return f"{base}_otc"
    return base


@dataclass(frozen=True)
class GaleStep:
    name: str  # "entrada" | "r1" | "r2"
    open_time: datetime  # início da vela (UTC)
    close_time: datetime  # fim da vela (UTC) = quando o resultado fica definido


def build_gale_steps(day: str, time_hhmm: str, timeframe: str) -> list[GaleStep]:
    """`day` no formato "YYYY-MM-DD" (data em horário de Brasília, igual ao
    `signal_days.day` do banco). `time_hhmm` no formato "HH:MM", também em
    horário de Brasília — mesma convenção usada em `parseSignalsText` no
    app Next.js.
    """
    period_seconds = timeframe_to_seconds(timeframe)

    hour, minute = (int(part) for part in time_hhmm.split(":"))
    year, month, day_num = (int(part) for part in day.split("-"))

    brazil_tz = timezone(timedelta(hours=BRAZIL_UTC_OFFSET_HOURS))
    entry_open = datetime(year, month, day_num, hour, minute, tzinfo=brazil_tz)

    steps = []
    for i, name in enumerate(("entrada", "r1", "r2")):
        open_time = entry_open + timedelta(seconds=period_seconds * i)
        close_time = open_time + timedelta(seconds=period_seconds)
        steps.append(GaleStep(name=name, open_time=open_time, close_time=close_time))
    return steps


def candle_color(open_price: float, close_price: float) -> str:
    """"CALL" se a vela fechou em alta (close > open), senão "PUT".

    Um candle doji perfeito (close == open) é tratado como PUT — mesma
    convenção que a maioria das corretoras usa pra desempate, e é um caso
    extremamente raro em ativos com spread real.
    """
    return "CALL" if close_price > open_price else "PUT"


def find_candle_for_step(
    candles: list[dict], step: GaleStep
) -> dict | None:
    """Localiza, na lista de candles retornada por `get_candles`, o candle
    cujo `time` (timestamp unix) corresponde ao início da vela do step.
    """
    target_ts = int(step.open_time.timestamp())
    for candle in candles:
        if int(candle["time"]) == target_ts:
            return candle
    return None


@dataclass(frozen=True)
class SignalOutcome:
    result: str  # "win" | "loss"
    gale_level: str  # "entrada" | "r1" | "r2"


def resolve_outcome(
    direction: str, steps: list[GaleStep], candles_by_step: dict[str, dict]
) -> SignalOutcome | None:
    """Decide o resultado do sinal dado os candles já buscados para cada
    step (chave = step.name). Retorna None se faltar candle de algum step
    necessário (ainda não dá pra decidir) — quem chama deve tentar de novo
    mais tarde.
    """
    for step in steps:
        candle = candles_by_step.get(step.name)
        if candle is None:
            return None

        color = candle_color(candle["open"], candle["close"])
        if color == direction:
            return SignalOutcome(result="win", gale_level=step.name)

    return SignalOutcome(result="loss", gale_level=steps[-1].name)
