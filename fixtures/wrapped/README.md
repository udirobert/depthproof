# Valid wrapped-mode fixture

`valid_wrapped.las` declares `WRAP YES` with three curves (`DEPT`, `GR`,
`RHOB`). In wrapped mode each record starts with the index value alone on
its own line, followed by one value per line, and no line exceeds 80
characters including CRLF. The file validates with exit 0 and no findings:

```bash
python3 -m depthproof validate fixtures/wrapped/valid_wrapped.las
```

Contrast `fixtures/public/sample_v20_wrapped.las`, a public sample whose
wrapped records do not supply one value per declared curve and which
DepthProof correctly rejects.
