"""Messages for the student, in Arabic. Anything else that goes wrong is logged and shown as an unexpected error."""


class UserError(Exception):
    pass


class AIError(UserError):
    """No provider could answer."""


class Cancelled(Exception):
    """The student stopped the work."""
