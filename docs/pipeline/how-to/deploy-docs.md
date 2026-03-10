# How To: Preview and Deploy the Docs Site

The docs site is built with [MkDocs Material](https://squidfunk.github.io/mkdocs-material/)
and auto-deploys to GitHub Pages on every push to `main` that touches `docs/` or `mkdocs.yml`.

---

## Preview locally

```bash
pip install -e ".[docs]"   # installs mkdocs-material
mkdocs serve               # live preview at http://127.0.0.1:8000
```

Changes to any file under `docs/` or `mkdocs.yml` reload the browser automatically.

## Validate before pushing

```bash
mkdocs build --strict      # fails on broken internal links or missing nav entries
```

Run this before pushing a large doc change. CI does not currently run this check —
catching broken links locally is faster.

## Deploy manually (one-off)

```bash
mkdocs gh-deploy --force   # builds and pushes to the gh-pages branch
```

This is equivalent to what CI does. Use it if you need to deploy without merging to `main`,
or if the automated workflow failed and you want to unblock the site.

## First-time GitHub Pages setup

After the first CI deploy (which creates the `gh-pages` branch), you need to enable
GitHub Pages once:

1. Go to repo **Settings → Pages**
2. Set Source → **Deploy from a branch**
3. Branch: `gh-pages`, folder: `/ (root)`
4. Save — the site appears at `https://catafal.github.io/lead-gen-factory`

You only need to do this once. After that, CI deploys on every qualifying push.

## Adding a new doc to the site

Every new doc must appear in **two places** or it won't show in the navigation:

1. **`mkdocs.yml`** — add the file path under the correct `nav:` section
2. **`docs/graph/catalog.yaml`** — add a node entry for the new file

Then run `mkdocs build --strict` to confirm the link resolves.

## Common mistakes

| Symptom | Fix |
|---|---|
| Page not in nav | Add to `mkdocs.yml` under the correct section |
| `mkdocs build --strict` fails with "not in docs_dir" | File path in nav doesn't match actual path |
| CI deploy succeeds but site doesn't update | GitHub Pages may need 1–2 minutes to propagate |
| `gh-pages` branch doesn't exist | Run `mkdocs gh-deploy --force` locally once to create it |

## Related

- `mkdocs.yml` — full nav and theme config
- `docs/graph/catalog.yaml` — doc inventory for agentic traversal
- GitHub Actions workflow: `.github/workflows/docs.yml`
