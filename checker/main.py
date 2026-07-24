"""Loop principal: a cada POLL_INTERVAL_SECONDS, busca sinais do dia sem
resultado ainda, tenta calcular via candles reais, e grava quando decidido.

Não entra em nenhuma operação — só lê candles públicos do ativo.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from . import config
from .candles import build_gale_steps, resolve_outcome, signal_pair_to_quotex_asset, timeframe_to_seconds
from .quotex_client import QuotexReadOnlyClient
from .supabase_client import fetch_pending_signals, get_client, save_result

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
# pyquotex ativa DEBUG em várias libs internas (websockets, urllib3, etc.) —
# silencia explicitamente pra não afogar os logs do próprio checker.
for _noisy_logger in ("websockets", "websockets.client", "urllib3", "httpx", "hpack"):
    logging.getLogger(_noisy_logger).setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

BRAZIL_TZ = timezone(timedelta(hours=-3))


def _today_brazil() -> str:
    return datetime.now(BRAZIL_TZ).strftime("%Y-%m-%d")


async def _try_resolve_signal(quotex: QuotexReadOnlyClient, signal: dict) -> tuple[str, str] | None:
    """Retorna (result, gale_level) se já der pra decidir, senão None."""
    period_seconds = timeframe_to_seconds(signal["timeframe"])
    steps = build_gale_steps(_today_brazil(), signal["time_hhmm"], signal["timeframe"])
    asset = signal_pair_to_quotex_asset(signal["pair"], signal["category"])

    now = datetime.now(timezone.utc)
    candles_by_step: dict[str, dict] = {}

    for step in steps:
        close_with_margin = step.close_time + timedelta(seconds=config.CANDLE_CLOSE_MARGIN_SECONDS)
        if now < close_with_margin:
            # vela ainda não fechou (nem com margem) — não dá pra decidir
            # este step nem os seguintes ainda.
            break

        candle = await quotex.get_candle_at(asset, period_seconds, step.open_time)
        if candle is None:
            # vela deveria ter fechado mas ainda não chegou/disponível —
            # tenta de novo no próximo ciclo do loop.
            return None
        candles_by_step[step.name] = candle

    outcome = resolve_outcome(signal["direction"], steps, candles_by_step)
    if outcome is None:
        return None
    return outcome.result, outcome.gale_level


async def run_forever() -> None:
    supabase = get_client()
    quotex = QuotexReadOnlyClient()
    await quotex.connect()

    logger.info("quotex-checker iniciado. Poll a cada %ds.", config.POLL_INTERVAL_SECONDS)

    try:
        while True:
            day = _today_brazil()
            try:
                pending = fetch_pending_signals(supabase, day)
            except Exception:
                logger.exception("Falha ao buscar sinais pendentes")
                pending = []

            for signal in pending:
                try:
                    outcome = await _try_resolve_signal(quotex, signal)
                except Exception:
                    logger.exception(
                        "Falha ao checar sinal %s (%s %s %s)",
                        signal["id"], signal["pair"], signal["time_hhmm"], signal["direction"],
                    )
                    continue

                if outcome is None:
                    continue

                result, gale_level = outcome
                try:
                    save_result(supabase, signal["id"], result, gale_level)
                    logger.info(
                        "Sinal %s (%s %s %s) => %s (%s)",
                        signal["id"], signal["pair"], signal["time_hhmm"], signal["direction"],
                        result, gale_level,
                    )
                except Exception:
                    logger.exception("Falha ao gravar resultado do sinal %s", signal["id"])

            await asyncio.sleep(config.POLL_INTERVAL_SECONDS)
    finally:
        await quotex.close()


if __name__ == "__main__":
    asyncio.run(run_forever())
