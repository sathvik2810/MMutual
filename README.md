# Cheque Processing and Fraud Review

FastAPI backend and React/Vite dashboard for cheque image extraction, validation, fraud signals, risk decisions, manual review, and audit history. The supplied filled-cheque PDF is `data/filled_cheques.pdf` (31 pages). The project does not include reference signatures or the deleted mock banking tables; dependent checks report unavailable evidence and route uncertain cases for review.

## Requirements

- Windows PowerShell
- 64-bit Python 3.11
- Node.js and npm
- Tesseract OCR installed and available on `PATH` (or configure `tesseract_cmd_path`); it is used as the automatic fallback
- PaddleOCR is the primary OCR engine; its models may download on the first OCR request. Tesseract is used as a fallback when PaddleOCR is unavailable or its extracted field evidence is insufficient.

No deleted samples, labels, or mock banking tables are needed. The evaluator renders pages from the current PDF in memory; it does not regenerate or restore data files.

## Setup

Run from the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup-backend.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\setup-frontend.ps1
```

The backend setup creates `apps/backend/.venv311` using Python 3.11 and installs `apps/backend/requirements.txt`. The frontend setup uses `npm ci` and the committed lockfile. Copy `.env.example` files to `.env` when needed and configure local services. PostgreSQL is required for employee login, sessions, and RBAC. After starting PostgreSQL and configuring the backend `.env`, run the migration and create the first employee Administrator interactively:

```powershell
cd apps\backend
.venv311\Scripts\alembic.exe upgrade head
.venv311\Scripts\python.exe scripts\bootstrap_admin.py
cd ..\..
```

Bootstrap prompts for a username, email, and password; no default account or credential is seeded. See [Authentication and RBAC implementation](docs/43_Authentication_and_RBAC_Implementation.md).

## Run the application

Open two PowerShell terminals at the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-backend.ps1
```

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-frontend.ps1
```

Open <http://localhost:5173>. The API health endpoint is <http://127.0.0.1:8000/health>; interactive API documentation is <http://127.0.0.1:8000/api/docs>.

## Evaluate all 31 current pages

With dependencies installed, run from the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-data-tests.ps1
```

This invokes `apps/backend/scripts/evaluate_filled_cheques.py --phase after`, processes every PDF page through the TestClient API workflow, and writes a value-redacted page/field summary under `reports/`. The script does not provide ground truth or accuracy scores. The interactive upload endpoint handles one uploaded image/page per request; use the evaluator for all 31 pages.

## Tests and build

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-backend-tests.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\run-frontend-tests.ps1
cd apps\frontend
npm.cmd run build
```

## Latest verification

The verification results below are historical (2026-11-27), before employee authentication and RBAC were added. Re-run the commands above after installing the current dependencies and configuring reachable PostgreSQL.

Verification on 2026-11-27 used Python 3.11.9 and the current 31-page PDF. Backend `pytest -q` completed with **409 passed, 74 skipped, and 1 warning**; `pip check` found no broken requirements. The frontend suite completed with **35 passed**, and the Vite production build succeeded. The warning was Paddle's optional missing-`ccache` notice.

The complete PDF evaluator finished all 31 pages through OCR, validation, fraud, signature, anomaly, risk, decision, audit, review completion, and dashboard summary requests. All 31 decisions were Manual Review; all 31 signature checks were unavailable because reference signatures are absent, and anomaly analysis reported insufficient data because banking history is absent. No page was silently treated as verified by those missing references. See [the page-wise evaluation](reports/phase2_after_evaluation.md) and [the verification record](reports/verification_results.md).

The page-wise field states and before/after differences in the evaluation report are extraction outputs, not accuracy scores. The report has no ground-truth labels. Four page-level amount states moved from Missing to Uncertain; normalized output fingerprints changed on one amount-figures field and one amount-in-words field. These changes do not establish improved correctness. Seventy-four backend tests were skipped by their test conditions; skipped tests are not counted as verified passes.

OCR output is a candidate for review, not guaranteed ground truth. Signature comparison needs registered references, which are absent from this checkout; duplicate detection against past cheques and transaction anomaly analysis need banking history. Those unavailable inputs must not be interpreted as clean passes. See `docs/` for architecture and feature details.
