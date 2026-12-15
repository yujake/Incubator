# 验收表（P1–P11）—— 论文包

- 交付本体：`out/package/main.tex`（488 行 / 31193 B，sha256 `47b669115f93b0f9f58bd5a73fe23e4d4494db70ada11812ae5d50de3ac4dd70`）、`out/package/main.pdf`（9 页）、`out/package/COMPILE-RECEIPT.json`、`out/package/MAPPING.json`（11 行）
- 验收阈值表：`out/package/ACCEPTANCE-TARGETS.json`
- 台账：documents 表 kind=paper 那一行（10 条 claims，status=accepted）；承重结论的台账号：stmt:000064（Proposition 3.1）、stmt:000165（Lemma 3.2）、stmt:000171（Lemma 3.3）、stmt:000204（Theorem 3.4）、stmt:000368（Theorem 3.5，主定理）、stmt:000399（Theorem 3.6）、stmt:000400（Theorem 3.7）；定义 stmt:000002 / stmt:000006 / stmt:000059 / stmt:000401

| 判据 | 名称 | 结论 | 读数 |
|---|---|---|---|
| P1 | 正文与 PDF 对得上 | 成立 | 编译回执 tex_sha256 与盘上 main.tex sha256 逐字一致（`47b66911…`）；closing 读数 receipt_matches_tex=consistent、pdf_pages=9 |
| P2 | main.pdf 由本次正文编出，页数 ≥ 1 | 成立 | pages=9；本趟最后一次改稿后已重编 |
| P3 | claims 台账语义 | 成立 | paper 行 10 条 claims，均带 disclaimer，逐条引 stmt:000064 / stmt:000165 / stmt:000171 / stmt:000204 / stmt:000368 / stmt:000399 / stmt:000400 |
| P4 | 正文有内容级改动并逐处给依据 | 成立 | H finding 000001（overclaim，counttri 因果句已删）、000002（scope_drift，正文过程词已删）已修；§3 七处 stmt: 指认按 M 裁决保留（000008 记 wontfix）；依据见 out/report/000000-review.md |
| P5 | H findings 全部落 review_findings | 成立 | data/review_findings.json；review_files=out/report/000000-review.md |
| P6 | 论文对应表三格齐 | 成立 | out/package/MAPPING.json 11 行；doc.write_mapping 收尾轮 state=pass（rows=11、written=true，附录与 json 逐字一致） |
| P7 | 文献进稿 | 成立 | main.tex 引 ctf / orientk / counttri 三篇（literature 000000–000002） |
| P8 | H 对现行版判「成立」 | 成立 | H 对现行 main.tex sha 47b66911… 判 accepted：12 条 fixed + 1 条 wontfix，open=0 |
| P9 | 穷举/数值实验行无 V 签的不作背书 | 成立 | 正文无 exp: 引用，本稿纯文字证明（附录 A 明写不用计算证据）；台账里无 V 签的 4 条在册命题经 B 核实签在盘上 |
| P10/P11 | 逐字引文回验与其余判据 | 不适用 | 无外部逐字引文（三篇仅背景引用），quote_verified_rows=0 |
