import os

from dotenv import load_dotenv

load_dotenv()


def _require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Variável de ambiente obrigatória não definida: {name}")
    return value


QUOTEX_EMAIL = _require("QUOTEX_EMAIL")
QUOTEX_PASSWORD = _require("QUOTEX_PASSWORD")
ACCOUNT_MODE = os.environ.get("ACCOUNT_MODE", "PRACTICE")

SUPABASE_URL = _require("SUPABASE_URL")
SUPABASE_SERVICE_ROLE_KEY = _require("SUPABASE_SERVICE_ROLE_KEY")

POLL_INTERVAL_SECONDS = int(os.environ.get("POLL_INTERVAL_SECONDS", "20"))
CANDLE_CLOSE_MARGIN_SECONDS = int(os.environ.get("CANDLE_CLOSE_MARGIN_SECONDS", "5"))

# Código de verificação (PIN) enviado por e-mail pela Quotex quando ela
# não reconhece o servidor/IP de onde o login está vindo. Só é necessário
# na primeira conexão de um ambiente novo — depois disso a sessão fica
# salva (session.json) e login algum novo PIN é pedido. Sem terminal
# interativo dentro do container, precisa vir por variável de ambiente.
QUOTEX_OTP_CODE = os.environ.get("QUOTEX_OTP_CODE")
