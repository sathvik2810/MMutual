from app.services.validation.validators.micr_validator import check_micr


def test_micr_not_checked_when_missing():
    assert check_micr({}).status == "NOT_CHECKED"


def test_micr_conflict_fails_with_extraction_evidence():
    result = check_micr(
        {"micr": {"value": "123456789123456789012"}},
        {"micr_cheque_number": {"status": "CONFLICT"}},
    )
    assert result.status == "FAIL"
    assert result.details["extraction_status"] == "CONFLICT"


def test_micr_consistent_evidence_passes():
    result = check_micr(
        {"micr": {"value": "123456789123456789012"}},
        {"micr_cheque_number": {"status": "PASS"}},
    )
    assert result.status == "PASS"


def test_short_micr_is_warning_not_silent_pass():
    result = check_micr({"micr": {"value": "123456"}})
    assert result.status == "WARNING"
