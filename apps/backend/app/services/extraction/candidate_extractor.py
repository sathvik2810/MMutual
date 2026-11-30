"""Layout-independent candidate generation for cheque OCR fields.

Candidates are derived from OCR text, confidence, and relative box geometry.
No bank template or absolute image coordinate is used here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Callable

from app.services.extraction import normalization
from app.services.extraction import field_parsers
from app.services.ocr.engine import WordBox
from app.services.validation.amount_words import words_to_amount


@dataclass(frozen=True)
class FieldCandidate:
    field_name: str
    raw_value: str
    value: object | None
    confidence: float | None
    bbox: dict[str, int] | None
    score: float
    method: str
    evidence: list[str]


@dataclass(frozen=True)
class VisualLine:
    words: list[WordBox]
    raw_text: str = ""

    @property
    def text(self) -> str:
        return " ".join(word.text.strip() for word in self.words if word.text.strip()) or self.raw_text

    @property
    def bbox(self) -> dict[str, int] | None:
        if not self.words:
            return None
        left = min(word.left for word in self.words)
        top = min(word.top for word in self.words)
        right = max(word.right for word in self.words)
        bottom = max(word.bottom for word in self.words)
        return {"x": left, "y": top, "width": right - left, "height": bottom - top}


def build_visual_lines(words: list[WordBox], raw_text: str = "") -> list[VisualLine]:
    """Group boxes by relative vertical proximity, not engine line metadata."""
    if not words:
        return [VisualLine([], line.strip()) for line in raw_text.splitlines() if line.strip()]

    ordered = sorted(words, key=lambda word: (word.center[1], word.left))
    heights = sorted(word.height for word in ordered if word.height > 0)
    scale = heights[len(heights) // 2] if heights else 12
    lines: list[list[WordBox]] = []
    line_centers: list[float] = []
    for word in ordered:
        matching = [index for index, center in enumerate(line_centers)
                    if abs(word.center[1] - center) <= max(scale * 0.8, word.height * 0.6)]
        if matching:
            index = min(matching, key=lambda item: abs(
                word.center[1] - line_centers[item]))
            lines[index].append(word)
            line_centers[index] = sum(item.center[1]
                                      for item in lines[index]) / len(lines[index])
        else:
            lines.append([word])
            line_centers.append(word.center[1])

    result = [VisualLine(sorted(line, key=lambda word: (word.left, word.word_num)))
              for line in lines]
    result.sort(key=lambda line: (line.words[0].center[1], line.words[0].left))
    return result


def _bbox(words: list[WordBox]) -> dict[str, int] | None:
    if not words:
        return None
    left = min(word.left for word in words)
    top = min(word.top for word in words)
    right = max(word.right for word in words)
    bottom = max(word.bottom for word in words)
    return {"x": left, "y": top, "width": right - left, "height": bottom - top}


def _confidence(words: list[WordBox]) -> float | None:
    values = [word.confidence for word in words if word.confidence >= 0]
    return sum(values) / len(values) if values else None


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip(" :;-.,")


def _anchor(word: WordBox, patterns: tuple[str, ...]) -> bool:
    text = word.text.strip()
    token = text.strip(".:/-").lower()
    for pattern in patterns:
        if re.fullmatch(pattern, token, re.I):
            return True
        prefix = re.match(rf"^\s*(?:{pattern})\b", text, re.I)
        if prefix:
            suffix = text[prefix.end():].strip()
            if not suffix or re.match(r"^(?:[:#-]|\d|no\b|number\b|code\b)", suffix, re.I):
                return True
    return False


def _span_after(anchor: WordBox, line: VisualLine, *, max_words: int = 10) -> list[WordBox]:
    right = [word for word in line.words if word.center[0]
             > anchor.center[0] and word is not anchor]
    if right:
        return right[:max_words]
    return []


def _row_neighbours(anchor: WordBox, words: list[WordBox], *, max_words: int = 12) -> list[WordBox]:
    """Find right-side OCR boxes sharing the anchor's actual visual row."""
    nearby = []
    for word in words:
        if word is anchor or word.center[0] <= anchor.center[0]:
            continue
        overlap = min(anchor.bottom, word.bottom) - max(anchor.top, word.top)
        center_gap = abs(anchor.center[1] - word.center[1])
        if overlap > 0 or center_gap <= max(anchor.height, word.height) * 0.6:
            nearby.append(word)
    return sorted(nearby, key=lambda word: word.left)[:max_words]


