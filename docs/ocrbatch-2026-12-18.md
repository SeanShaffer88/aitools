# OcrBatch 1.0.0 - close-out note

- Date: 2026-12-18
- Repo: https://github.com/SeanShaffer88/OcrBatch
- Release: https://github.com/SeanShaffer88/OcrBatch/releases/tag/v1.0.0
- What: Batch OCR CLI. Third tool in the second small-engines set.
- Commands: run, batch, info. Global --lang, --psm, --quiet.
- Design: drives the tesseract binary via subprocess. Python stdlib only at runtime. Tests use a fake tesseract, so no real install is needed. Tests passed at the gate.
- Release page has the OcrBatch-v1.0.0.zip asset.
