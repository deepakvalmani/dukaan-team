# Brief: Inventory agent

Paste this whole file, plus `00-shared-contract.md`, into your chat. Build
only this agent.

## Your job in one line

Keep stock true, learn how fast each variant sells, warn before stock-outs,
and recommend reorders. You never place orders.

## Runs on

`TICKS = {"day"}`. Third in order.

## Settings you read

| key | default |
|---|---|
| `inventory.default_reorder_point` | 3 |
| `inventory.velocity_window_days` | 14 |
| `inventory.weekday_weighting` | true |
| `inventory.stockout_warning_days` | 3 |
| `inventory.track_variants` | true |
| `inventory.oversell_behaviour` | block_confirm |
| `shop.business_hours` (for weekday of `day`: day 1 = Monday) | |

## Behaviour per day tick

1. **Deduct**: for every order with status in {confirmed, packed, shipped,
   delivered, paid} not yet deducted (check audit for action `deduct` with
   that order id, or a `deducted` flag the Store exposes), `adjust_stock(
   product_id, -qty, day, reason="order #id")`. Cancelled/refused orders
   that were deducted get stock back once.
2. **Receive**: expenses with category `purchase` and `receipt_json.items`
   increase stock once (same idempotency rule).
3. **Velocity** per product/variant: units sold per day over the last
   `velocity_window_days`; if `weekday_weighting`, compute a multiplier per
   weekday from the shop's own history (default 1.0 until ≥ 2 weeks of
   data), and the forecast for the next N days uses those multipliers.
4. **Days to stock-out** = stock / forecast daily rate (∞ if rate 0).
5. **Recommendations**: for products with days_to_stockout ≤
   `stockout_warning_days` or stock ≤ `reorder_point`: `{product_id, name,
   variant, stock, days_to_stockout, suggested_qty, supplier_id, unit_cost,
   total_cost, reason}` where `suggested_qty` covers 14 days of forecast
   minus stock, rounded up to the supplier pack size if present (default 1).
   Write the list to `settings["inventory.recommendations"]` with
   `set_setting(..., reason="day N recompute")`, replacing the previous list.
6. **Oversell check**: any confirmed order whose items exceed stock → flag
   kind `dispute`, severity medium, evidence = order id and shortfall.
7. **Patterns** for the brief: write `settings["inventory.patterns"]` =
   `{top_variant, weekday_multipliers, fastest_stockout}`.
8. Audit each deduction, each recommendation list, each oversell flag.
9. No LLM call is required for the core; you may use `ctx.llm.json(model=
   "fast")` only to phrase the human reason strings, and tests must pass
   with `FakeLLM` returning any text.

## Tests (`tests/test_inventory.py`)

1. `test_deducts_confirmed_orders_once` (run twice → single deduction).
2. `test_cancelled_order_restores_stock_once`.
3. `test_velocity_without_weighting` (7 units over 14 days → 0.5/day).
4. `test_weekday_weighting_defaults_to_one_with_little_data`.
5. `test_recommendation_when_days_to_stockout_below_warning` (stock 2,
   rate 1/day, warning 3 → recommended, suggested_qty ≥ 12).
6. `test_no_recommendation_when_healthy`.
7. `test_oversell_flag_created`.
8. `test_recommendations_replace_previous_list`.

## Done when

Shared definition of done, plus: on demo data Blue Lawn M is recommended for
reorder on day 5 with a readable reason.
