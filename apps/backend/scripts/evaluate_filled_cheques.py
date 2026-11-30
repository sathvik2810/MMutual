"""Evaluate extraction and the API workflow on every page of the current PDF.

The report intentionally stores field states, confidence bands, and value
change flags only. It never writes recognized cheque or account values.
Run from apps/backend with:
  python scripts/evaluate_filled_cheques.py --phase baseline
  python scripts/evaluate_filled_cheques.py --phase after
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from app.main import app
from app.repositories.cheque_repository import get_cheque_repository
from app.repositories.review_repository import get_review_repository


ROOT = Path(__file__).resolve().parents[3]
PDF_PATH = ROOT / "data" / "filled_cheques.pdf"
REPORT_DIR = ROOT / "reports"
FIELDS = (
    "cheque_number", "account_number", "micr", "payee_name", "date",
    "amount", "amount_in_words",
)
REVIEWER_HEADERS = {"X-User-Role": "REVIEWER", "X-User-Id": "phase2-evaluator"}


def _render_page(document: pymupdf.Document, index: int) -> bytes:
    return document.load_page(index).get_pixmap(
        matrix=pymupdf.Matrix(1.5, 1.5), alpha=False,
    ).tobytes("png")


def _field_summary(extracted: dict, ambiguous: set[str]) -> dict:
    result = {}
    for name in FIELDS:
        field = extracted.get(name) or {}
        value = field.get("value")
        confidence = field.get("confidence")
        raw_value = field.get("raw_value")
        if value in (None, ""):
            state = "UNCERTAIN" if raw_value else "MISSING"
        elif (name in ambiguous or field.get("validation_status") == "UNCERTAIN"
              or field.get("reliability") == "UNCERTAIN" or confidence is None
              or confidence < settings.ocr_field_low_confidence_threshold):
            state = "UNCERTAIN"
        else:
            state = "PRESENT"
        result[name] = {
            "state": state,
            "confidence_band": (
                "unknown" if confidence is None else
                "low" if confidence < 40 else
                "medium" if confidence < 70 else "high"
            ),
            "fingerprint": hashlib.sha256(
                str(value).strip().casefold().encode("utf-8")
            ).hexdigest() if value not in (None, "") else None,
        }
    return result


def _apply_effective_uncertainty(row: dict) -> dict:
    """Apply cross-field and confidence uncertainty absent from old API DTOs."""
    consistency = row.get("amount_consistency")
    for name in FIELDS:
        field = row["fields"][name]
        if field.get("fingerprint") and field.get("confidence_band") == "unknown":
            field["state"] = "UNCERTAIN"
        if name in {"amount", "amount_in_words"} and field.get("fingerprint") \
                and consistency in {"UNCERTAIN", "FAIL"}:
            field["state"] = "UNCERTAIN"
    return row


def _require(response, expected: int, stage: str):
    if response.status_code != expected:
        raise RuntimeError(f"{stage} returned {response.status_code}: {response.text[:400]}")
    return response.json()


def _process_page(client: TestClient, image: bytes, index: int, full_workflow: bool) -> dict:
    suffix = index + 1
    uploaded = _require(client.post(
        "/api/v1/cheques/upload",
        files={"file": (f"page-{suffix}.png", image, "image/png")},
    ), 201, f"page {suffix} upload")
    cheque_id = uploaded["cheque_id"]
    _require(client.post(f"/api/v1/cheques/{cheque_id}/ocr"), 200, f"page {suffix} OCR")
    ocr = _require(client.get(f"/api/v1/cheques/{cheque_id}/ocr"), 200, f"page {suffix} OCR result")
    extracted = ocr["extracted_data"]
    row = {
        "page": suffix,
        "ocr_status": ocr["ocr_status"],
        "extraction_status": ocr["extraction_status"],
        "fields": _field_summary(extracted, set(ocr.get("ambiguous_fields", []))),
        "amount_consistency": (ocr.get("validation_results", {}).get("amount_consistency") or {}).get("status", "NOT_CHECKED"),
        "micr_consistency": (ocr.get("validation_results", {}).get("micr_cheque_number") or {}).get("status", "NOT_CHECKED"),
    }
    if not full_workflow:
        return row

    validation = _require(client.post(f"/api/v1/cheques/{cheque_id}/validate"), 200, f"page {suffix} validation")
    if "MICR" not in validation.get("checks", {}):
        raise RuntimeError(f"page {suffix} validation omitted MICR checks")
    fraud = _require(client.post(f"/api/v1/cheques/{cheque_id}/fraud-analysis"), 200, f"page {suffix} fraud")
    if "duplicate_analysis" not in fraud or "image_analysis" not in fraud:
        raise RuntimeError(f"page {suffix} fraud response omitted an analysis")
    signature = _require(client.post(f"/api/v1/cheques/{cheque_id}/signature-analysis"), 200, f"page {suffix} signature")
    anomaly = _require(client.post(f"/api/v1/cheques/{cheque_id}/anomaly-analysis"), 200, f"page {suffix} anomaly")
    risk = _require(client.post(f"/api/v1/cheques/{cheque_id}/risk-score"), 200, f"page {suffix} risk")
    decision = _require(client.post(f"/api/v1/cheques/{cheque_id}/decision"), 200, f"page {suffix} decision")
    audit = _require(client.get(f"/api/v1/cheques/{cheque_id}/audit"), 200, f"page {suffix} audit")
    review_completed = False
    if decision["decision"] == "REVIEW":
        queue = _require(client.get("/api/v1/reviews", headers=REVIEWER_HEADERS), 200, f"page {suffix} review queue")
        case = next((item for item in queue["cases"] if item["cheque_id"] == cheque_id), None)
        if case is None:
            raise RuntimeError(f"page {suffix} decision is REVIEW but no review case was queued")
        review_id = case["review_case_id"]
        assigned = _require(client.post(
            f"/api/v1/reviews/{review_id}/assign",
            json={"reviewer_id": "phase2-evaluator"}, headers=REVIEWER_HEADERS,
        ), 200, f"page {suffix} review assignment")
        completed = _require(client.post(
            f"/api/v1/reviews/{review_id}/complete",
            json={"decision": "APPROVE", "comment": "Phase 2 workflow verification."},
            headers=REVIEWER_HEADERS,
        ), 200, f"page {suffix} review completion")
        review_completed = assigned.get("status") is not None and completed.get("status") == "CLOSED"
        audit = _require(client.get(f"/api/v1/cheques/{cheque_id}/audit"), 200, f"page {suffix} post-review audit")
    event_types = {event["event_type"] for event in audit["events"]}
    required_events = {"OCR_COMPLETED", "VALIDATION_COMPLETED", "FRAUD_ANALYSIS_COMPLETED", "DECISION_GENERATED"}
    if not required_events <= event_types:
        raise RuntimeError(f"page {suffix} audit is missing required workflow events")
    row["workflow"] = {
        "signature_status": signature["risk_level"],
        "anomaly_status": anomaly["analysis_status"],
        "unavailable_risk_inputs": len(risk["unavailable_inputs"]),
        "decision": decision["decision"],
        "decision_reason_count": len(decision["reasons"]),
        "audit_events": len(audit["events"]),
        "review_completed": review_completed,
    }
    return row


def _report(rows: list[dict], baseline: dict | None) -> dict:
    rows = [_apply_effective_uncertainty(row) for row in rows]
    summary = {}
    for field in FIELDS:
        counts = {state: 0 for state in ("PRESENT", "UNCERTAIN", "MISSING")}
        confidence = {band: 0 for band in ("low", "medium", "high", "unknown")}
        for row in rows:
            counts[row["fields"][field]["state"]] += 1
            confidence[row["fields"][field]["confidence_band"]] += 1
        summary[field] = {**counts, "confidence": confidence}

    report = {"page_count": len(rows), "field_summary": summary, "pages": rows}
    if baseline:
        before_rows = {row["page"]: _apply_effective_uncertainty(row) for row in baseline["pages"]}
        changes = {name: {"state_changed": 0, "value_changed": 0} for name in FIELDS}
        pagewise_changes = []
        for row in rows:
            before = before_rows.get(row["page"])
            if not before:
                continue
            changed_fields = []
            for name in FIELDS:
                old, new = before["fields"][name], row["fields"][name]
                changes[name]["state_changed"] += old["state"] != new["state"]
                changes[name]["value_changed"] += old["fingerprint"] != new["fingerprint"]
                if old["state"] != new["state"]:
                    changed_fields.append({"field": name, "before": old["state"], "after": new["state"]})
            if changed_fields:
                pagewise_changes.append({"page": row["page"], "fields": changed_fields})
        report["baseline_comparison"] = changes
        report["pagewise_state_changes"] = pagewise_changes
    return report


def _write_report(report: dict, phase: str) -> None:
    REPORT_DIR.mkdir(exist_ok=True)
    json_path = REPORT_DIR / f"phase2_{phase}_evaluation.json"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    lines = [
        f"# Phase 2 {phase.title()} Evaluation",
        "",
        f"Processed pages: **{report['page_count']}**",
        "",
        "Field state combines extraction confidence, ambiguity, field validation and amount cross-field consistency: Present means no uncertainty was observed, Uncertain means the value needs review, and Missing means no usable value was extracted. These are not ground-truth accuracy scores.",
        "",
        "| Field | Present | Uncertain | Missing | Low confidence | Medium | High | Unknown |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for field, counts in report["field_summary"].items():
        confidence = counts["confidence"]
        lines.append(f"| {field} | {counts['PRESENT']} | {counts['UNCERTAIN']} | {counts['MISSING']} | {confidence['low']} | {confidence['medium']} | {confidence['high']} | {confidence['unknown']} |")
    lines += ["", "## Page-wise states", "", "| Page | OCR | Extraction | " + " | ".join(FIELDS) + " | Amount consistency | MICR consistency |", "|---:|---|---|" + "|".join(["---"] * len(FIELDS)) + "|---|---|"]
    for row in report["pages"]:
        states = " | ".join(
            f"{row['fields'][field]['state']}/{row['fields'][field]['confidence_band']}"
            for field in FIELDS
        )
        lines.append(f"| {row['page']} | {row['ocr_status']} | {row['extraction_status']} | {states} | {row['amount_consistency']} | {row['micr_consistency']} |")
    if "baseline_comparison" in report:
        lines += ["", "## Before/after comparison", "", "Counts are changes from baseline state and normalized output. Output values are intentionally omitted.", "", "| Field | State changes | Normalized output changes |", "|---|---:|---:|"]
        for field, counts in report["baseline_comparison"].items():
            lines.append(f"| {field} | {counts['state_changed']} | {counts['value_changed']} |")
        lines += ["", "### Page-wise state changes", ""]
        if report["pagewise_state_changes"]:
            lines += ["| Page | Field | Before | After |", "|---:|---|---|---|"]
            for page in report["pagewise_state_changes"]:
                for change in page["fields"]:
                    lines.append(f"| {page['page']} | {change['field']} | {change['before']} | {change['after']} |")
        else:
            lines.append("No field state changed.")
        state_changes = [change for page in report["pagewise_state_changes"] for change in page["fields"]]
        moved_to_uncertain = [change for change in state_changes if change["after"] == "UNCERTAIN"]
        amount_values_changed = report["baseline_comparison"]["amount"]["value_changed"]
        words_values_changed = report["baseline_comparison"]["amount_in_words"]["value_changed"]
        lines += [
            "", "### Interpretation", "",
            f"{len(moved_to_uncertain)} field-state change(s) moved to Uncertain and require manual verification. "
            f"Normalized output fingerprints changed for amount figures on {amount_values_changed} page(s) and amount in words on {words_values_changed} page(s). "
            "These changes measure extraction output differences only; without labeled ground truth they do not establish whether OCR became more accurate.",
            "OCR-noisy terminal variants accepted by the amount parser are marked Uncertain, and validation returns a manual-verification warning. Malformed digit grouping remains unparsed; where wording cannot be parsed reliably, the amount stays Missing."
        ]
    lines += ["", "## Full workflow", ""]
    rows = report["pages"]
    if rows and "workflow" in rows[0]:
        decisions = {}
        signatures = {}
        anomalies = {}
        unavailable_input_counts = {}
        for row in rows:
            decisions[row["workflow"]["decision"]] = decisions.get(row["workflow"]["decision"], 0) + 1
            state = row["workflow"]["signature_status"]
            signatures[state] = signatures.get(state, 0) + 1
            state = row["workflow"]["anomaly_status"]
            anomalies[state] = anomalies.get(state, 0) + 1
            unavailable = row["workflow"]["unavailable_risk_inputs"]
            unavailable_input_counts[str(unavailable)] = unavailable_input_counts.get(str(unavailable), 0) + 1
        lines += [f"- Decisions: {decisions}", f"- Signature reference outcomes: {signatures}", f"- Anomaly analysis states: {anomalies}", f"- Risk records by unavailable-input count: {unavailable_input_counts}", "- Per-page validation, fraud, signature, anomaly, risk, decision, and audit API requests completed successfully."]
        lines.append(f"- Review cases completed: {sum(row['workflow']['review_completed'] for row in rows)}")
    else:
        lines.append("Baseline extraction run only; full workflow is performed in the after phase.")
    lines += ["", "No cheque values or source filenames are included in this report.", f"Machine-readable summary: `{json_path.relative_to(ROOT).as_posix()}`", ""]
    (REPORT_DIR / f"phase2_{phase}_evaluation.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("baseline", "after"), required=True)
    args = parser.parse_args()
    logging.getLogger().setLevel(logging.ERROR)
    if not PDF_PATH.exists():
        raise SystemExit(f"Dataset not found: {PDF_PATH}")
    client = TestClient(app)
    rows = []
    with pymupdf.open(PDF_PATH) as document:
        page_count = len(document)
        for index in range(page_count):
            rows.append(_process_page(client, _render_page(document, index), index, args.phase == "after"))
            print(f"Processed {index + 1}/{page_count}", flush=True)
    if args.phase == "after":
        dashboard = _require(client.get("/api/v1/dashboard/summary", headers=REVIEWER_HEADERS), 200, "dashboard summary")
        if dashboard.get("total_cheques", 0) < len(rows):
            raise RuntimeError("dashboard total does not include every evaluated cheque")
    baseline_path = REPORT_DIR / "phase2_baseline_evaluation.json"
    baseline = json.loads(baseline_path.read_text(encoding="utf-8")) if args.phase == "after" and baseline_path.exists() else None
    report = _report(rows, baseline)
    _write_report(report, args.phase)
    get_cheque_repository().clear_for_testing()
    get_review_repository().clear_for_testing()
    print(f"Wrote {args.phase} evaluation for {len(rows)} pages.")


if __name__ == "__main__":
    main()
