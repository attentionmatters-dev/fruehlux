---
title: "ADR-0041: A platform sign-in with Google"
date: 2026-12-30
status: Accepted
---

# ADR-0041 – A platform sign-in with Google

**Status:** Accepted (merged by the owner on 2026-12-30)  
**Date:** 2026-12-30  
**Author:** attentionmatters-dev

Supersedes [ADR-0032](0032-remove-the-platform-login.md).

---

## 1. Context

ADR-0032 removed the platform login because no route used it. Now the first application with user accounts is specified: Klarflux as a hosted app, first for the owner, then for invited users (spec *Hosted app, version 1* in attentionmatters-dev/klarflux). Its users sign in with Google.

The owner wants components that several applications need to live on the platform, with a clear split between platform and application. The platform contract says today that user accounts are the application's own business; this ADR changes that line.

Constraints are those of ADR-0019: one server with 4 GB RAM, no stored passwords, every setting in Git, secrets encrypted with SOPS.

---

## 2. Options Considered

### Option A – A small sign-in component (oauth2-proxy with Google)
The pattern of ADR-0019 with Google instead of GitHub: Traefik asks the proxy before every request to a protected route; the proxy sends visitors to Google and passes the verified e-mail address on to the application. About 20–30 MB. No user administration: who may do what is decided by the application.

### Option B – An identity provider (for example Keycloak, Authentik, Zitadel)
Users, groups and several sign-in methods across all applications. Several hundred megabytes of memory, its own database and a further system to operate and update.

### Option C – Sign-in inside each application
No platform component. Every application that needs accounts builds and maintains its own sign-in; the split of the contract stays as it is.

---

## 3. Decision

**Chosen option:** A – a small sign-in component (owner's choice of 2026-12-30).

- **Platform:** oauth2-proxy runs once, installed by Flux. It proves who a visitor is (Google account, verified e-mail address) and nothing else. Any Google account can pass it.
- **Application:** opts in with the middleware on its route, reads the verified address from the request and decides itself who is invited and what a signed-in person may see. An address that is not invited gets a notice and no data.
- **Precondition:** an application that trusts the passed address must be reachable from the ingress only. The sign-in therefore goes live for an application only together with the network policy that enforces this (planned in the contract, tested with the first protected route).
- **Domains:** one Google OAuth client covers several redirect addresses, so each protected application registers its own.
- **Secrets:** client ID and secret are stored by the owner in the environment `production` and encrypted by the workflow *Encrypt secrets*; the cookie secret is generated there.
- **Not again an unused component:** it is installed with the first route that uses it, not before (lesson of ADR-0032).

### oauth2-proxy in four questions (ADR-0013)

1. **Problem and place:** applications need to know who a visitor is; the component sits between Traefik and the application.
2. **Why over the alternative:** an identity provider is oversized for a handful of invited users; a sign-in per application repeats the same work.
3. **Strengths and weaknesses:** small, one line per application, no passwords stored. Google only; no groups or roles; depends on Google being reachable.
4. **What goes wrong and how it is noticed:** the proxy is down or misconfigured, and protected routes answer with an error or loop between sign-in and callback; open routes are not affected. Visible in its log and in the availability check.

---

## 4. Consequences

**Positive:**
- One sign-in for every application that needs accounts; applications build none.
- The split is clear: the platform says who someone is, the application says what they may do.

**Negative / Trade-offs:**
- One more component to update and watch.
- Other sign-in methods (e-mail link, further providers) need a new decision; a change to option B stays possible because applications only read a verified address.
- A Google OAuth client is a manual setup step for the owner.

**Risks:**
- A new entry point for all protected applications; the threat model is updated when the component is built.
- Google accounts are personal data of users; the data protection texts of an application name the sign-in before it invites anyone.

---

## 5. References

- [ADR-0019](0019-platform-login-with-github.md), [ADR-0032](0032-remove-the-platform-login.md), [ADR-0018](0018-ingress-and-tls.md)
- [Platform contract](../../platform-contract.md)
