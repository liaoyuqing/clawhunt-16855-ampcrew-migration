"""Response verification and subsidy calculation."""
from . import AmpError
from .common import is_number


def response_amount(baseline_kw, actual_kw):
    if not is_number(baseline_kw) or not is_number(actual_kw):
        raise AmpError("VERIFY_BAD_INPUT", "baseline and actual must be numeric")
    return max(0.0, round(baseline_kw - actual_kw, 2))


def settlement_amount(response_kwh, price_cents_per_kwh, assessment_cents=0):
    if (not is_number(response_kwh) or not is_number(price_cents_per_kwh)
            or not is_number(assessment_cents)):
        raise AmpError("VERIFY_BAD_INPUT", "inputs must be numeric")
    gross = round(response_kwh * price_cents_per_kwh, 2)
    assessment = assessment_cents
    subsidy = round(max(0, gross - assessment), 2)
    return {"gross_cents": gross, "assessment_cents": assessment, "subsidy_cents": subsidy}


def verify_event(base_curve, actual_curve, price_cents_per_kwh, assessment_cents=0):
    if len(base_curve) != len(actual_curve):
        raise AmpError("VERIFY_LENGTH", "%s != %s" % (len(base_curve), len(actual_curve)))
    responses = [response_amount(base, actual)
                 for base, actual in zip(base_curve, actual_curve)]
    total_kwh = round(sum(responses) * 0.25, 2)
    settlement = settlement_amount(total_kwh, price_cents_per_kwh, assessment_cents)
    return {"response": responses, "response_kw": responses, "responses": responses,
            "total_kwh": total_kwh, "settlement": settlement, "meets": total_kwh > 0, "ok": True}
