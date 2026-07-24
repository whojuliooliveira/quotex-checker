"""Wrapper fino sobre pyquotex.stable_api.Quotex — só as operações de
leitura necessárias pra buscar candles. Nunca chama buy/sell_option.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime

from pyquotex.stable_api import Quotex

from . import config

logger = logging.getLogger(__name__)

# get_candles() (modo "rápido") só devolve candles próximos do momento
# atual — testado na prática: mesmo pedindo offset de 24h, a resposta não
# alcança velas de horas atrás. Acima desse limiar, usa
# get_historical_candles() (mais lento, faz paginação real).
RECENT_CANDLE_THRESHOLD_SECONDS = 15 * 60


def _otp_callback(prompt: str) -> str:
    """Devolve o PIN de verificação vindo de QUOTEX_OTP_CODE — sem isso,
    pyquotex cairia em input() e travaria (EOFError) num container sem
    terminal interativo.
    """
    if not config.QUOTEX_OTP_CODE:
        raise RuntimeError(
            "Quotex pediu um código PIN de verificação (enviado por e-mail) "
            "e QUOTEX_OTP_CODE não está definido. Defina essa variável de "
            "ambiente com o código recebido e reinicie o serviço."
        )
    logger.info("Usando QUOTEX_OTP_CODE para responder ao prompt: %s", prompt)
    return config.QUOTEX_OTP_CODE


class QuotexReadOnlyClient:
    def __init__(self) -> None:
        self._client = Quotex(
            email=config.QUOTEX_EMAIL,
            password=config.QUOTEX_PASSWORD,
            lang="pt",
            on_otp_callback=_otp_callback,
        )
        self._connected = False
        # cache por (asset, period): resultado da última busca histórica,
        # pra não repetir a busca cara 3x por sinal (entrada/r1/r2 caem
        # quase sempre dentro da mesma janela de tempo).
        self._historical_cache: dict[tuple[str, int], list[dict]] = {}

    async def connect(self) -> None:
        if config.ACCOUNT_MODE == "PRACTICE":
            self._client.set_account_mode("PRACTICE")

        check, message = await self._client.connect()
        if not check:
            raise RuntimeError(f"Falha ao conectar na Quotex: {message}")
        self._connected = True
        logger.info("Conectado na Quotex (modo=%s)", config.ACCOUNT_MODE)

    async def ensure_connected(self) -> None:
        if not self._connected or not await self._client.check_connect():
            await self.connect()

    async def get_candle_at(self, asset: str, period_seconds: int, open_time: datetime) -> dict | None:
        """Busca o candle cujo horário de abertura é `open_time`, no par
        `asset` e período `period_seconds`. Retorna None se a vela ainda
        não fechou/não está disponível.
        """
        await self.ensure_connected()

        target_ts = int(open_time.timestamp())
        age_seconds = time.time() - target_ts

        if age_seconds <= RECENT_CANDLE_THRESHOLD_SECONDS:
            candles = await self._client.get_candles(
                asset,
                open_time.timestamp() + period_seconds,
                offset=period_seconds * 2,
                period=period_seconds,
            )
        else:
            candles = await self._get_historical_candles_cached(asset, period_seconds, age_seconds)

        if not candles:
            return None

        for candle in candles:
            if int(candle["time"]) == target_ts:
                return candle
        return None

    async def _get_historical_candles_cached(
        self, asset: str, period_seconds: int, age_seconds: float
    ) -> list[dict]:
        cache_key = (asset, period_seconds)
        cached = self._historical_cache.get(cache_key)
        if cached is not None:
            oldest_cached_age = time.time() - cached[0]["time"] if cached else 0
            if oldest_cached_age >= age_seconds:
                return cached

        # margem de 1h além do necessário, pra cobrir r1/r2 do mesmo sinal
        # (que caem em janelas ligeiramente mais recentes) sem nova busca.
        amount_of_seconds = int(age_seconds) + 3600
        candles = await self._client.get_historical_candles(
            asset, amount_of_seconds, period_seconds, max_workers=3
        )
        self._historical_cache[cache_key] = candles
        return candles

    async def close(self) -> None:
        await self._client.close()
        self._connected = False
