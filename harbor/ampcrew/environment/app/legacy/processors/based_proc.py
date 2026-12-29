"""Legacy baseline processor: flat average baseline over a day."""


def flat_baseline(load_kw):
    if not load_kw:
        return 0.0
    return round(sum(load_kw) / float(len(load_kw)), 1)
