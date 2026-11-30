# Phase 2 Baseline Evaluation

Processed pages: **31**

Field state combines extraction confidence, ambiguity, field validation and amount cross-field consistency: Present means no uncertainty was observed, Uncertain means the value needs review, and Missing means no usable value was extracted. These are not ground-truth accuracy scores.

| Field | Present | Uncertain | Missing | Low confidence | Medium | High | Unknown |
|---|---:|---:|---:|---:|---:|---:|---:|
| cheque_number | 21 | 0 | 10 | 0 | 0 | 21 | 10 |
| account_number | 30 | 1 | 0 | 0 | 1 | 30 | 0 |
| micr | 21 | 8 | 2 | 0 | 0 | 29 | 2 |
| payee_name | 28 | 1 | 2 | 0 | 0 | 29 | 2 |
| date | 28 | 0 | 3 | 0 | 0 | 28 | 3 |
| amount | 4 | 17 | 10 | 0 | 0 | 25 | 6 |
| amount_in_words | 0 | 21 | 10 | 0 | 0 | 21 | 10 |

## Page-wise states

| Page | OCR | Extraction | cheque_number | account_number | micr | payee_name | date | amount | amount_in_words | Amount consistency | MICR consistency |
|---:|---|---|---|---|---|---|---|---|---|---|---|
| 1 | COMPLETED | PARTIAL | MISSING/unknown | PRESENT/high | UNCERTAIN/high | PRESENT/high | PRESENT/high | UNCERTAIN/high | UNCERTAIN/high | UNCERTAIN | ACCOUNT_FRAGMENT_CONFLICT |
| 2 | COMPLETED | COMPLETED | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | UNCERTAIN/high | UNCERTAIN/high | UNCERTAIN | CHEQUE_NUMBER_DERIVED |
| 3 | COMPLETED | COMPLETED | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | UNCERTAIN/high | UNCERTAIN/high | UNCERTAIN | CHEQUE_NUMBER_DERIVED |
| 4 | COMPLETED | AMBIGUOUS | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | UNCERTAIN/high | UNCERTAIN/high | UNCERTAIN | CHEQUE_NUMBER_DERIVED |
| 5 | COMPLETED | PARTIAL | MISSING/unknown | UNCERTAIN/high | UNCERTAIN/high | PRESENT/high | PRESENT/high | MISSING/high | UNCERTAIN/high | UNCERTAIN | ACCOUNT_FRAGMENT_CONFLICT |
| 6 | COMPLETED | PARTIAL | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | MISSING/high | UNCERTAIN/high | UNCERTAIN | CHEQUE_NUMBER_DERIVED |
| 7 | COMPLETED | COMPLETED | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | UNCERTAIN/high | UNCERTAIN/high | UNCERTAIN | CHEQUE_NUMBER_DERIVED |
| 8 | COMPLETED | COMPLETED | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | UNCERTAIN/high | UNCERTAIN/high | UNCERTAIN | CHEQUE_NUMBER_DERIVED |
| 9 | COMPLETED | PARTIAL | MISSING/unknown | PRESENT/high | UNCERTAIN/high | PRESENT/high | PRESENT/high | MISSING/unknown | MISSING/unknown | NOT_CHECKED | ACCOUNT_FRAGMENT_CONFLICT |
| 10 | COMPLETED | PARTIAL | MISSING/unknown | PRESENT/high | UNCERTAIN/high | PRESENT/high | PRESENT/high | UNCERTAIN/high | UNCERTAIN/high | UNCERTAIN | ACCOUNT_FRAGMENT_CONFLICT |
| 11 | COMPLETED | COMPLETED | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | UNCERTAIN/high | UNCERTAIN/high | UNCERTAIN | CHEQUE_NUMBER_DERIVED |
| 12 | COMPLETED | PARTIAL | MISSING/unknown | PRESENT/high | UNCERTAIN/high | PRESENT/high | MISSING/unknown | MISSING/unknown | MISSING/unknown | NOT_CHECKED | ACCOUNT_FRAGMENT_CONFLICT |
| 13 | COMPLETED | COMPLETED | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | MISSING/unknown | NOT_CHECKED | CHEQUE_NUMBER_DERIVED |
| 14 | COMPLETED | COMPLETED | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | UNCERTAIN/high | UNCERTAIN/high | UNCERTAIN | CHEQUE_NUMBER_DERIVED |
| 15 | COMPLETED | PARTIAL | MISSING/unknown | PRESENT/medium | UNCERTAIN/high | PRESENT/high | PRESENT/high | UNCERTAIN/high | UNCERTAIN/high | UNCERTAIN | ACCOUNT_FRAGMENT_CONFLICT |
| 16 | COMPLETED | PARTIAL | MISSING/unknown | PRESENT/high | MISSING/unknown | PRESENT/high | MISSING/unknown | MISSING/unknown | MISSING/unknown | NOT_CHECKED | NOT_CHECKED |
| 17 | COMPLETED | COMPLETED | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | MISSING/unknown | NOT_CHECKED | CHEQUE_NUMBER_DERIVED |
| 18 | COMPLETED | COMPLETED | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | UNCERTAIN/high | UNCERTAIN/high | UNCERTAIN | CHEQUE_NUMBER_DERIVED |
| 19 | COMPLETED | PARTIAL | MISSING/unknown | PRESENT/high | UNCERTAIN/high | PRESENT/high | PRESENT/high | PRESENT/high | MISSING/unknown | NOT_CHECKED | ACCOUNT_FRAGMENT_CONFLICT |
| 20 | COMPLETED | PARTIAL | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | MISSING/high | UNCERTAIN/high | UNCERTAIN | CHEQUE_NUMBER_DERIVED |
| 21 | COMPLETED | COMPLETED | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | UNCERTAIN/high | UNCERTAIN/high | UNCERTAIN | CHEQUE_NUMBER_DERIVED |
| 22 | COMPLETED | COMPLETED | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | MISSING/unknown | NOT_CHECKED | CHEQUE_NUMBER_DERIVED |
| 23 | COMPLETED | COMPLETED | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | UNCERTAIN/high | UNCERTAIN/high | UNCERTAIN | CHEQUE_NUMBER_DERIVED |
| 24 | COMPLETED | PARTIAL | MISSING/unknown | PRESENT/high | MISSING/unknown | PRESENT/high | MISSING/unknown | UNCERTAIN/high | UNCERTAIN/high | FAIL | NOT_CHECKED |
| 25 | COMPLETED | COMPLETED | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | UNCERTAIN/high | UNCERTAIN/high | UNCERTAIN | CHEQUE_NUMBER_DERIVED |
| 26 | COMPLETED | PARTIAL | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | MISSING/unknown | MISSING/unknown | NOT_CHECKED | CHEQUE_NUMBER_DERIVED |
| 27 | COMPLETED | PARTIAL | PRESENT/high | PRESENT/high | PRESENT/high | MISSING/unknown | PRESENT/high | UNCERTAIN/high | UNCERTAIN/high | UNCERTAIN | CHEQUE_NUMBER_DERIVED |
| 28 | COMPLETED | PARTIAL | MISSING/unknown | PRESENT/high | UNCERTAIN/high | PRESENT/high | PRESENT/high | MISSING/high | UNCERTAIN/high | UNCERTAIN | ACCOUNT_FRAGMENT_CONFLICT |
| 29 | COMPLETED | PARTIAL | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | PRESENT/high | MISSING/unknown | MISSING/unknown | NOT_CHECKED | CHEQUE_NUMBER_DERIVED |
| 30 | COMPLETED | PARTIAL | PRESENT/high | PRESENT/high | PRESENT/high | UNCERTAIN/high | PRESENT/high | MISSING/unknown | MISSING/unknown | NOT_CHECKED | CHEQUE_NUMBER_DERIVED |
| 31 | COMPLETED | PARTIAL | PRESENT/high | PRESENT/high | PRESENT/high | MISSING/unknown | PRESENT/high | UNCERTAIN/high | UNCERTAIN/high | UNCERTAIN | CHEQUE_NUMBER_DERIVED |

## Full workflow

Baseline extraction run only; full workflow is performed in the after phase.

No cheque values or source filenames are included in this report.
Machine-readable summary: `reports/phase2_baseline_evaluation.json`
