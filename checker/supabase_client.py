"""Busca sinais pendentes de checar e grava o resultado calculado.

Usa a service role key do mesmo projeto Supabase do app Next.js —
ignora RLS, então este serviço nunca deve rodar em código client-side.
"""
from __future__ import annotations

from datetime import datetime, timezone

from supabase import Client, create_client

from . import config


def get_client() -> Client:
    return create_client(config.SUPABASE_URL, config.SUPABASE_SERVICE_ROLE_KEY)


def fetch_pending_signals(client: Client, day: str) -> list[dict]:
    """Sinais do dia informado que ainda não têm linha em signal_results."""
    response = (
        client.table("signals")
        .select("*, signal_days!inner(day), result:signal_results(id)")
        .eq("signal_days.day", day)
        .execute()
    )
    return [row for row in response.data if not row.get("result")]


def save_result(client: Client, signal_id: str, result: str, gale_level: str) -> None:
    client.table("signal_results").insert(
        {
            "signal_id": signal_id,
            "result": result,
            "gale_level": gale_level,
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }
    ).execute()
