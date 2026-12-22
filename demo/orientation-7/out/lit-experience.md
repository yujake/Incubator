# 检索 / 下载经验（A 的备忘；一条一句，带证据）

## 2026-12-22（A，t-000088，orientation-10）

- `sciencedirect.com/.../pdf` 直链：稳定 `http_403`（all_sources_failed, 0.39–0.77 s）⇒ 别在同一 URL 上重试，换源或换址。
- `dl.acm.org/doi/pdf/...`：`http_403`（all_sources_failed）⇒ 同上，别重试。
- `link.springer.com/content/pdf/10.1007/....pdf`：`200`，3.9 s，610 KB，有文字层（text.extract readable）⇒ 可用。
- `arxiv.org/pdf/...`：`200`，0.5–0.8 s，有文字层 ⇒ 首选。
- `pure-oai.bham.ac.uk/ws/files/<id>/<arxiv>.pdf`：`200`，2.0 s，321 KB，有文字层（机构库版）⇒ 可用。
- `hdl.handle.net/...`（handle 落地页）：`200` 但 `content_type_mismatch`（text/html, 31 KB）⇒ 是落地页不是 PDF，别当全文抽取。
- 检索式：中文题面式 `topic`（r-000001）→ openalex 0 条题录；换成英文规范术语 `triangle factor in regular graphs`（topical）→ 15 条里多半跑题（13 new 中只有 0–1 条贴题）；换 `triangle packings in oriented graphs` + precise 描述 → 8 条里 5 new、2 条真相关并入库（lit:000018 / 000019）。
- 已入库的 18 条（triangle factor / Corrádi–Hajnal / Hajnal–Szemerédi 族）覆盖了该方向的主要文献：同主题重复检索时常命中 existing（2 次 existing_count=2，3 次 existing_count=3）。
