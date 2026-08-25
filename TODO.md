# TODO

Ideas and future work for the Idea Garden agent.

## Idea intake & sourcing

- [ ] **Read AWS Builder Center app challenges and comments** to build an idea depot for future challenges/hackathons — mine challenge briefs and community discussion for seed material.
- [ ] **Read external sources the same way** — GitHub repos and hackathon sites (Devpost, Hack2skill, etc.) — to expand the idea depot.
- [ ] **Manage a source registry** recording where each idea originated (source, URL, date captured) for full traceability.
- [ ] **Incremental (optimistic) sync of sources to avoid token wastage** — only fetch and re-process what actually changed since the last sync. Track per-source state (ETag/Last-Modified, content hash, last-seen IDs/cursor, timestamp) so unchanged challenges/repos/comments are skipped and the LLM never re-reads content it has already ingested.
