# Web

The Angular UI of the Personal Finance Dashboard. Setup, running and development are described in the [main README](../README.md).

It needs Node 24 (`.node-version`); with fnm on Windows, run npm through it, e.g. `fnm exec --using=24 -- npm.cmd start`.

```bash
npm ci                    # install
npm start                 # dev server on http://localhost:4200, proxies /api to :8000
npm run build             # build into dist/web/browser, served by `uv run personal-finance`
npx ng test --watch=false # unit tests (Vitest)
```
