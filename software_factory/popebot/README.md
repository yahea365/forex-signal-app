# Popebot Telegram Factory adapter

This source snapshot tracks the live adapter module from:

`/home/imi-runner/popebot-imi/custom-event-handler/telegram-response.js`

Captured on 2027-01-01 after the natural-language Factory parser was deployed and its six on-host Node tests passed.

The active custom Telegram handler imports this module from `./telegram-response.js`. The Compose bind mount maps the host file to:

`/app/node_modules/thepopebot/lib/channels/telegram-response.js:ro`

The module has two responsibilities:
- collect only user-facing assistant text from Popebot's async stream, suppressing internal tool activity;
- normalize explicit Persian/English product-build, status and project-list requests into the existing `/factory` command registry.

No bot token, webhook secret, environment file, or runtime data is stored here. The source is tracked for reproducibility; this commit alone does not deploy it.
