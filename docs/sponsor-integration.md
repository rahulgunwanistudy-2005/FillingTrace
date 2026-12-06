# Hosting and sponsor integration note

## What was looked for

The build brief asks to extract a competition's exact rubric, eligibility, sponsor product and qualifying usage *if an official brief exists*. **No official competition or sponsor brief was supplied with the build prompt, and none was found.** So the rubric, eligibility rules, required sponsor product and qualifying-usage definition are unknown. **This repository does not claim to satisfy any sponsor rubric.**

**Missing:** the sponsor's name and product, the API/SDK and terms, the eligibility window, and the judging criteria.

## Integration actually used: Render (hosting with a repeatable verification gate)

Of the brief's candidate integration points, the one that matches the workflow is **"CI/hosting with a demonstrated repeatable verification path"**. Render was the host the owner chose for this deployment.

- `render.yaml` declares one Docker web service on the free plan with health check `/api/health` and auto-deploy from `main`.
- The `Dockerfile` builds the static UI, installs the engine, then runs `filingtrace verify-excerpts && filingtrace build && filingtrace verify` **during the image build**. If an excerpt hash, the pinned digest, the snapshot or the golden FY2023 to FY2025 table disagree, the build fails and Render keeps serving the previous deploy.
- At runtime `/api/health` returns the review digest. Anyone can compare it with `data/snapshot/DIGEST` in the repository.

## Best-fit point for a future sponsor product

If a sponsor brief turns up, the cleanest insertion point is the **capture boundary**: `fetch.py` → `sources.py`. A provenance or immutable-capture product could attest to the original document bytes there, keyed by accession and SHA-256, without touching extraction. Every numeric fact would still pass through the deterministic controls whatever the sponsor tool reports.

An extraction tool with auditable source grounding could instead be added as a *second opinion* next to `extract.py`, compared fact by fact against the deterministic extractor. It would never replace that extractor.
