# DNS cutover checklist: Wix to Cloudflare

Status: complete (2026-12-25/26). All three domains are registered at
whois.com and use Cloudflare DNS (Free plan).

| Domain | Name servers | Serves |
|--------|--------------|--------|
| audioheavy.com | bailey, andronicus | GitHub Pages (DNS only), Web Analytics via JS snippet, domain verified on GitHub |
| audioheavy.org | bailey, andronicus | 301 redirect to audioheavy.com (proxied placeholder records) |
| luiscolontech.com | augustus, oaklyn | CV site, managed in its own repo |

Name servers are `<name>.ns.cloudflare.com`. Cloudflare can assign a
different pair per domain, so always copy them from that domain's Overview
page. The Wix Premium plan is cancelled; Wix confirmed it expires on
Jan 31, 2027 and won't renew.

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
5. **Wix:** cancel the Premium plan (Wix has no separate auto-renew switch;
   *Cancel Plan* stops renewal and the plan runs to its expiry date).
6. **Analytics:** Cloudflare → *Web Analytics* → *Manage site* → *Enable with
   JS Snippet installation*. Automatic setup records nothing here, because the
   records are DNS only and traffic never passes Cloudflare's proxy. The snippet
   sits before `</body>` in `index.html`; its token is public by design.
7. **GitHub domain verification:** account *Settings → Pages → Add a domain*,
   add the `_github-pages-challenge-…` TXT record in Cloudflare, then *Verify*.

## audioheavy.org (done)

1. Add `audioheavy.org` to the same Cloudflare account (Free plan) and delete
   any imported records.
2. Add placeholder records `A @ 192.0.2.1` and `A www 192.0.2.1`, both
   **proxied** (orange cloud). Redirect rules only run on proxied traffic;
   the address is never contacted.
3. *Rules → Redirect Rules*: all incoming requests → dynamic
   `concat("https://audioheavy.com", http.request.uri.path)`, 301, preserve
   query string.
4. Change its name servers at whois.com to the pair Cloudflare shows for it.
5. HTTPS starts working only once Cloudflare's Universal certificate is
   Active (SSL/TLS → Edge Certificates; "Pending Validation (TXT)" clears on
   its own). Then turn on *Always Use HTTPS*.
6. No Web Analytics snippet: a redirect serves no page. Visitors are counted
   on audioheavy.com.

## luiscolontech.com (done)

CV site, same Cloudflare account, its own repo and its own records file.
It briefly used a temporary 302 redirect to the Lovable CV before its own
site went live on 2026-12-26.

## Rollback

If anything breaks after step 3, recreate the records from `dns/records.yaml`
in Cloudflare first. The Wix name servers (`ns8.wixdns.net`, `ns9.wixdns.net`)
only work as a fallback until the cancelled Wix plan expires on Jan 31, 2027.

## Later

- Branded email (e.g. `luis@audioheavy.com`) is set up only after this cutover,
  as decided in PLAN.md (2026-05-08).
