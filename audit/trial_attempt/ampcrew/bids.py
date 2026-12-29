"""Response bids: tiered pricing, minimum response rate and penalties."""
from . import AmpError
from .common import is_int, is_number, round_half_up

REQUIRED_KEYS = ("bid_id", "event_id", "participant_id", "offered_kw", "tiers",
                 "min_response_rate", "penalty_cents_per_kwh")


def validate_bid(bid):
    if not isinstance(bid, dict):
        raise AmpError("BID_INVALID", "bid must be a dict")
    for key in REQUIRED_KEYS:
        if key not in bid:
            raise AmpError("BID_INVALID", "missing %s" % key)
    offered = bid["offered_kw"]
    if not is_int(offered) or offered <= 0:
        raise AmpError("BID_INVALID", "offered_kw must be a positive int")
    rate = bid["min_response_rate"]
    if not is_number(rate) or not (0 < rate <= 1):
        raise AmpError("BID_MIN_RATE", str(rate))
    penalty = bid["penalty_cents_per_kwh"]
    if not is_number(penalty) or penalty < 0:
        raise AmpError("BID_PENALTY", str(penalty))
    tiers = bid["tiers"]
    if not isinstance(tiers, list) or not tiers:
        raise AmpError("BID_INVALID", "tiers must be a non-empty list")
    cursor = 0
    for tier in tiers:
        if not isinstance(tier, dict):
            raise AmpError("BID_TIER_INVALID")
        for key in ("from_kw", "to_kw", "price_cents_per_kwh"):
            if key not in tier:
                raise AmpError("BID_TIER_INVALID", "missing %s" % key)
        lo = tier["from_kw"]
        hi = tier["to_kw"]
        price = tier["price_cents_per_kwh"]
        if not is_int(lo) or not is_int(hi):
            raise AmpError("BID_TIER_INVALID", "tier bounds must be ints")
        if not is_number(price):
            raise AmpError("BID_TIER_INVALID", "tier price must be numeric")
        if hi <= lo or price < 0:
            raise AmpError("BID_TIER_INVALID")
        if lo != cursor:
            raise AmpError("BID_TIER_GAP", "expected from_kw %s got %s" % (cursor, lo))
        cursor = hi
    if cursor != offered:
        raise AmpError("BID_TIER_GAP", "tiers end at %s, offered_kw is %s" % (cursor, offered))
    return True


def tiered_price(bid, kw):
    validate_bid(bid)
    if not is_number(kw) or kw < 0:
        raise AmpError("BID_BAD_KW", str(kw))
    total = 0.0
    for tier in bid["tiers"]:
        lo = tier["from_kw"]
        hi = tier["to_kw"]
        take = min(max(kw, lo), hi) - lo
        if take > 0:
            total += take * tier["price_cents_per_kwh"]
    return round(total, 2)


def settle_bid(bid, response_kw):
    validate_bid(bid)
    if not is_number(response_kw):
        raise AmpError("BID_BAD_KW", str(response_kw))
    offered = bid["offered_kw"]
    response = min(max(response_kw, 0), offered)
    required = bid["min_response_rate"] * offered
    meets = response >= required
    payment = tiered_price(bid, response)
    penalty = 0.0
    if not meets:
        short = required - response
        penalty = round_half_up(short * 100) / 100.0 * bid["penalty_cents_per_kwh"]
    net = payment - penalty
    return {"response_kw": response, "meets_min": meets, "payment_cents": payment,
            "penalty_cents": penalty, "net_cents": net}
