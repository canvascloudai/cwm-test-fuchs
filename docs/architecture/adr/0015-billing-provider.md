# ADR-0015: Stripe Billing behind a BillingProvider port

* **Status**: Proposed (Q-11)
* **Date**: 2026-11-30

## Context
International B2B subscriptions with metered AI usage, EU VAT, invoices, dunning; ADPILOT never handles ad spend.

## Decision
Stripe Billing + Stripe Tax; ADPILOT mirrors subscriptions/invoices and owns entitlements and usage metering; integration through a `BillingProvider` port and signed webhooks.

## Alternatives considered
* Paddle (Merchant of Record): offloads VAT liability, higher fees, less flexibility in metering.
* Chargebee/Recurly on top of a gateway: extra layer not needed initially.
* Build invoicing in-house: rejected (tax/legal complexity).

## Consequences
* + Fast, well-documented, metered billing support.
* − ADPILOT is seller of record → VAT obligations (Stripe Tax helps; accounting process required).
