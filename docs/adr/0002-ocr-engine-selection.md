# ADR-0002: OCR Engine Selection

## Status

Accepted

## Decision

The system uses **PaddleOCR as its primary OCR engine**, with **Tesseract via PyTesseract as an automatic fallback**, behind replaceable OCR adapters so providers can be swapped without redesigning the processing pipeline.

## Context

`FR-008` requires that "the OCR engine shall be implemented through an adapter/interface so that the underlying OCR provider can be replaced without redesigning the complete system." `14_OCR_Engine.md` documents PaddleOCR as the primary MVP engine and Tesseract as a local fallback; cloud OCR services are future alternatives only. The project is a prototype built and evaluated against synthetic cheque data, and must not claim the use of a paid or cloud OCR service unless it has actually been implemented and evaluated (`11_Technology_Stack.md` §25).

## Alternatives Considered

* **Google Cloud Vision** — higher potential accuracy, but a paid cloud service requiring external credentials and network dependency; not appropriate for an MVP built and evaluated on synthetic data without incurring cost or cloud coupling.
* **Azure AI Vision** — same trade-offs as Google Cloud Vision.
* **AWS Textract** — same trade-offs as Google Cloud Vision; also introduces AWS-specific coupling inconsistent with the project's cloud-agnostic stance (`AWS / Azure / GCP` all listed only as optional future deployment targets, not commitments).
* **PaddleOCR (selected primary)** - local OCR integrated in the Python backend, with text detection, recognition, confidence, and bounding boxes.
* **Tesseract via PyTesseract (fallback)** - local secondary engine invoked when PaddleOCR cannot initialize or its result is insufficient.

## Selected Approach

PaddleOCR and Tesseract are implemented as adapters conforming to the `OCREngine` protocol in `app/services/ocr/`. PaddleOCR runs first. The orchestration layer invokes Tesseract when PaddleOCR fails or when its extracted field evidence is incomplete, and selects the fallback output only when it is usable and stronger. Other providers could implement the same interface without changes to downstream modules.

## Reason for Selection

* Keeps OCR local and credential-free while using PaddleOCR as the primary recognizer and Tesseract to improve resilience when Paddle output is insufficient.
* Both adapters consume the OpenCV-preprocessed image through the common OCR contract (`13_Image_Preprocessing.md`).
* The adapters normalize recognized text, bounding boxes, and confidence into the inputs required by Cheque Data Extraction and Validation (`15_Cheque_Data_Extraction.md`, `16_Validation_Engine.md`).
* Satisfies `FR-008`'s adapter/interface requirement by design, keeping the door open to a cloud OCR evaluation later without an architectural rewrite.

## Consequences

* The measured OCR accuracy of the configured PaddleOCR-first pipeline against the project dataset is what will be reported — the ≥95% target (`NFR-002`) is not assumed to be met simply by selecting PaddleOCR, and must be demonstrated through the evaluation described in `32_OCR_Evaluation.md`.
* If the configured pipeline measured accuracy is insufficient, another OCR adapter can be evaluated without redesigning the OCR, extraction, or validation modules.
* Backend dependencies include PaddleOCR and PyTesseract. The deployment environment must also provide the native Tesseract executable for the fallback adapter.
