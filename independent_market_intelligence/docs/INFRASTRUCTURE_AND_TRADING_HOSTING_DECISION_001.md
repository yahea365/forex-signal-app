# IMI Infrastructure and Automated Trading Hosting Decision 001

Date: 2026-12-21
Status: PROVISIONAL — procurement not approved; no server ordered or deployed.

## Purpose

Record the hosting requirements for the independent **Independent Market Intelligence — Autonomous Quantitative Research Lab (IMI)** project and its possible future MetaTrader / Expert Advisor integration. This record is planning-only. It does not authorize deployment, broker connection, order routing, or live trading.

## Isolation and scope

- IMI remains independent of ELIA QUANT, ELIA98, YK65, and their production services.
- Do not change, merge, deploy, or attach this work to existing ELIA services or Railway projects.
- The current IMI GitHub work remains on the existing Draft PR #15 / branch `independent-market-intelligence/bootstrap`; physical repository separation remains an outstanding prerequisite before production release.
- No credentials, SSH private keys, broker passwords, API secrets, or payment details may be committed to Git.

## Workload requirements

### IMI research organization
- Linux is preferred for the Python/API/research services, container workloads, scheduling, and PostgreSQL.
- Initial practical target: at least 4 vCPU and 8 GB RAM for a limited pilot; 16 GB RAM or more is preferable when multiple research workers, data processing, and backtests run concurrently.
- SSD/NVMe storage, persistent disk, automated backups, monitoring, firewall controls, SSH key access, and a documented recovery process are required.
- Resource needs must be measured under representative workloads before production sizing is approved.

### MetaTrader and automated execution
- MetaTrader 4/5 desktop terminals and Expert Advisors should initially run on a supported Windows VPS/Windows Server environment for compatibility and operational simplicity.
- One terminal and a demo account are the initial test scope. Multiple terminals, chart histories, and EAs increase CPU/RAM requirements.
- Broker-server latency, packet loss, route stability, server location, and the broker's own VPS/location guidance must be measured; country alone is not sufficient to choose a location.
- Automated trading must remain demo-only until broker connectivity, symbol specifications, price/volume precision, order handling, reconnect behavior, risk limits, audit logs, and emergency stop have passed documented tests.
- No live order routing or real-money trading is authorized by this document.

## Architecture decision

A single low-cost 4 GB Windows VPS is **not approved as the full production host** for both the IMI research organization and MetaTrader automation. Windows consumes a material share of memory, while research workers, databases, and backtests compete for the same resources.

Preferred target architecture:
1. A Linux research node for IMI API, research workers, PostgreSQL, and monitoring.
2. A separate Windows VPS for MT4/MT5 terminals and EAs.
3. A narrow, authenticated, encrypted interface between the two nodes, with least-privilege credentials and explicit order/risk controls.

If the initial budget forces a single machine, it may only be treated as a constrained proof-of-connectivity/demo pilot, not as the production organization. Do not promise full eight-engine parallel research or reliable live trading on a 4 GB instance.

## Budget and procurement constraints

- User's initial recurring budget ceiling: USD 5/month, paid in Iranian rial through a verifiable domestic payment gateway.
- The ceiling must include recurring renewal price, VAT/fees, Windows licensing (if applicable), IPv4, traffic, backups, and any mandatory add-ons. A promotional first-month price is not sufficient.
- A plan above the ceiling must be presented as an explicit budget exception, never silently selected.
- Prefer monthly billing for the first month. Do not commit to annual prepayment until provider identity, refund policy, service quality, and renewal price have been checked.
- Require written confirmation of virtualization, CPU allocation/sharing, RAM guarantee, storage type, datacenter city, IPv4, traffic/fair-use policy, DDoS/network policy, backup terms, support response, SLA, upgrade path, and refund terms.

## Vendor evaluation status

- Azaresys/Azarsys and other Iranian-reseller options mentioned during preliminary discussion are **leads only**, not verified recommendations or approved suppliers.
- Previously quoted prices and specifications have not been independently validated end-to-end at checkout. Do not treat them as current guaranteed offers.
- No provider has yet passed the procurement gate. The selected vendor must be checked against official product pages and written support responses, and payment must be made only through a verified official checkout.
- A provider's advertised 10 Gbps port does not mean the VPS receives dedicated 10 Gbps throughput. Likewise, "unlimited traffic" and "dedicated CPU" require contractual clarification.

## Mandatory acceptance gates before purchase

1. Confirm the exact product URL, provider legal identity/contact details, datacenter city, OS options, and final recurring price in IRR.
2. Obtain written answers on guaranteed RAM, vCPU sharing/dedication, CPU model/limits, NVMe/SSD, traffic/fair use, IPv4, backups, SLA, support, refund, and upgrade terms.
3. Confirm Windows licensing and MT4/MT5/EA policy for any Windows VPS.
4. Confirm the broker's server location and measure latency from a test endpoint where possible.
5. Verify the domestic payment gateway belongs to the provider's official domain and the invoice names the provider.
6. Start with a monthly, cancellable pilot; do not pay until the above checks pass.
7. After provisioning, test SSH/RDP, reboot persistence, disk I/O, CPU/RAM under load, network loss/latency, backup restore, and monitoring.
8. Keep MetaTrader in demo mode and test kill-switch, max daily loss, max exposure, duplicate-order prevention, reconnect, and full audit trail.

## Current decision

**No vendor or VPS plan is approved for purchase yet.** The 4 GB Windows VPS previously discussed may be suitable only for a small MT5/demo and lightweight-service pilot, subject to verification. It is not approved to host the full IMI research organization and production automated trading together.

The 8 GB Windows option previously discussed is also not approved until its current availability, final recurring IRR price, Windows license, storage, and performance claims are verified. It may still be insufficient for the full research workload.

Next step: complete vendor due diligence and choose either (a) a constrained demo pilot within the USD 5 ceiling, or (b) a separately budgeted two-node architecture for serious IMI research plus MetaTrader automation.

## Safety state

- IMI research remains research-only.
- External AI/data providers: not connected unless separately verified and authorized.
- Broker: not connected.
- MetaTrader: not provisioned.
- Trading: disabled; no live orders.
- No deployment, payment, merge, or changes to ELIA QUANT / ELIA98 / YK65 were performed.
