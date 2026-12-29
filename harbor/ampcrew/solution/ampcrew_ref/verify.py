"""Suite 07 - response verification and subsidy: response = baseline - actual; subsidy arithmetic."""
from . import AmpError


def response_amount(baseline_kw, actual_kw):
    """Response volume = baseline minus actual, floored at zero."""
    if not isinstance(baseline_kw, (int, float)) or not isinstance(actual_kw, (int, float)):
        raise AmpError("VERIFY_BAD_INPUT", "numeric required")
    return max(0.0, round(baseline_kw - actual_kw, 2))


def settlement_amount(response_kwh, price_cents_per_kwh, assessment_cents=0):
    """Subsidy = response_kwh * price - assessment, never negative."""
    gross = response_kwh * price_cents_per_kwh
    net = gross - assessment_cents
    return {"gross_cents": round(gross, 2), "assessment_cents": round(assessment_cents, 2),
            "subsidy_cents": round(max(0.0, net), 2)}


def verify_event(base_curve, actual_curve, price_cents_per_kwh, assessment_cents=0):
    """Compute per-slot response and total subsidy for one event."""
    if len(base_curve) != len(actual_curve):
        raise AmpError("VERIFY_LENGTH", "%d!=%d" % (len(base_curve), len(actual_curve)))
    slots = []
    total_kwh = 0.0
    for i, (b, a) in enumerate(zip(base_curve, actual_curve)):
        r = response_amount(b, a)
        total_kwh += r * 0.25
        slots.append({"slot": i, "baseline_kw": b, "actual_kw": a, "response_kw": r})
    total_kwh = round(total_kwh, 2)
    money = settlement_amount(total_kwh, price_cents_per_kwh, assessment_cents)
    return {"slots": slots, "total_kwh": total_kwh, "settlement": money,
            "meets": total_kwh > 0, "ok": True}
