"""One error type; the HTTP layer turns it into {"ok": false, "error": {...}}."""

HTTP_STATUS = {
    "invalid_request": 400,
    "needs_clarification": 400,
    "forbidden": 403,
    "not_found": 404,
}


class ToolError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        assert code in HTTP_STATUS
        self.code = code
        self.message = message


def invalid(msg):
    return ToolError("invalid_request", msg)


def forbidden(msg):
    return ToolError("forbidden", msg)


def not_found(msg):
    return ToolError("not_found", msg)


def clarify(msg):
    return ToolError("needs_clarification", msg)
