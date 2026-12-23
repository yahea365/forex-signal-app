# IMI Android shell

Independent Android package: `app.imi.market`.

- App identity is separate from ELIA QUANT and ELIA 98.
- On first launch, enter the public HTTPS origin of the IMI backend (origin only, no path or credentials).
- The address is stored in app preferences and can be changed from the app menu.
- The professional terminal requests the IMI API bearer token in its own sign-in field. The token is not embedded in the APK.
- The live quote page uses the read-only BiQuote adapter. It displays stale/closed states and never invents prices.
- Research candidates and external AI reviews remain advisory/research-only. No broker connection, real orders, or live trading is enabled.

Build with Java 17, Android SDK 35, and Gradle 8.9:
`gradle --no-daemon assembleDebug`.

## First connection from the VPS

After the Cloudflare Quick Tunnel workflow succeeds, the VPS stores the private connection details in:

`~/.config/imi/connection.txt`

On the VPS account `imi-runner`, run `cat ~/.config/imi/connection.txt` in Termius. Copy `SERVER_URL` into the app's server-origin prompt and `API_TOKEN` into the terminal sign-in field. This file is mode 600 and is not published in GitHub Actions logs or artifacts.

Cloudflare Quick Tunnel uses a temporary hostname. If the VPS/session is restarted, the hostname may rotate; read the connection file again and update the app's server origin.
