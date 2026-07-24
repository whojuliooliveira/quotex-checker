FROM python:3.12-slim

WORKDIR /app

# git é necessário: pyquotex é instalado direto do GitHub (não tem release
# no PyPI ainda).
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY checker/ ./checker/

# roda como processo de longa duração — reinicia sozinho (ver
# restart_policy no Easypanel) se cair por instabilidade de rede/websocket.
CMD ["python", "-m", "checker.main"]
