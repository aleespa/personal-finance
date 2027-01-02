# Changelog

What changes in each version, newest first. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[Semantic Versioning](https://semver.org/). Each version is a git tag, such as `v0.1.0`.

## [Unreleased]

### Changed

- The demo workbook's latest balances are digits of mathematical constants, so it's plain the
  figures are illustrative.

### Fixed

- The version picker shows dates day first, like History.
- The `Dashboard` and `Manage` buttons in the side menu look like the rest of the menu.
- Total unrealized gains leave out holdings without a market price, whose gain is unknown, and
  say how many. When no holding has one, the total is `Unknown`. The exported CSV leaves those
  gains blank.

## [0.1.1] - 2027-01-02

### Added

- A [user guide](docs/user-guide.md), with pictures of the demo data.

### Fixed

- The label of the version picker is no longer cut off.
- Dates in History and the Books list show the day first.

## [0.1.0] - 2027-01-02

The first version.

### Added

- **Books:** accounts, balances and investments kept in Postgres, created from an Excel
  workbook or empty. Every change is a version you can go back to look at, and the latest
  one can be undone. A Book can be downloaded as a backup and restored.
- **Dashboard:** Overview, Banks, Accounts and Investments pages with interactive charts,
  in light and dark themes.
- **Investments:** holdings valued at daily market prices, with realized and unrealized
  gains, dividends, and performance compared between holdings or with a benchmark.
- **Currencies:** accounts in pounds, US dollars, euros or Mexican pesos, with totals
  converted to pounds at each day's rate.
- **Editing:** accounts, entries, trades, tickers, and bank names and colours.
- **Coverage:** which periods each account has complete data for, with gaps and accounts
  that are behind shown on a timeline.
- **Importers:** bank and broker files read by Python scripts kept in the Book, with a
  trial run that lists problems, a preview before saving, and a prompt to have an AI
  assistant write the script.
- **Users:** sign-in, with each Book visible only to its owner.
- **Server install:** Docker Compose setup with daily database dumps.

[Unreleased]: https://github.com/aleespa/personal-finance/compare/v0.1.1...development
[0.1.1]: https://github.com/aleespa/personal-finance/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/aleespa/personal-finance/releases/tag/v0.1.0
