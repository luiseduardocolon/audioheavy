# DNS cutover checklist: Wix to Cloudflare

Status: not started. audioheavy.com's DNS is still served by Wix
(ns8.wixdns.net, ns9.wixdns.net) while the site itself runs on GitHub Pages.
Move the DNS before the Wix Premium plan ends on Jan 12, 2027.

The full record list lives in [`dns/records.yaml`](../dns/records.yaml).

## audioheavy.com

1. **Cloudflare:** sign in, choose *Add a domain*, enter `audioheavy.com`,
   pick the Free plan.
2. **Check the imported records** against `dns/records.yaml`:
   - 4 × `A @` → `185.199.108.153`, `.109.153`, `.110.153`, `.111.153`
   - `CNAME www` → `luiseduardocolon.github.io`
   - `CNAME en` → `luiseduardocolon.github.io`

   Set every record to **DNS only** (grey cloud). Delete anything that points
   to Wix.
3. **whois.com:** replace `ns8.wixdns.net` and `ns9.wixdns.net` with the two
   name servers Cloudflare assigns.
4. **Wait for "Active"** (usually a few hours, up to 48). Then check:
   - `https://audioheavy.com` loads in a private window.
   - GitHub repo → *Settings → Pages*: custom domain shows a green check,
     *Enforce HTTPS* is on.
5. **Wix:** turn off auto-renew on the Premium plan (it stays live until
   Jan 12, 2027).
6. **Analytics:** Cloudflare → *Web Analytics* → add `audioheavy.com`, copy the
   beacon token, and paste it into the commented snippet in `index.html`.
   The token is public by design; it is not a secret.

## audioheavy.org

Registered at whois.com, currently parked (resolves to 127.0.0.1).

1. Add `audioheavy.org` to the same Cloudflare account (Free plan).
2. Change its name servers at whois.com to Cloudflare's.
3. Add a redirect rule: `audioheavy.org/*` and `www.audioheavy.org/*`
   → `https://audioheavy.com/$1` (301). A redirect needs a proxied
   (orange cloud) placeholder record, e.g. `A @ 192.0.2.1`, proxied.

## luiscolontech.com

Separate technical portfolio domain, same Cloudflare account, its own repo.
Currently parked (resolves to 127.0.0.1). Records get added when that site
is built; keep them in that repo's own `dns/records.yaml`.

## Rollback

If anything breaks after step 3, put the Wix name servers back at whois.com
(`ns8.wixdns.net`, `ns9.wixdns.net`). That restores today's state while the
Wix plan is still active.

## Later

- Branded email (e.g. `luis@audioheavy.com`) is set up only after this cutover,
  as decided in PLAN.md (2026-05-08).
