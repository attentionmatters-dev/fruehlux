---
title: "Runbook: sign-in"
description: "How the sign-in with Google and the first application behind it are set up, and what to do when nobody can sign in."
---

# Runbook: sign-in

The platform's sign-in ([ADR-0041](../architecture/adr/0041-platform-sign-in-with-google.md)) lives in `platform/sign-in/`: oauth2-proxy, the Traefik middleware `google` and one route per protected domain for `/oauth2`. The first application behind it is klarflux in `apps/klarflux/`.

**State:** delivered on 2027-01-01. The cluster reads `platform/sign-in/` through `clusters/fruehlux/sign-in.yaml`, and klarflux is listed in `apps/kustomization.yaml`. The OAuth client is of the audience *Internal*: only accounts of the owner's Google organisation can sign in, and it has to become *External* before the first invited person.

## One-time setup

1. **Owner:** create an OAuth client of the type "web application" in the Google Cloud console, with the redirect address `https://app.klarflux.de/oauth2/callback`, and store its ID and secret as the secrets `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` of the environment `production`.
2. **Owner:** store the e-mail addresses that may use klarflux, separated by commas, as the secret `KLARFLUX_INVITED`; optionally the model key as `KLARFLUX_ANTHROPIC_API_KEY` the key of the route service for drive times as `KLARFLUX_ORS_API_KEY` and the key of a second model provider as `KLARFLUX_OPENAI_API_KEY`.
3. Run *Actions → Encrypt secrets*. It writes the secret of the sign-in, the secrets of klarflux and, once only, the password of its database, and opens a pull request.
4. Deliver: a pull request adds `clusters/fruehlux/sign-in.yaml` and lists `klarflux` in `apps/kustomization.yaml`.

## How it works

- **A request:** Traefik asks the sign-in before every request to a protected route. A signed-in visitor passes, and the application receives the verified address in the header `X-Auth-Request-Email`; anyone else sees the start page (`platform/sign-in/pages/sign_in.html`) with a link to the open demo and a button that leads to Google and back to `/oauth2/callback` under the same domain. After a change to the page, set the annotation `fruehlux/start-page` in `oauth2-proxy.yaml` to the value the failing test names, so that the pod restarts and reads it.
- **The one route without the sign-in:** `apps/klarflux/alerts.yaml` lets the owner's alert export reach `/inbound/alerts` and nothing else. The application accepts a delivery only with the token from the secret `KLARFLUX_ALERTS_TOKEN` (at least 32 characters, also stored in the export's settings) and files it under the first invited address. Without the secret the route answers 404.
- **Who may use an application:** any Google account passes the sign-in. The application compares the address with its own list; klarflux reads it from `KLARFLUX_INVITED`.
- **A further application:** the start page names klarflux, so give it a page of its own first; then add its domain as a rule in `platform/sign-in/ingress.yaml`, its redirect address to the OAuth client, and the annotation `traefik.ingress.kubernetes.io/router.middlewares: sign-in-google@kubernetescrd` to its route.
- **New secrets:** every run of *Encrypt secrets* creates a new cookie secret, so everyone signs in again.

## Typical failures

- **Google shows "redirect_uri_mismatch":** the redirect address of the domain is missing in the OAuth client.
- **Everyone is sent to Google again and again:** the cookie is not accepted; check that the route for `/oauth2` exists for the domain and that the clock of the server is right.
- **A signed-in visitor sees "not invited":** the address is not in `KLARFLUX_INVITED`; change the secret and run *Encrypt secrets*.
- **Protected pages answer with an error:** the sign-in is not running. `kubectl -n sign-in get pods` and the log of `oauth2-proxy` name the cause, usually a missing or wrong secret.
