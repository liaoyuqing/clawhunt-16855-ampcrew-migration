"""Legacy aggregate processor: sums regional capacity before the new constraint model."""


def available_by_region(asset_rows):
    out = {}
    for row in asset_rows:
        region = row.get("region", "R1")
        out[region] = out.get(region, 0) + int(row.get("rated_kw", 0))
    return out
