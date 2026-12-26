# IMI completion sequence — PR70 + Subframe + Figma + Qwen

Date: 2026-12-26
Target branch: `independent-market-intelligence/bootstrap`

## Required execution order

1. Start from merged PR #70 (`b40f30e8cf609f6fb0d12cf3fc6eede80171a95b`) and verify its tests and source changes on the target branch.
2. Treat the Subframe IMI workspace `45a22b3b84e4` as the visual source of truth. Its current screens include Command Dashboard, Executive Preview, Chief Review Room, Division Command, Signals & Market Intelligence, Invention & Quality Office, Paper Trading Desk, Settings & Themes, Launcher Identity & Updates, and the Ollama Fifth Family AI Advisory Hub.
3. Use Figma for design QA/reference and code handoff; do not mark Figma-to-app implementation complete until the target file/node is identified and the implementation is actually ported.
4. Port the approved visual system and page navigation into the actual IMI Android/WebView and web terminal code, not just into design previews. Wire controls to existing APIs and show explicit NOT VERIFIED/NO DATA states instead of fake market data.
5. Build and verify the Android APK and browser UI, run repository tests, install/deploy to the VPS through the dedicated GitHub Runner, and verify health, app commit/version, service logs, and smoke tests.
6. Only after these steps, run the complete Qwen2.5-Coder:3B audit against the exact deployed/source commit and store its full findings report for the Chief.

## Organizational contract

- Five independent signal families: SCALP, SWING, MULTI-DAY, FUTURE TURNING POINT, and OLLAMA AI.
- Ollama AI independently analyzes and submits candidates for all four signal types directly to the Chief. Chief approval converts an AI candidate into a confirmed output carrying the `AI` index. Ollama is also a cross-organization adviser to all managers, tools, scanners, analyzers, research/invention and quality functions.
- Qwen is exclusively the Chief's Senior Chief Advisor and independent full-software auditor. Qwen is not a signal family and does not advise every department directly.
- Chief retains final decision authority. AI cannot independently publish signals, change code/configuration, or execute live trades.
- Live trading remains disabled; no synthetic market data or unverified performance claims.

## Release gate / status tracking

This file records the required release sequence; it is not itself proof of completion. Mark each gate only with actual CI/VPS/device evidence. Subframe designs are available, but a design preview alone is not Android/WebView integration. Figma design/code handoff, Android build/install/device cold-start, VPS deployment/health, and the Qwen runtime audit must each have separate receipts before calling the full release complete.