def _amount_word_context(words: list[WordBox]) -> set[int]:
    context: set[int] = set()
    for word in words:
        if _anchor(word, (r"rupees?", r"amount\s+in\s+words")):
            context.update(id(item) for item in _row_neighbours(word, words))
    return context


def _candidate(
    field_name: str,
    words: list[WordBox],
    raw: str,
    normalizer: Callable[[str], object | None],
    score: float,
    method: str,
    *evidence: str,
) -> FieldCandidate | None:
    raw = _clean(raw)
    if not raw:
        return None
    value = normalizer(raw)
    if field_name == "payee_name" and isinstance(value, str):
        value = normalization.normalize_payee_name(_strip_date_cell_suffix(value))
    return FieldCandidate(field_name, raw, value, _confidence(words), _bbox(words), score, method, list(evidence))


_PAYEE_BOILERPLATE = re.compile(
    r"\b(?:payable|bearer|please|sign|above|branch(?:es)?|bank|signature|"
    r"date|dated|amount|rupees?|account|a/c|ifsc|routing|transit|cts|pay|payee|order|"
    r"only|hundred|thousand|lakhs?|crores?|million)\b",
    re.I,
)
_FIELD_LABEL = re.compile(
    r"\b(?:ifsc|ifs\s+code|date|dated|amount|rupees?|account|a\s*/?\s*c|"
    r"a\s*/?\s*[ce]|acct|cheque|check|routing|transit|micr|payable|please\s+sign|cts-?\d+)\b",
    re.I,
)


def _strip_date_cell_suffix(value: str) -> str:
    tokens = value.split()
    index = len(tokens)
    while index and re.fullmatch(r"[A-Z]\.?(?:[:;,])?", tokens[index - 1]):
        index -= 1
    suffix = [re.sub(r"[^A-Z]", "", token.upper()) for token in tokens[index:]]
    if len(suffix) >= 3 and set(suffix) <= {"D", "M", "Y", "X"}:
        return " ".join(tokens[:index])
    return value


def _plausible_payee(raw: str) -> bool:
    cleaned = _clean(_FIELD_LABEL.split(raw, maxsplit=1)[0])
    cleaned = _strip_date_cell_suffix(cleaned)
    if not cleaned or _PAYEE_BOILERPLATE.search(cleaned):
        return False
    if re.search(r"\d|₹|\$|\b(?:rs\.?|inr)\b", cleaned, re.I):
        return False
    if words_to_amount(cleaned) is not None:
        return False
    tokens = re.findall(r"[A-Za-z][A-Za-z'.&-]*", cleaned)
    return 1 <= len(tokens) <= 7 and any(len(token.strip("'.-&")) >= 2 for token in tokens)


def _payee_span(words: list[WordBox]) -> list[WordBox]:
    accepted: list[WordBox] = []
    for index, word in enumerate(words):
        text = word.text.strip()
        stop = re.search(r"\b(?:or\s*bearer|bearer|payable|please|sign|above|branch(?:es)?)\b", text, re.I)
        if stop:
            prefix = text[:stop.start()].strip(" :;,-")
            if prefix and _plausible_payee(prefix):
                accepted.append(replace(word, text=prefix))
            break
        if text.strip(".:,-").lower() == "or" and index + 1 < len(words) \
                and re.fullmatch(r"bearer[.:,-]*", words[index + 1].text.strip(), re.I):
            break
        if not accepted and text.strip(".:,-").lower() in {"to", "the", "order", "of", "pay", "payee"}:
            continue
        label = _FIELD_LABEL.search(text)
        if label:
            prefix = text[:label.start()].strip(" :;,-")
            if prefix and _plausible_payee(prefix):
                accepted.append(replace(word, text=prefix))
                break
            continue
        if re.search(r"\b(?:only|hundred|thousand|lakhs?|crores?|million|rupees?)\b", text, re.I):
            continue
        if not re.search(r"[A-Za-z]", text) or re.search(r"\d|₹|\$", text):
            continue
        if accepted and re.fullmatch(r"[A-Z]\.?(?:\s+[A-Z]\.?)?", text):
            run = 1
            for following in words[index + 1:index + 4]:
                if re.fullmatch(r"[A-Z]\.?(?:\s+[A-Z]\.?)?", following.text.strip()):
                    run += 1
                else:
                    break
            if run >= 3:
                break
        accepted.append(word)
    return accepted


