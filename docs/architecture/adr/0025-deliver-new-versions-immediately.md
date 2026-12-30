---
title: "ADR-0025: Deliver new versions immediately"
date: 2026-12-29
status: Accepted
---

# ADR-0025 – Deliver new versions immediately

**Status:** Accepted  
**Date:** 2026-12-29  
**Author:** attentionmatters-dev  
**Amends:** [ADR-0017](0017-gitops-with-flux-and-sops.md) (what starts the update of an image tag)

---

## 1. Context

A new version of the website or WuffChat goes live in four steps: the application's CI builds an image, the workflow *Update images* here opens a pull request with the new tag, the checks pass and it merges, Flux applies it. The work takes about four minutes. Waiting takes hours: *Update images* runs on a GitHub schedule of every 15 minutes, but GitHub starts only a few of these runs, with gaps of up to ten hours at the end of December. Until now the owner starts the workflow by hand when it matters.

The owner decided on 2026-12-29 that new versions go live immediately, with a target of at most 10 minutes from merge until the new version answers. Criterion U2 of [ADR-0029](0029-release-candidate-1-criteria.md) asks for 30 minutes without a manual step, also when a scheduled run is skipped.

The time is measured badly as well: the measurement ends when the pull request merges, not when the new version answers, and it counts images that were built again without a change.

---

## 2. Options Considered

### Option A – The application starts *Update images* *(recommended)*
After publishing an image, the application's CI starts the workflow here through the GitHub API, with a token that a GitHub App issues for this run.
- Pro: the way of delivery stays as it is, with pull request, checks and history; about four to five minutes in total. Nothing new runs in the cluster.
- Con: a new GitHub App with one private key per application. Its token may start any workflow of this repository, because GitHub does not limit the permission to one.

### Option B – Flux looks for new images itself
Two more Flux controllers look into the registry every minute and write the new tag to Git.
- Pro: independent of GitHub's schedule and of the applications.
- Con: the cluster needs a credential with write access to this repository, which it does not have today; the change would bypass the pull request and its checks or need extra work to keep them; more memory on a small server.

### Option C – A workflow here that keeps looking
A run that looks for new images every minute and starts its successor before it ends.
- Pro: no new credential.
- Con: permanently occupies a runner that GitHub provides for free, stops unnoticed when the chain breaks, and works against how the platform is meant to be used.

### Option D – Keep it as it is
- Con: hours of waiting or a manual step for every version.

---

## 3. Decision

**Proposed option:** Option A.

### Start
- A new GitHub App `am-deploy-trigger` has one permission, *Actions: write*, and is installed on this repository only. sites and dogbot each hold their own private key of the app in an environment `deploy` that only `main` may use.
- After publishing, the image workflow of the application issues a token for this run and starts *Update images*. It passes nothing else: *Update images* still reads the newest tag from the registry itself.
- The schedule stays as a fallback, once an hour instead of every 15 minutes. If the start fails, the application's run fails visibly and the schedule delivers later.

### Measurement
- Both applications answer `/version` with the commit they were built from.
- After a deployment pull request has merged, a workflow here waits until the public address answers with the new commit and records the result as a GitHub deployment (environment `sites` or `dogbot`). If the version does not appear within 15 minutes, the deployment is recorded as failed and the run fails.
- Deployment time is the time from the commit on the application's `main` until that answer. The project page shows the average of 30 days, counted from the first deployment recorded this way, and names that date.
- An image that was built again from an unchanged commit is delivered but not counted.

---

## 4. Consequences

**Positive:**
- A merged change is live within minutes, without a manual step; U2 of ADR-0029 is met.
- The measurement ends where a visitor sees the new version, and a delivery that does not arrive is noticed.

**Negative / Trade-offs:**
- One more GitHub App with two private keys. They are in the list of keys and are replaced on the common date.
- Each application needs a small change: the address `/version` and one step in its image workflow.

**Risks:**
- A misused token could start workflows of this repository. It can change neither code nor settings, only workflows on `main` receive credentials that can change something, and Terraform refuses to delete the server (#266).
- A faulty version is live faster as well. The checks before the merge and the way back, reverting the pull request, stay the same.

---

## 5. References

- [#265](https://github.com/attentionmatters-dev/fruehlux/issues/265) – measured values on the project pages
- [ADR-0014](0014-ci-credentials-and-apply-pipeline.md), [ADR-0017](0017-gitops-with-flux-and-sops.md), [ADR-0029](0029-release-candidate-1-criteria.md)
- [GitHub: schedule events can be delayed or dropped](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
