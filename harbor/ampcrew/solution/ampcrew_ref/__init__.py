"""AmpCrew reference implementation (Apache-2.0, synthetic data only)."""


class AmpError(Exception):
    """Domain error carrying a stable machine-readable code."""

    def __init__(self, code, detail=""):
        super().__init__(code)
        self.code = code
        self.detail = str(detail)

    def __str__(self):
        return self.code + ((": " + self.detail) if self.detail else "")
