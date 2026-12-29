class Rejected(Exception):
    """The platform definitely did NOT create the post. Safe to retry."""

class Unknown(Exception):
    """The request may or may not have succeeded. Never retried blindly (duplicate risk)."""
