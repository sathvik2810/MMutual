# Final Verification Record

Verification date: 2026-11-27  
Python: 3.11.9 (64-bit)  
Primary dataset: `data/filled_cheques.pdf` (31 pages)

## Results

- Backend dependency setup completed from `apps/backend/requirements.txt`; `pip check` reported no broken requirements.
- Backend suite: **409 passed, 74 skipped, 1 warning** in 187.20 seconds. The warning was Paddle's optional `ccache` notice. Skips are reported as skips and are not counted as passes.
- Full PDF workflow: **31/31 pages processed** by the API evaluator. OCR, validation, fraud, signature, anomaly, risk, decision, audit, manual-review completion, cheque detail, and dashboard summary requests completed successfully for each page.
- Decisions: **31 Manual Review**.
- Signature outcomes: **31 unavailable** because the current checkout contains no registered reference signatures.
- Anomaly outcomes: **31 insufficient data** because banking transaction history is unavailable.
- Manual review cases: **31 completed**. Each page recorded audit events; the evaluator verifies required workflow events and captures event counts.
- Frontend suite: **35 passed** across 13 test files.
- Frontend production build: **passed** (`vite build`, 58 modules transformed).
- The backend's repository fallback tests passed within the backend suite. No live PostgreSQL service was available for end-to-end persistence verification.

## Extraction evaluation

The page-wise field states and confidence bands are in [phase2_after_evaluation.md](phase2_after_evaluation.md), with its redacted machine-readable output in [phase2_after_evaluation.json](phase2_after_evaluation.json). The report omits recognized values and filenames.

Across 31 pages, cheque number was present on 21 and missing on 10; account number was present on 30 and uncertain on 1; MICR was present on 21, uncertain on 8, and missing on 2; payee was present on 28, uncertain on 1, and missing on 2; date was present on 28 and missing on 3; figure amount was present on 4, uncertain on 21, and missing on 6; amount in words was uncertain on 21 and missing on 10. “Present” means no uncertainty was detected by the pipeline, not that a label-verified value is correct.

Against the saved baseline extraction, four page-level amount states moved from Missing to Uncertain. Fingerprints for normalized amount figures changed on one page and amount in words changed on one page. Those are output changes only. No ground-truth labels are present, so no accuracy or correctness improvement is claimed.

## Safety and limits

- Missing signature references and unavailable transaction history are surfaced as unavailable/insufficient evidence; they do not count as clean checks. The observed decisions therefore remain Manual Review.
- Historical duplicate checks cannot be fully established without banking/processed-cheque history. Exact matching among records in the current processing session is available; near-image matches remain conservative because cheque layout similarity can cause false positives.
- OCR extraction is incomplete for several fields, especially cheque number and amount. Missing or uncertain fields remain review items rather than guessed values.
- No live PostgreSQL database was available. Repository fallback behavior and API workflow were tested, but production database persistence was not.
- No deleted files were restored. The 234 intentional data deletions remain in place; only the current filled-cheque PDF is used for full-dataset evaluation.

## Captured run output

- [Backend pytest output](backend_pytest_final.txt)
- [31-page evaluator output](filled_cheques_final_run.txt)
- [31-page evaluator warnings](filled_cheques_final_stderr.txt)
