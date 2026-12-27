# First deploy on Railway

A hands-on walk from no account to a public API, in about 30 to 45 minutes.
Checked against Railway's docs on December 26, 2026. Button names can move.

**What you end up with:** the API in `api/` running at a public address, a
redeploy on every merge to `main` that passes CI, and no way to get a surprise
bill.

**The idea in one line:** GitHub holds the code, the `Dockerfile` says how to
package it, and Railway builds that package, runs it and gives it an address.

## 1. Account (5 min)

- **Do:** sign up at railway.com with your GitHub account. Read the terms and accept them only if they suit you. No card is needed.
- **See:** an empty dashboard and a trial credit of $5 for 30 days.
- **Why GitHub:** Railway verifies new accounts through it. An unverified account can deploy, but its outbound network is restricted.

## 2. First project (10 min)

- **Do:** New Project → GitHub repo → give Railway access to **only** `audioheavy` → pick it → Deploy Now.
- **See:** a card on the project canvas, then build logs that follow the steps in our `Dockerfile`.
- **Why:** this is the same image CI already built and tested, so the first deploy should hold no surprises.

## 3. Health check (5 min)

- **Do:** open the service → Settings → set the health check path to `/api/health` → apply the change.
- **See:** a new deploy that goes live only after that path answers.
- **Why:** a broken build never replaces a working one.

## 4. Public address (5 min)

- **Do:** Settings → Networking → Public Networking → Generate Domain.
- **See:** an address ending in `up.railway.app`. Open it: you land on the interactive API docs. Try `GET /api/mixes` with `key` set to `8A`.
- **Why there and not api.audioheavy.com:** Railway's Free plan has no custom domains for containers. The trial allows one, and Hobby ($5 a month) allows two.

## 5. Safe redeploys (5 min)

- **Do:** Settings → check that the trigger branch is `main` → turn on Wait for CI.
- **See:** after the next merge, the deploy waits until the checks are green.
- **Why:** CI becomes the gate for production, and not only for pull requests.

## 6. Spending (5 min)

- **Do:** Settings → Deploy → Serverless → Enable Serverless, then redeploy. Then open the workspace Usage page → Set Usage Limits, and set an email alert and a hard limit if your plan offers them.
- **See:** the service goes to sleep after about 10 quiet minutes and costs nothing while asleep. The first request after that is slow, and can fail once.
- **Why:** without a card, the trial and the Free plan stop when their credit runs out. The limits matter from the day a card goes on file.

## 7. Break it on purpose (5 min, optional)

- **Do:** set the health check path to `/nope` and apply.
- **See:** the deploy fails while the old version keeps answering. Set the path back.
- **Why:** it's better to see a failed deploy today than during a demo.

## When the trial ends

Services stop after 30 days or $5, whichever comes first. Then either move to
the Free plan ($0, with $5 of usage each month, sleeps when idle) or Hobby ($5
a month), and redeploy.

There is no `railway.json` here on purpose: Railway stops reading those files
on January 1, 2027.
