# One-click deploy

The README's buttons deploy the tracker to a platform that builds the repo's `Dockerfile` and
runs it for you. Each one sets up the same pieces as `docker compose`:

| Compose service | On the platform                                                        |
| --------------- | ---------------------------------------------------------------------- |
| `migrate`       | A step that runs `python -m tracker.bootstrap` before each deploy      |
| `web`           | A web service (the platform gives it HTTPS and a public address)       |
| `worker`        | A background worker (`python -m tracker.worker.scheduler`)             |
| `postgres`      | The platform's managed Postgres, passed to the app as `DATABASE_URL`   |
| `garage`        | **Not available:** bring an S3-compatible bucket (see below)           |

- [Before you start: a bucket](#before-you-start-a-bucket)
- [Render](#render)
- [Heroku](#heroku)
- [DigitalOcean App Platform](#digitalocean-app-platform)
- [Coolify](#coolify)
- [Why not Vercel, Netlify or Cloudflare Pages?](#why-not-vercel-netlify-or-cloudflare-pages)
- [After the deploy](#after-the-deploy)

## Before you start: a bucket

None of these platforms has object storage built in, so the mirrored images and videos go to an
S3-compatible bucket of yours. Any of these works; the bucket is created on the first deploy if it
doesn't exist, and it **doesn't need to be public** (the app serves the media itself):

| Provider          | `S3_ENDPOINT`                                     | `S3_REGION`   | `S3_FORCE_PATH_STYLE` |
| ----------------- | ------------------------------------------------- | ------------- | --------------------- |
| Cloudflare R2     | `https://<account-id>.r2.cloudflarestorage.com`   | `auto`        | `false`               |
| AWS S3            | *(empty)*                                         | e.g. `us-east-1` | `false`            |
| DigitalOcean Spaces | `https://<region>.digitaloceanspaces.com`       | `us-east-1`   | `false`               |
| Backblaze B2      | `https://s3.<region>.backblazeb2.com`             | e.g. `us-west-004` | `false`          |

Create an access key that can read and write the bucket (or create buckets, if you want the
tracker to create it) and keep its two halves at hand: `S3_ACCESS_KEY_ID` and
`S3_SECRET_ACCESS_KEY`.

## Render

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/kalilfagundes/meta-ads-competitor-tracker)

The button opens a [Blueprint](../render.yaml): a web service, a background worker and a Postgres
database. Render asks for the bucket's values (once for the web service, once for the worker:
type the same ones) and generates `SESSION_SECRET` and `SETUP_TOKEN`.

- Migrations run as the web service's pre-deploy command.
- Background workers have no free plan on Render, and pre-deploy commands need a paid instance,
  so both services use the smallest paid plan (`0.5c-512mb`) and the database `0.1c-256mb`.
- Your copy doesn't redeploy when this repo changes (`autoDeployTrigger: off`): to upgrade, use
  **Manual Deploy** → **Deploy latest commit** after syncing your fork.
- The setup code: the web service → **Environment** → `SETUP_TOKEN`.

## Heroku

[![Deploy to Heroku](https://www.herokucdn.com/deploy/button.svg)](https://www.heroku.com/deploy?template=https://github.com/kalilfagundes/meta-ads-competitor-tracker)

The button reads [`app.json`](../app.json) and builds the image with [`heroku.yml`](../heroku.yml):
a `web` and a `worker` dyno, Heroku Postgres (`essential-0`), and migrations in the release phase.
Fill in the bucket's values on the form; `SESSION_SECRET` and `SETUP_TOKEN` are generated.

- Heroku has no free dynos: the app runs on two Basic dynos plus Heroku Postgres
  `essential-0`.
- The setup code: the app → **Settings** → **Reveal Config Vars** → `SETUP_TOKEN`.

## DigitalOcean App Platform

[![Deploy to DO](https://www.deploytodo.com/do-btn-blue.svg)](https://cloud.digitalocean.com/apps/new?repo=https://github.com/kalilfagundes/meta-ads-competitor-tracker/tree/main)

The button reads [`.do/deploy.template.yaml`](../.do/deploy.template.yaml): a web service, a
worker, a `PRE_DEPLOY` job for migrations and a dev Postgres database. DigitalOcean Spaces is the
natural bucket here; the template points at the `nyc3` region, so change `S3_ENDPOINT` if your
Space lives elsewhere.

- App Platform can't generate secrets: on the form, type a random value of **32+ characters** for
  `SESSION_SECRET` (e.g. the output of `openssl rand -hex 32`) and any random value for
  `SETUP_TOKEN`. Keep the latter: the setup wizard asks for it.
- The dev database suits a trial. For real use, attach a managed database in the app's settings.

## Coolify

Coolify deploys the repo's [`docker-compose.yml`](../docker-compose.yml) as it is, with the
bundled Postgres and Garage, so you need no bucket. It has no deploy button for outside repos; it
takes four steps:

1. On your machine, create the variables: `./setup.sh --defaults` (or
   `.\setup.ps1 -Defaults` on Windows) writes `.env`.
2. In Coolify: **+ New** → **Public Repository** → paste
   `https://github.com/kalilfagundes/meta-ads-competitor-tracker` → Build Pack **Docker Compose**
   (file `/docker-compose.yml`).
3. **Environment Variables** → **Developer view** → paste the contents of `.env` → **Save**.
4. Give the `web` service a domain (it listens on port `8000`) and **Deploy**.

Coolify's proxy reaches `web` on its Docker network, which the default `FORWARDED_ALLOW_IPS`
already trusts. The setup code is `SETUP_TOKEN` in `.env`.

## Why not Vercel, Netlify or Cloudflare Pages?

They're built around short-lived functions. The tracker needs a **worker that keeps running** to
collect on a schedule, ffmpeg to compress videos and a migration step before each deploy. Vercel's
long-running *Daemons* are still in beta, run only in production and have no pre-deploy step, so
there's no button for it. Any host that runs a Docker container all the time works: the ones
above, Railway, Fly.io, a VPS with `docker compose`…

## After the deploy

Open the address the platform gave the web service and follow the setup wizard (see the
[README](../README.md#quick-start), step 3). It asks for the setup code (`SETUP_TOKEN`); each
platform's section above says where to find it.

If collection fails from the platform's servers (Meta blocks many datacenter IPs), switch the
collection source to Apify in Settings: see
[Collecting through Apify](configuration.md#collecting-through-apify).
