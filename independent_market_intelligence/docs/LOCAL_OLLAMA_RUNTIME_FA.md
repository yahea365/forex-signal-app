# IMI Local Ollama Runtime (Research-only)

## Scope and safety
This is an optional local inference runtime for the independent IMI project. It does
not connect to ELIA QUANT, ELIA98, YK65, MT4, MT5, Alpari, or any live trading account.
The adapter is not wired into signal emission and does not turn model output into an
operational decision. It returns a research review with explicit limitations.

## Resource profile
The known VPS profile is CPU-only with 3 vCPU and about 5.8 GiB RAM. The optional
Compose overlay limits Ollama to 2 CPU and 3 GiB RAM. Begin with the small
`qwen2.5:1.5b` model; do not attempt multiple concurrent models. Model quality and
runtime latency must be measured on the actual host before any broader use.

## Deployment
1. Confirm the host has adequate free disk and memory. Do not reboot or upgrade the OS
   as part of this setup.
2. In `independent_market_intelligence`, create the normal production `.env` from
   `.env.example`; generate unique IMI API and Chief review tokens. Never commit secrets.
3. Start the optional overlay:
   `docker compose -f compose.yaml -f compose.ollama.yaml up -d --build`
4. Pull the initial model:
   `docker compose -f compose.yaml -f compose.ollama.yaml exec ollama ollama pull qwen2.5:1.5b`
5. Verify only the private Compose network can reach Ollama:
   `docker compose -f compose.yaml -f compose.ollama.yaml exec imi python -c "from app.research.local_model_client import LocalModelConfig; print(LocalModelConfig.from_env())"`
6. Run tests before enabling any research workflow:
   `docker compose -f compose.yaml -f compose.ollama.yaml exec imi pytest -q`

The model endpoint is not published to the host network. No external fallback is attempted.
The adapter requires a server-built manifest with a request hash and validates the
returned JSON contract. Provider credentials are not needed for Ollama.

## Current limitation
The adapter is intentionally an isolated capability. A separately reviewed integration
step is required before an IMI research coordinator can call it. This change does not
claim that Ollama is installed or running on the VPS.
