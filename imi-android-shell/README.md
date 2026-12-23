# IMI Android shell

Independent Android package: `app.imi.market`.

On first launch, enter the public HTTPS origin of the IMI backend (origin only, no path or credentials). The address is stored in app preferences and can be changed by opening the app menu. The terminal itself prompts for the IMI API bearer token; do not embed the token in the APK.

The app is a WebView client for the IMI professional terminal. It is not the ELIA QUANT or ELIA 98 app. Trading and broker execution remain disabled; paper/research outputs are not live orders.

Build with Java 17, Android SDK 35, and Gradle 8.9:
`gradle --no-daemon assembleDebug`.
