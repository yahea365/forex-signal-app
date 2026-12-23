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