def _amount_word_span(words: list[WordBox]) -> list[WordBox]:
    accepted: list[WordBox] = []
    for index, word in enumerate(words):
        text = word.text.strip()
        if re.search(r"(?:₹|\$|\b(?:rs\.?|inr)\b)", text, re.I):
            break
        if re.search(r"\d", text) and not re.fullmatch(r"\d{1,2}\s*/\s*100", text):
            break
        if re.search(r"\b(?:or\s+bearer|bearer|payable|please|sign|above|branch(?:es)?)\b", text, re.I):
            break
        if text.strip(".:,-").lower() == "or" and index + 1 < len(words) \
                and re.fullmatch(r"bearer[.:,-]*", words[index + 1].text.strip(), re.I):
            break
        accepted.append(word)
    return accepted


def _amount_words_candidates(lines: list[VisualLine]) -> list[FieldCandidate]:
    candidates: list[FieldCandidate] = []
    line_heights = [word.height for line in lines for word in line.words if word.height > 0]
    line_scale = sorted(line_heights)[len(line_heights) // 2] if line_heights else 16
    label_patterns = (r"rupees?", r"amount\s+in\s+words")
    all_words = [word for line in lines for word in line.words]

    for line_index, line in enumerate(lines):
        for anchor in line.words:
            if not _anchor(anchor, label_patterns):
                continue
            phrase_words = _amount_word_span(_row_neighbours(anchor, all_words))
            inline = re.match(
                r"^\s*(?:rupees?|amount\s+in\s+words)\s*[:\-]\s*(.+)$",
                anchor.text,
                re.I,
            )
            if inline:
                raw = _clean(inline.group(1))
                if raw:
                    candidate = _candidate(
                        "amount_in_words", [anchor], raw, lambda value: value,
                        0.82 if words_to_amount(raw) is not None else 0.72,
                        "amount_words_anchor", f"anchor:{anchor.text}", "inline_value",
                    )
                    if candidate:
                        candidates.append(candidate)
                continue
            previous_y = anchor.center[1]
            seen = {id(word) for word in phrase_words}
            complete = any(re.fullmatch(r"\s*(?:only|oly|oniy)[.,]?\s*", word.text, re.I)
                           for word in phrase_words)
            for following in (() if complete else lines[line_index + 1:line_index + 3]):
                if not following.words:
                    continue
                next_y = following.words[0].center[1]
                if next_y - previous_y > max(line_scale * 3.5, anchor.height * 4):
                    break
                if _FIELD_LABEL.search(following.text):
                    break
                continuation = _amount_word_span(following.words)
                continuation = [word for word in continuation if id(word) not in seen]
                if continuation:
                    seen.update(id(word) for word in continuation)
                    phrase_words.extend(continuation)
                    previous_y = next_y
                    if any(re.fullmatch(r"\s*(?:only|oly|oniy)[.,]?\s*", word.text, re.I)
                           for word in continuation):
                        break
            phrase_words.sort(key=lambda word: (word.top, word.left))
            raw = " ".join(word.text for word in phrase_words)
            if not raw:
                continue
            score = 0.82 if words_to_amount(raw) is not None else 0.72
            candidate = _candidate(
                "amount_in_words", phrase_words, raw, lambda value: value,
                score, "amount_words_anchor", f"anchor:{anchor.text}", "nearby_word_lines",
            )
            if candidate:
                candidates.append(candidate)

    return candidates


def _amount_numeric_span(words: list[WordBox]) -> list[WordBox]:
    numeric = [word for word in words if re.search(r"\d|₹|\$|\b(?:rs\.?|inr)\b", word.text, re.I)]
    return numeric or words


def _digit_value_span(words: list[WordBox]) -> list[WordBox]:
    numeric = [word for word in words if re.search(r"\d", word.text)]
    return numeric or words


def _anchored(
    field_name: str,
    lines: list[VisualLine],
    patterns: tuple[str, ...],
    normalizer: Callable[[str], object | None],
    *,
    value_filter: Callable[[str], bool] | None = None,
    excluded_word_ids: set[int] | None = None,
) -> list[FieldCandidate]:
    candidates: list[FieldCandidate] = []
    all_words = [word for line in lines for word in line.words]
    for line_index, line in enumerate(lines):
        for anchor in line.words:
            if not _anchor(anchor, patterns):
                continue
            value_words = _row_neighbours(anchor, all_words)
            if excluded_word_ids:
                value_words = [word for word in value_words if id(word) not in excluded_word_ids]
            inline_value = ""
            if not value_words and re.search(r":|\s-\s", anchor.text):
                inline_value = re.split(
                    r":|\s-\s", anchor.text, maxsplit=1)[1].strip()
            if field_name == "payee_name":
                value_words = _payee_span(value_words)
            elif field_name == "amount_in_words":
                value_words = _amount_word_span(value_words)
            elif field_name == "amount":
                value_words = _amount_numeric_span(value_words)
            elif field_name in {"cheque_number", "account_number", "routing_transit_number"}:
                value_words = _digit_value_span(value_words)
            if not value_words and not inline_value and line_index + 1 < len(lines):
                value_words = lines[line_index + 1].words[:10]
            if field_name == "payee_name":
                value_words = _payee_span(value_words)
            elif field_name == "amount_in_words":
                value_words = _amount_word_span(value_words)
            elif field_name == "amount":
                value_words = _amount_numeric_span(value_words)
            elif field_name in {"cheque_number", "account_number", "routing_transit_number"}:
                value_words = _digit_value_span(value_words)
            raw = inline_value or " ".join(word.text for word in value_words)
            if inline_value:
                value_words = [anchor]
            if field_name == "payee_name" and not _plausible_payee(raw):
                continue
            if value_filter and not value_filter(raw):
                continue
            candidate = _candidate(
                field_name, value_words, raw, normalizer, 0.55,
                "anchor_spatial", f"anchor:{anchor.text}", "right_or_next_line",
            )
            if candidate:
                candidates.append(candidate)
    return candidates


def _pattern_candidates(
    field_name: str,
    lines: list[VisualLine],
    pattern: re.Pattern[str],
    normalizer: Callable[[str], object | None],
    score: float,
    method: str,
) -> list[FieldCandidate]:
    candidates: list[FieldCandidate] = []
    for line in lines:
        for match in pattern.finditer(line.text):
            raw = match.group(0)
            matched_words = [word for word in line.words if re.search(
                re.escape(raw), word.text, re.I)]
            candidate = _candidate(field_name, matched_words, raw, normalizer, score, method, "format_pattern")
            if candidate is not None and candidate.value is not None:
                candidates.append(candidate)
    return candidates


def _numeric_tokens(lines: list[VisualLine]) -> list[tuple[str, list[WordBox]]]:
    result: list[tuple[str, list[WordBox]]] = []
    pattern = re.compile(
        r"(?:₹|rs\.?|inr)?\s*[0-9][0-9,]*(?:\.[0-9]{1,2})?\s*(?:/-)?", re.I)
    for line in lines:
        for word in line.words:
            for match in pattern.finditer(word.text):
                result.append((match.group(0), [word]))
    return result


def _date_box_candidates(lines: list[VisualLine]) -> list[FieldCandidate]:
    """Join adjacent digit boxes into a date only when they form a valid date."""
    candidates: list[FieldCandidate] = []
    for line in lines:
        fragments = [(word, word.text.strip()) for word in line.words
                     if re.fullmatch(r"\s*[\d/.,-]{1,8}\s*", word.text)]
        groups: list[list[tuple[WordBox, str]]] = []
        for item in fragments:
            word, _ = item
            if groups:
                previous = groups[-1][-1][0]
                gap = word.left - previous.right
                same_row = abs(word.center[1] - previous.center[1]) <= max(word.height, previous.height)
                if same_row and gap <= max(8, max(word.height, previous.height) * 1.5):
                    groups[-1].append(item)
                    continue
            groups.append([item])

        for group in groups:
            value = group[0][1]
            for (previous, _), (current, fragment) in zip(group, group[1:]):
                duplicate = 0
                if previous.right > current.left:
                    for size in range(1, min(len(value), len(fragment), 3) + 1):
                        if value.endswith(fragment[:size]):
                            duplicate = size
                value += fragment[duplicate:]
            if len(re.sub(r"\D", "", value)) != 8:
                continue
            normalized = normalization.normalize_date(value)
            if normalized is not None:
                candidates.append(_candidate(
                    "date", [word for word, _ in group], value,
                    normalization.normalize_date, 0.62, "date_box_sequence",
                    "adjacent_eight_digit_boxes",
                ))
    return [candidate for candidate in candidates if candidate is not None]


def _ifsc_value(raw: str) -> str | None:
    match = re.search(r"\b([A-Z]{4}[0O][A-Z0-9]{6})\b", raw, re.I)
    if not match:
        return None
    code = match.group(1).upper()
    return code[:4] + "0" + code[5:]


def _micr_candidates(lines: list[VisualLine], account_candidates: list[FieldCandidate]) -> list[FieldCandidate]:
    """Admit long numeric strings only from the OCR's final visual lines."""
    candidates: list[FieldCandidate] = []
    account_values = {str(candidate.value) for candidate in account_candidates if candidate.value is not None}
    start = max(0, len(lines) - 2)
    for line_index, line in enumerate(lines[start:], start=start):
        if re.search(r"\b(?:account|acct|a\s*/?\s*c)\b", line.text, re.I):
            continue
        numeric_words = [word for word in line.words if re.search(r"\d", word.text)]
        raw = " ".join(word.text for word in numeric_words)
        digits = re.sub(r"\D", "", raw)
        if not 15 <= len(digits) <= 32 or digits in account_values:
            continue
        candidate = _candidate(
            "micr", numeric_words, raw, lambda value: re.sub(r"\D", "", value),
            0.72, "micr_bottom_line", "long_numeric_structure", "bottom_visual_line",
        )
        if candidate is not None:
            candidates.append(candidate)
    return candidates


def _deduplicate(candidates: list[FieldCandidate]) -> list[FieldCandidate]:
    best: dict[tuple[str, str], FieldCandidate] = {}
    for candidate in candidates:
        key = (str(candidate.value), candidate.raw_value.lower())
        if key not in best or candidate.score > best[key].score:
            best[key] = candidate
    return list(best.values())


def extract_candidates(words: list[WordBox], raw_text: str = "") -> dict[str, list[FieldCandidate]]:
    lines = build_visual_lines(words, raw_text)
    candidates: dict[str, list[FieldCandidate]] = {name: [] for name in (
        "cheque_number", "date", "payee_name", "amount", "amount_in_words",
        "account_number", "ifsc", "micr", "routing_transit_number",
    )}

    date_pattern = re.compile(
        r"(?<!\d)(?:\d{1,4}[/\-.]\d{1,2}[/\-.]\d{1,4}|\d{1,2}[-/ ]+[A-Za-z]{3,9}[-/ ]+\d{2,4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}|\d{8})(?!\d)", re.I)
    candidates["date"].extend(
        _anchored("date", lines, (r"date", r"dated"), normalization.normalize_date))
    candidates["date"].extend(_pattern_candidates(
        "date", lines, date_pattern, normalization.normalize_date, 0.42, "format_pattern"))
    candidates["date"].extend(_date_box_candidates(lines))

    candidates["ifsc"].extend(_pattern_candidates(
        "ifsc", lines, re.compile(r"\b[A-Z]{4}[0O][A-Z0-9]{6}\b", re.I), _ifsc_value,
        0.72, "ifsc_pattern"))
    candidates["ifsc"].extend(
        _anchored("ifsc", lines, (r"ifsc", r"ifs"), _ifsc_value,
                  value_filter=lambda value: _ifsc_value(value) is not None))

    candidates["cheque_number"].extend(_anchored(
        "cheque_number", lines, (r"cheque", r"check", r"chq", r"serial",
                                 r"cheque\s+no\.?", r"check\s+no\.?", r"chq\s+no\.?"),
        normalization.normalize_cheque_number,
        value_filter=lambda value: 4 <= len(re.sub(r"\D", "", value)) <= 12,
    ))
    candidates["account_number"].extend(_anchored(
        "account_number", lines, (r"account", r"a/?c", r"acct",
                                   r"account\s+no\.?", r"a\s*/?\s*c\s+no\.?"),
        normalization.normalize_account_number,
        value_filter=lambda value: len(re.sub(r"\D", "", value)) >= 6,
    ))
    candidates["routing_transit_number"].extend(_anchored(
        "routing_transit_number", lines, (r"routing",
                                          r"transit", r"routing/?transit", r"micr"),
        normalization.normalize_routing_transit_number,
        value_filter=lambda value: len(re.sub(r"\D", "", value)) >= 6,
    ))

    numeric_candidates: list[FieldCandidate] = []
    for raw, matched_words in _numeric_tokens(lines):
        digits = re.sub(r"\D", "", raw)
        explicit_currency = bool(re.search(r"(?:₹|\brs\.?\b|\binr\b)", raw, re.I))
        amount_shaped = bool(re.fullmatch(r"\s*\d{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?\s*(?:/-)?\s*", raw)
                             or re.fullmatch(r"\s*\d+\.\d{1,2}\s*", raw))
        if 9 <= len(digits) <= 18 and not re.search(r"[,./₹]", raw):
            candidates["account_number"].append(_candidate(
                "account_number", matched_words, raw, normalization.normalize_account_number,
                0.20, "numeric_pattern", "unlabelled_account_length",
            ))
        if (explicit_currency or amount_shaped) and normalization.normalize_amount(raw) is not None:
            numeric_candidates.append(_candidate(
                "amount", matched_words, raw, normalization.normalize_amount,
                0.78 if explicit_currency else 0.56, "numeric_amount_pattern",
                "currency_marker" if explicit_currency else "grouped_or_decimal_amount",
            ))
    candidates["amount"].extend(candidate for candidate in numeric_candidates if candidate is not None)

    labeled_account_values = {str(candidate.value) for candidate in candidates["account_number"]
                              if candidate.value is not None and candidate.method == "anchor_spatial"}
    candidates["account_number"] = [
        candidate for candidate in candidates["account_number"]
        if candidate.method != "numeric_pattern" or str(candidate.value) not in labeled_account_values
    ]

    candidates["amount"].extend(_anchored(
        "amount", lines, (r"amount(?!\s+in\s+words)", r"rupees?", r"rs",
                          r"inr"), normalization.normalize_amount,
    ))
    candidates["amount_in_words"].extend(_amount_words_candidates(lines))

    payee_anchors = (r"pay", r"payee", r"beneficiary", r"order",
                     r"pay\s+to(?:\s+the\s+order\s+of)?")
    candidates["payee_name"].extend(_anchored(
        "payee_name", lines, payee_anchors, normalization.normalize_payee_name,
        excluded_word_ids=_amount_word_context([word for line in lines for word in line.words])))
    for line in lines:
        payee_words = [word for word in line.words
                       if id(word) not in _amount_word_context([item for visual_line in lines for item in visual_line.words])]
        payee_text = _clean(_FIELD_LABEL.split(" ".join(word.text for word in payee_words), maxsplit=1)[0])
        instruction_line = re.search(r"\b(?:please\s+sign|payable\s+at\s+par|signature|cts-?\d+)\b", line.text, re.I)
        if (not instruction_line
            and len(re.findall(r"[A-Za-z][A-Za-z'.&-]*", payee_text)) >= 2
            and _plausible_payee(payee_text)):
            candidates["payee_name"].append(_candidate(
                "payee_name", _payee_span(payee_words), payee_text, normalization.normalize_payee_name,
                0.12, "text_pattern", "non_label_text",
            ))

    candidates["micr"].extend(_micr_candidates(lines, candidates["account_number"]))

    if not words and raw_text:
        fallback_fields = {
            "date": normalization.normalize_date,
            "cheque_number": normalization.normalize_cheque_number,
            "account_number": normalization.normalize_account_number,
            "amount": normalization.normalize_amount,
            "payee_name": normalization.normalize_payee_name,
            "amount_in_words": lambda value: value,
            "ifsc": _ifsc_value,
        }
        for field_name, normalizer in fallback_fields.items():
            if field_name == "ifsc":
                match = re.search(r"\b[A-Z]{4}[0O][A-Z0-9]{6}\b", raw_text, re.I)
                raw = match.group(0) if match else None
            elif field_name == "payee_name":
                raw = field_parsers.parse_field_from_text(field_name, raw_text)
                if raw and not _plausible_payee(raw):
                    raw = None
            elif field_name == "date":
                raw = field_parsers.parse_field_from_text(field_name, raw_text)
                if not raw:
                    raw = field_parsers.parse_unlabelled_date(raw_text)
            elif field_name == "ifsc":
                match = re.search(r"\b[A-Z]{4}[0O][A-Z0-9]{6}\b", raw_text, re.I)
                raw = match.group(0) if match else None
            elif field_name == "amount":
                amount_match = re.search(
                    r"(?:amount|rupees?|rs\.?|inr|₹)\s*[:\-]?\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)",
                    raw_text,
                    re.I,
                )
                raw = amount_match.group(1) if amount_match else None
            else:
                raw = field_parsers.parse_field_from_text(field_name, raw_text)
            if raw:
                candidates[field_name].append(_candidate(
                    field_name, [], raw, normalizer, 0.2, "text_fallback", "raw_text_label",
                ))

    if not words:
        candidates = {
            name: [candidate for candidate in values if candidate is not None
                   and candidate.method == "text_fallback"]
            for name, values in candidates.items()
        }
    return {name: _deduplicate([candidate for candidate in values if candidate is not None])
            for name, values in candidates.items()}
