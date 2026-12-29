"""Suite 05 - response bid: tiered capacity price, minimum response rate, default penalty."""
from . import AmpError
from .common import round_half_up_div


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def validate_bid(bid):
    for key in ("bid_id", "event_id", "participant_id", "offered_kw", "tiers",
                "min_response_rate", "penalty_cents_per_kwh"):
        if key not in bid:
            raise AmpError("BID_INVALID", "missing " + key)
    if not isinstance(bid["offered_kw"], int) or isinstance(bid["offered_kw"], bool) or bid["offered_kw"] <= 0:
        raise AmpError("BID_INVALID", "offered_kw")
    if not _is_num(bid["min_response_rate"]) or not (0 < bid["min_response_rate"] <= 1):
        raise AmpError("BID_MIN_RATE", str(bid["min_response_rate"]))
    if not _is_num(bid["penalty_cents_per_kwh"]) or bid["penalty_cents_per_kwh"] < 0:
        raise AmpError("BID_PENALTY", str(bid["penalty_cents_per_kwh"]))
    tiers = bid["tiers"]
    if not isinstance(tiers, list) or not tiers:
        raise AmpError("BID_TIER_INVALID", "tiers")
    cursor = 0
    for tier in tiers:
        if not isinstance(tier, dict):
            raise AmpError("BID_TIER_INVALID", "tier must be dict")
        lo, hi, price = tier.get("from_kw"), tier.get("to_kw"), tier.get("price_cents_per_kwh")
        if not isinstance(lo, int) or not isinstance(hi, int) or not _is_num(price):
            raise AmpError("BID_TIER_INVALID", str(tier))
        if lo != cursor:
            raise AmpError("BID_TIER_GAP", "%s:%s" % (lo, cursor))
        if hi <= lo:
            raise AmpError("BID_TIER_INVALID", "to_kw must exceed from_kw")
        if price < 0:
            raise AmpError("BID_TIER_INVALID", "price must be >= 0")
        cursor = hi
    if cursor != bid["offered_kw"]:
        raise AmpError("BID_TIER_GAP", "coverage=%s offered=%s" % (cursor, bid["offered_kw"]))
    return True


def tiered_price(bid, kw):
    """Price for `kw` units, applying tiered marginal prices (cents per kWh)."""
    if kw < 0:
        raise AmpError("BID_BAD_KW", str(kw))
    total = 0.0
    for tier in bid["tiers"]:
        lo, hi = tier["from_kw"], tier["to_kw"]
        take = min(max(kw, lo), hi) - lo
        if take > 0:
            total += take * tier["price_cents_per_kwh"]
    return round(total, 2)


def settle_bid(bid, response_kw):
    """Settle one bid response: payment, penalty and net amount in cents."""
    validate_bid(bid)
    response_kw = max(0, min(response_kw, bid["offered_kw"]))
    required = bid["min_response_rate"] * bid["offered_kw"]
    meets = response_kw >= required
    payment = tiered_price(bid, response_kw)
    penalty = 0.0
    if not meets:
        short = required - response_kw
        penalty = round_half_up_div(int(round(short * 100)), 100) * float(bid["penalty_cents_per_kwh"])
    net = round(payment - penalty, 2)
    return {"response_kw": response_kw, "meets_min": meets, "payment_cents": payment,
            "penalty_cents": round(penalty, 2), "net_cents": net}
