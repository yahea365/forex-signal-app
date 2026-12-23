# IMI Android terminal

Independent Android package: `app.imi.market` — kept separate from ELIA QUANT and ELIA 98.

## What the app connects to

The APK is a secure Android WebView client for the IMI backend terminal. It is not an offline mockup and does not bundle a fake market feed. On first launch enter the public HTTPS origin of the IMI backend (origin only, no path or credentials). The origin is saved in app preferences and can be changed from the app menu.

The professional Persian terminal includes overview, live quotes, signal cards, market charts, DXY, news, signal audit, paper-trading ledger, and research reports. The backend/API token is entered in the terminal sign-in field and is not embedded in the APK.

Signal plans must come from verified provider snapshots with adequate, fresh OHLC history. The rule-based engine derives direction, entry, ATR-based stop and three targets; if data is absent, stale, malformed, or the setup does not pass its conditions, it returns NO_SIGNAL. These are technical research candidates, not a statistically proven win-rate claim. Forward evaluation must include spread, commission, slippage and swap.

The live quote page uses the read-only BiQuote adapter and labels stale/closed states. It never fabricates candles or prices. Research candidates and external AI reviews remain advisory/research-only. Broker connection, order routing, live trading, and automatic trading are disabled.

## Build

Use Java 17, Android SDK 35, and Gradle 8.9:

`gradle --no-daemon assembleDebug`

The GitHub Actions workflow `Build standalone IMI Android APK` builds, verifies package identity/signature, and uploads an installable debug APK artifact.

## First connection from the VPS

After the Cloudflare Quick Tunnel workflow succeeds, the VPS stores private connection details in `~/.config/imi/connection.txt`. On the VPS account `imi-runner`, read it with `cat ~/.config/imi/connection.txt` in Termius. Copy `SERVER_URL` into the app's server-origin prompt and `API_TOKEN` into the terminal sign-in field. The file is mode 600 and is not published in GitHub Actions logs or artifacts.

Cloudflare Quick Tunnel uses a temporary hostname. If the VPS/session is restarted, the hostname may rotate; read the connection file again and update the app's server origin.
