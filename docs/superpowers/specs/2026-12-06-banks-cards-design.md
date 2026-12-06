# Banks page as cards (short design)

Approved 2026-12-06 (mockup variant B, `.superpowers/brainstorm/.../banks-cards.html`).

## Intent
The Banks page shows one card per bank instead of a table: where the money sits, bank by bank,
with each bank's accounts.

## Approaches
- **Chosen (B): bank card with its accounts.** Header (colour dot, name, ⋮ menu), balance, change
  vs a year ago, a bar with the bank's share of the total, its accounts with balances, the
  account count and a "View accounts" link to the Accounts page.
- Rejected (A): name, balance and count only; the user wanted the accounts on the card.

## Design
- Backend `GET .../banks`: each row gains `share` (the bank's balance over the sum of the positive
  bank balances; null when the bank's balance is not positive) and `account_list`
  (`[{id, balance, closed}]`, the bank's accounts in Manage-accounts order; `balance` null for an
  account without entries). Existing fields stay.
- Cards in a responsive grid (min 260px), largest balance first; "No bank" and banks without
  data last. A coloured strip on the left in the bank's colour; negative balances in the error
  colour; closed accounts muted with "(closed)".
- Editing (latest version, not "No bank"): the dot opens the colour dialog; the ⋮ menu has
  "Change colour" and "Rename" (inline name field in the card header, Enter saves, Escape
  cancels). The duplicate-colour warning shows on the card. Past versions: no dot button, no menu.
- First entry and transaction counts are no longer shown.

## Left to the builder
Tests, styling details within the app's Material theme.
