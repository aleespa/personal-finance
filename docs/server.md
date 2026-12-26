# Running the app on a server

This installs the app on a small Linux server that only you can reach: Postgres, the app and nightly database dumps, all in Docker. Nothing is open to the internet. You reach the app through an SSH tunnel, or through a private network such as [Tailscale](https://tailscale.com/) if you also want it on your phone.

To run the app on your own computer instead, follow the [README](../README.md#installation).

## What you need

* A Linux server (Arm or x86) with about 2 GB of memory and 10 GB of disk, and SSH access to it. Building the app needs the most memory.
* [Docker Engine](https://docs.docker.com/engine/install/) with the Compose plugin on the server. If `docker` needs root there, put `sudo` before the commands below.
* A firewall that lets in SSH only. The app needs no open port.

## Install

On the server:

```bash
git clone <repository_url>
cd personal-finance
cp .env.server.example .env
chmod 600 .env
openssl rand -hex 24          # paste the result into .env as POSTGRES_PASSWORD
nano .env                     # also set TZ to your time zone
docker compose up -d --build  # the first build takes several minutes
docker compose exec app personal-finance users add <name>   # your account; asks for a password
```

`.env` tells Docker Compose to use `compose.server.yml`, so plain `docker compose` commands work from this folder.

Check it with `docker compose ps` (three services running) and `docker compose logs app`.

## Open the app

### With an SSH tunnel

On your computer:

```bash
ssh -N -L 8000:127.0.0.1:8000 <user>@<server>
```

Leave it running and open `http://localhost:8000`. If the app also runs on your computer, use another port for the tunnel, for example `-L 8001:127.0.0.1:8000`, and open that one.

To work on the UI, `npm start` in `web/` also works through the tunnel on port 8000: it sends API calls to port 8000 of your computer.

### With Tailscale

This gives the app an `https://` address that only your own devices can open.

1. Install Tailscale on the server and on your devices, signed in to the same account.
2. On the server, run `sudo tailscale serve --bg 8000`. It shows the address, such as `https://server.example.ts.net`. If it asks, turn on HTTPS certificates first.
3. Put the name in `.env` without `https://`: `PF_ALLOWED_HOSTS=server.example.ts.net`.
4. Run `docker compose up -d`.

Use `serve`, not `funnel`: Funnel puts the app on the public internet.

## Move your Books

On your computer, use `Download backup` on the Books page for each Book. On the server's app, use `Restore from backup`.

## Backups

The `backup` service writes a dump of the whole database (all Books, users and stored files) to `backups/` when it starts and then once a day, and deletes those older than `BACKUP_KEEP_DAYS`. Check that it works with `docker compose logs backup`.

**These dumps are on the server, so they are lost if the server is.** Copy them elsewhere regularly. From your computer:

```bash
rsync -a --rsync-path="sudo rsync" <user>@<server>:personal-finance/backups/ ./pf-backups/
```

The dumps aren't encrypted. Keep the copies somewhere private.

To make one now:

```bash
docker compose exec backup bash /backup.sh once
```

### Restore a dump

This replaces everything in the database with the dump:

```bash
docker compose stop app
docker compose exec backup bash /backup.sh once    # keep what is there now
docker compose exec backup dropdb --force personal_finance
docker compose exec backup createdb personal_finance
docker compose exec backup pg_restore --exit-on-error -d personal_finance /backups/<file>.dump
docker compose start app
```

On a new server, install it as above without adding a user, copy the dump into `backups/`, and then do the same. Users and passwords come back with it.

## Update

```bash
docker compose exec backup bash /backup.sh once
git pull
docker compose up -d --build
```

The app updates the database when it starts. Going back to an older version of the code after that needs the dump from before the update.

## Change the database password

`POSTGRES_PASSWORD` is only used when the database is first created. To change it later, set it in the database, then put the same one in `.env` and restart:

```bash
docker compose exec db psql -U pf -d personal_finance -c '\password pf'
nano .env
docker compose up -d
```

## Prices

Prices come from Yahoo Finance, which sometimes refuses requests from cloud servers. If holdings show their purchase price, look for `YF fetch failed` or `Could not fetch prices` in `docker compose logs app`. Downloads that fail are tried again the next time a version is built, for example after a restart. An `EODHD_API_KEY` in `.env` adds a second source.

## What protects your data

* The app only listens on the server itself (`127.0.0.1`), and Postgres isn't reachable from outside Docker.
* The app answers only to `localhost` and the names in `PF_ALLOWED_HOSTS`, always asks for a login, and hides its API docs.
* It runs without root and can only write to its data volume.
* Importer scripts can't read the database password. **They are still not sandboxed:** a script can use the network and change the app's data volume. Only write or paste scripts you trust, and don't turn importers on for other people.

Before anyone else uses the server, or before making it public, see "Before other people use it" in the [login design](superpowers/specs/2026-12-26-users-login-design.md).
