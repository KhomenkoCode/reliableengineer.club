class ClubException(Exception):
    default_code = "error"
    default_title = "Something went wrong"
    default_message = "Nobody knows what happened :("

    def __init__(self, code=None, title=None, message=None, data=None):
        self.code = code or self.default_code
        self.title = title or self.default_title
        self.message = message or self.default_message
        self.data = data or {}


class BadRequest(ClubException):
    default_code = "bad-request"
    default_title = "Invalid request parameter"
    default_message = "Something broke"


class NotFound(ClubException):
    default_code = "not-found"
    default_title = "Not found"
    default_message = ""


class AccessDenied(ClubException):
    default_code = "access-forbidden"
    default_title = "You're not allowed here"
    default_message = "Tsk-tsk"


class RateLimitException(ClubException):
    default_code = "rate-limit"
    default_title = "You've created too many posts or comments today"
    default_message = "Please stop"


class ContentDuplicated(ClubException):
    default_code = "duplicated-content"
    default_title = "Duplicate detected!"
    default_message = "Looks like you're trying to publish the same thing again. " \
                      "Please check that everything is right."


class InsufficientFunds(ClubException):
    default_code = "insufficient-funds"
    default_title = "Insufficient funds"


class URLParsingException(ClubException):
    default_code = "url-parser-exception"
    default_title = "Couldn't parse the URL"
    default_message = ""


class InvalidCode(ClubException):
    default_code = "invalid-code"
    default_title = "You entered the wrong code"
    default_message = "Enter it again or request a new one. Codes are deleted after several wrong attempts"


class ApiInsufficientFunds(ClubException):
    default_code = "api-insufficient-funds"
    default_title = "Insufficient funds"


class ApiException(ClubException):
    default_message = None
    status_code = 400


class ApiNotFound(ApiException):
    default_code = "not-found"
    default_title = "Not found"
    status_code = 404


class ApiBadRequest(ClubException):
    default_code = "bad-request"
    default_title = "Invalid request parameter"


class ApiAuthRequired(ApiException):
    default_code = "api-auth-required"
    default_title = "Auth Required"


class ApiAccessDenied(ApiException):
    default_code = "api-access-denied"
    default_title = "Access Denied"

