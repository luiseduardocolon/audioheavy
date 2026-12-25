# Protecting `main`

GitHub Pages deploys whatever lands on `main`, so every change should arrive
through a pull request that passes CI.

GitHub → *Settings → Branches → Add branch ruleset* (or *Add rule*) for `main`:

- Require a pull request before merging.
- Require status checks to pass: `site` and, once the API lands, `api`.
- Block force pushes.

This is a repository setting, so it can't be changed from a pull request.
