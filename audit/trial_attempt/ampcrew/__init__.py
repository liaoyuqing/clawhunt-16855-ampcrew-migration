"""AmpCrew migration engine - candidate package. Implement per instruction.md."""


class AmpError(Exception):
    def __init__(self, code, detail=""):
        super().__init__(code)
        self.code = code
        self.detail = str(detail)


from . import common, assets, metering, baseline, events, bids, aggregate, verify, recon, batch, migration  # noqa: E402,F401
