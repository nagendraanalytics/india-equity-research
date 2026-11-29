# Deployment plan: GitHub -> GitHub Actions -> Argo CD -> Hetzner VPS

Status: step 1 (GitHub) ready. Steps 2-4 are not built yet.

## Decisions taken (change any of them)
- Private GitHub repo only. The history holds no secrets (scanned) and `data/` is git-ignored.
- Access: only the owner. No public port to the API (it has no login and its re-run endpoint
  changes state). The dashboard is reached through a private tunnel (Tailscale) or a login proxy.
- One small Kubernetes (k3s) node on Hetzner, managed by Argo CD from a `deploy/` folder in the repo.
- Secrets (Groq key, Kite key/secret, DB password) never go in git: Kubernetes Secrets created
  by hand or sealed with SOPS/Sealed Secrets.

## Steps
1. GitHub: create private repo, push `master`. Add branch protection later.
2. GitHub Actions: on every push run the Python tests (Postgres+pgvector service) and the
   dashboard tests plus type check; on `master` build `api` and `dashboard` images and push to GHCR.
3. Containers and manifests: Dockerfile for the API/watcher (one image, two commands), Dockerfile
   for the dashboard, Kustomize manifests under `deploy/` (Postgres+pgvector StatefulSet with a
   volume, API, watcher, dashboard, a volume for `data/filings`).
4. Hetzner: create a server, install k3s and Argo CD, apply one Argo `Application` pointing at
   `deploy/`. After that a push to `master` deploys by itself.

## Open items that need your decision before step 3
- Filings are hand-downloaded PDFs. On the VPS they need an upload path (scp or a small upload
  page) into the filings volume.
- Zerodha login is interactive and expires at 6 AM IST daily; a server cannot do it unattended.
  Keep Kite prices on your PC and upload the price CSVs, or accept a manual daily login.
- Kite data is personal-use only; exchange site terms are still unverified. Review before any
  shared use.
- Groq free tier caps (200k tokens/day) apply on the server too.

## Migration note: algorithm library (alembic 0012)
Adds the `algo_scores` table and five nullable columns on `scorecards`
(`rules_long_score`, `rules_short_score`, `algo_long_score`, `algo_short_score`, `algo_weight`).
It is additive and reversible (`alembic downgrade 0011`). Run `alembic upgrade head` before starting the new API image.
Existing companies get algorithm scores on their next run. Keep `blend_weight: 0.0` until backtested.

## Getting code and data onto the server (GitHub flow)
* **Code and config: GitHub to server (pull).** Push from your Windows folder (`C:\projects\ier-clean`) to `master`. The
  release workflow builds the image and rewrites the tags in `deploy/k8s/kustomization.yaml`; Argo CD syncs `deploy/k8s`
  and rolls the pods. Check with `kubectl get pods -n ier` and `kubectl rollout status deploy/api -n ier`.
  The server never pushes to GitHub; that would need a deploy key on the server, so it is deferred until there is something
  small worth pushing.
* **Data stays off git.** Filings, price CSVs and the database live on the `ier-data` volume and in Postgres.
* **Filings from a home PC.** NSE returns HTTP 403 to the server for the filings listing, so the CronJobs
  `nse-filings-results` and `nse-filings-annual` are suspended. Instead, on your Windows PC (Python with
  `pip install httpx pyyaml`, repo folder as the current directory):
  ```
  set PYTHONPATH=src
  python -m ier.tools.nse_filings --isin HINDUNILVR=INE030A01027,ITC=INE154A01025,NESTLEIND=INE239A01024,BRITANNIA=INE216A01030,DABUR=INE016A01026,MARICO=INE196A01026 --out C:\filings
  scp -r C:\filings ier@2.29.197.65:~/
  ```
  Then on the server, stream the folder into the api pod's volume (no `tar` is needed inside the pod):
  ```
  tar -C ~/filings -cf - . | kubectl exec -i -n ier deploy/api -c api -- python -c "import sys,tarfile; tarfile.open(fileobj=sys.stdin.buffer, mode='r|').extractall('/app/data/filings')"
  ```
  Files already on the server are overwritten with identical copies; the watcher then queues the changed companies.
  The command prints `blocked` if NSE refuses your home connection too; then place the PDFs by hand.

