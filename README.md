# quotex-checker

Serviço Python separado do app Next.js. Só **lê** candles públicos da
Quotex (via [pyquotex](https://github.com/cleitonleonel/pyquotex)) para
descobrir o resultado de cada sinal já publicado no feed — **não entra em
nenhuma operação**, não usa `buy()`, não mexe em saldo.

## Como decide o resultado

Pra um sinal `M5;GBPAUD;00:05;CALL`:

1. Espera a vela das 00:05 (a "entrada") fechar e busca esse candle.
2. Compara `close` vs `open` dessa vela: fechou pra cima → cor CALL;
   fechou pra baixo → cor PUT.
   - Cor bate com a direção do sinal → **WIN na entrada**.
   - Não bate → repete o processo pra vela seguinte (00:10 = gale 1).
3. Se não bateu na entrada nem no gale 1, checa a vela de 00:15 (gale 2).
   Bate → **WIN no gale 2**. Não bate → **LOSS** (encerra no gale 2).

Cada timeframe (M1, M5, M15, ...) usa esse mesmo período pra calcular os
horários de entrada/gale1/gale2 (ex: M5 → +5min cada etapa).

## Autenticação

A Quotex não expõe candles sem uma sessão WebSocket autenticada — por
isso ainda é necessário login (email/senha) de uma conta, mesmo sendo só
leitura. **Use uma conta demo** (`ACCOUNT_MODE=PRACTICE` no `.env`); o
serviço nunca chama `buy`/`sell_option`/`change_account` para operar.

## Setup local (dev)

```bash
cd quotex-checker
python -m venv .venv
./.venv/Scripts/pip install -r requirements.txt   # Windows
# .venv/bin/pip install -r requirements.txt       # Linux/Mac
cp .env.example .env
# preencha QUOTEX_EMAIL, QUOTEX_PASSWORD, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY
./.venv/Scripts/python -m checker.main
```

Roda em loop contínuo: a cada `POLL_INTERVAL_SECONDS` (padrão 20s),
busca em `signals` os sinais do dia que ainda não têm linha em
`signal_results`, e cujo horário de gale2 já deveria ter fechado (com
uma margem de segurança), calcula o resultado e grava.

## Deploy contínuo (Easypanel)

O app Next.js roda na Vercel, mas Vercel não roda processos de longa
duração — este serviço precisa de um lugar que fique rodando 24/7. Usa o
mesmo VPS/Easypanel que já existe, como um app separado (Docker):

1. No Easypanel, criar um novo **App** → tipo **Dockerfile** (ou "From
   Git Repository" apontando pra este repo, com **Build path**
   `quotex-checker/` e **Dockerfile path** `quotex-checker/Dockerfile`).
2. Em **Environment Variables**, definir:
   - `QUOTEX_EMAIL`, `QUOTEX_PASSWORD` — conta demo, só leitura.
   - `ACCOUNT_MODE=PRACTICE`
   - `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` — mesmos do app Next.js
     (ver Environment Variables do projeto na Vercel).
   - `POLL_INTERVAL_SECONDS=20` (ou outro valor).
   - `CANDLE_CLOSE_MARGIN_SECONDS=5`
3. **Restart Policy**: `Always` — a conexão WebSocket pode cair por
   instabilidade de rede; o processo Python não tenta se auto-recuperar
   de uma queda total, conta com o orquestrador reiniciar o container.
4. Sem porta HTTP exposta: este serviço não serve requisições, só roda
   o loop em background. Não precisa de domínio nem proxy.
5. Deploy. Ver os logs no próprio Easypanel — cada linha `Sinal ... =>
   win/loss (...)` é um resultado gravado com sucesso.

## Estrutura

```
checker/
  main.py        loop principal
  quotex_client.py   wrapper fino sobre o Quotex (connect, get_candles)
  candles.py     calcula horários de entrada/gale1/gale2 e decide win/loss
  supabase_client.py  busca sinais pendentes e grava signal_results
  config.py      variáveis de ambiente
```
