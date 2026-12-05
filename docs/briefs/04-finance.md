# Brief: Finance agent

Paste this whole file, plus `00-shared-contract.md`, into your chat. Build
only this agent.

## Your job in one line

Keep the books from orders and payments, know the margin on everything,
watch cash tied in COD, catch underpricing, and say whether a reorder is
affordable. You never move money.

## Runs on

`TICKS = {"day"}`. Fourth in order, after Inventory.

## Settings you read

| key | default |
|---|---|
| `finance.week_start` | monday |
| `finance.margin_alert_pct` | 20 |
| `finance.cod_pending_alert` | 15000 |
| `finance.expense_categories` | fabric, packaging, courier, ads, tailoring, purchase, other |
| `finance.include_delivery_in_revenue` | false |
| `finance.underpricing_rule` | `{no_bargain_weeks: 3, margin_below_pct: 25}` |
| `finance.reorder_affordability_buffer` | 5000 |
| `shop.delivery_fee` | 200 |

## Behaviour per day tick

1. **Ledger from orders** (idempotent by `ref_type="order", ref_id`):
   on first sight of a confirmed order write `sale` = subtotal, `cogs` =
   Σ qty × product.cost, `delivery_fee` = fee (revenue only if the setting
   says so), `discount` if any. On `paid_day` set, nothing new (sale already
   recorded; cash recognition below). On `cancelled`/`refused`, write
   reversing entries once.
2. **Expenses**: owner-entered rows in `expenses` become `expense` ledger
   lines once; classify free-text category into `finance.expense_categories`
   with `ctx.llm.json(model="fast")` when missing.
3. **Cash on hand** = Σ sale(paid orders) + delivery_fee(if counted) −
   Σ cogs(paid orders) − Σ expense − Σ refund. Document the formula in the
   audit reason.
4. **COD pending** = Σ total of orders with payment_method COD and status in
   {confirmed, packed, shipped, delivered}; aging buckets 0–2, 3–5, 6+ days.
   If pending ≥ `cod_pending_alert` → escalation `cod_pending_high`.
5. **Margin per product** over last 30 days = (sale − cogs) / sale; alert
   list where margin < `margin_alert_pct`.
6. **Underpricing**: product with margin < `margin_below_pct` AND no
   `bargain`-classified event mentioning it in `no_bargain_weeks` weeks →
   suggestion `{product, current_price, suggested_price (margin 35%),
   reason}`.
7. **Reorder affordability**: read `settings["inventory.recommendations"]`;
   for each, `affordable = cash_on_hand − buffer ≥ total_cost`; annotate and
   write back to `settings["finance.reorder_notes"]` =
   `[{product_id, affordable, cash_after, note}]` with note like "Affordable;
   Rs 18,000 is still pending in COD".
8. **P&L**: write `settings["finance.summary"]` = `{today:{revenue,cogs,
   expenses,profit}, week_to_date:{...}, month_to_date:{...}, cod_pending,
   cod_aging, margin_alerts, underpricing, cash_on_hand}`.
9. Audit everything with amounts in the reason.

## Tests (`tests/test_finance.py`)

1. `test_sale_and_cogs_written_once_per_order` (rerun → no duplicates).
2. `test_delivery_fee_excluded_from_revenue_by_default`.
3. `test_cancelled_order_reverses_once`.
4. `test_cod_pending_and_alert`.
5. `test_margin_alert_below_threshold`.
6. `test_underpricing_suggestion_when_no_bargaining`.
7. `test_reorder_affordability_uses_buffer` (cash 20,000, buffer 5,000,
   cost 16,000 → not affordable).
8. `test_summary_week_to_date_respects_week_start`.

## Done when

Shared definition of done, plus: on demo day 7 the summary shows weekly
revenue, a margin alert for the underpriced kurta, and the Blue M reorder
annotated with an affordability note.