## Hand-downloaded annual reports from NSE
NSE names its files like `AR_29588_DABUR_2025_2026_A_28311115_06072026183341.pdf`, which the pipeline ignores. Put them in
`data\filings\<ISIN>\` and rename them with (dry run first, then `--apply`; needs only Python, no packages):
```
set PYTHONPATH=src
python -m ier.tools.normalize_filings --root C:\projects\ier-clean\data\filings
python -m ier.tools.normalize_filings --root C:\projects\ier-clean\data\filings --apply
```
They become `annual_report__FY2026__2026-07-06.pdf` (FY = the second year in the NSE name, date = the filing date in it).

## Loading all companies of IT, Healthcare (Pharma) and FMCG, and market-cap classes

Migration 0013 adds `instruments.cap_class` (Large / Mid / Small). It applies on its own when the new
image starts (the API runs `alembic upgrade head`); if it does not, run it by hand.

1. **Company lists from NSE (UNVERIFIED file names; check NSE terms of use).** On the server, or on any
   machine that can reach `nsearchives.nseindia.com`:
   `python -m ier.tools.index_lists --out classification_nifty.csv`
   It writes the Nifty IT, Nifty Pharma and Nifty FMCG constituents under our sector names
   (Pharma goes into the existing Healthcare sector). If NSE blocks it, download the three CSVs by hand
   and pass them with `--from-file it=it.csv --from-file pharma=pharma.csv --from-file fmcg=fmcg.csv`.
2. `python -m ier.runtime load-classification classification_nifty.csv` (existing industries are kept).
3. New companies still need `listing_date` and `avg_daily_value` before `seed`/`plan` will include them
   (see the universe filter). Until that is computed automatically, set them by SQL as for FMCG.
4. `python -m ier.runtime seed "<macro sector>"` then `plan "<macro sector>"` for each sector.
5. **Market cap:** save AMFI's half-yearly "Categorization of Stocks" list as CSV (ISIN and
   Categorization columns) and run `python -m ier.runtime load-cap-class amfi.csv`. It prints any ISIN
   it does not know. Companies missing from the list show "Unclassified" on the dashboard.

**Automatic market-cap load.** `deploy/k8s/cap-class-load.yaml` is an Argo CD PostSync Job that loads
`config/cap_class_amfi_2026H1.csv` (AMFI Jan-Jun 2026, the 100 Large and 150 Mid ISINs) and sets Small on every
instrument still without a class. It runs after each sync and only writes `cap_class`. Check it with
`kubectl get jobs -n ier` (it deletes itself on success; on failure `kubectl logs -n ier job/cap-class-load`).
For the next half-yearly list, replace the CSV and the file name in the Job, then push.

## Adding every IT, Healthcare and FMCG company (including Mid and Small caps)

Order matters: a company only gets analysed once it is in the universe, which needs a real listing
date and an average daily traded value of at least 1 crore.

1. Build the classification from NSE's broad lists (Nifty 500 + Microcap 250, filtered to our three
   sectors by NSE industry): `python -m ier.tools.index_lists --broad --out classification_broad.csv`.
   If NSE blocks the download, save the two lists by hand and use
   `--from-file nifty500=PATH --from-file microcap250=PATH`. NSE file names are unverified.
2. `python -m ier.runtime load-classification classification_broad.csv`
3. `python -m ier.runtime load-cap-class config/cap_class_amfi_2026H1.csv --default-small`
4. `python -m ier.runtime nse-prices` (downloads daily prices for every company with an NSE code)
5. Download `EQUITY_L.csv` from nsearchives.nseindia.com (`/content/equities/EQUITY_L.csv`), then
   `python -m ier.runtime universe-stats --listing-file EQUITY_L.csv`
6. `python -m ier.runtime seed "<sector>"` and `plan "<sector>"` for each sector.

## Analysis runs in batches (spreads LLM use)
`plan` accepts `--cap Large|Mid|Small`, `--limit N` and `--skip-done`. Each call queues the next N companies
of that class that have not been queued before; the watcher then runs them. On the server:
```
kubectl exec -n ier deploy/api -c api -- python -m ier.runtime plan "Information Technology" --cap Large --limit 20 --skip-done
```
Repeat per sector, Large first, then Mid, then Small, waiting for the queue to drain (and checking for LLM
errors) between batches. Failed companies are retried by the next call.
