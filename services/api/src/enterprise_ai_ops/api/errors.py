import logging
from typing import Final, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.status import (
    HTTP_400_BAD_REQUEST,
    HTTP_401_UNAUTHORIZED,
    HTTP_403_FORBIDDEN,
    HTTP_404_NOT_FOUND,
    HTTP_422_UNPROCESSABLE_CONTENT,
    HTTP_500_INTERNAL_SERVER_ERROR,
    HTTP_503_SERVICE_UNAVAILABLE,
)

PROBLEM_MEDIA_TYPE: Final = "application/problem+json"
logger = logging.getLogger(__name__)


class APIError(Exception):
    status: int
    code: str
    title: str
    detail: str

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or self.detail)
        self.detail = detail or self.detail


class InvalidRequestError(APIError):
    status = HTTP_400_BAD_REQUEST
    code = "invalid_request"
    title = "Invalid request"
    detail = "The request is invalid."


class AuthenticationError(APIError):
    status = HTTP_401_UNAUTHORIZED
    code = "unauthenticated"
    title = "Authentication required"
    detail = "A valid bearer token is required."


class PolicyDeniedError(APIError):
    status = HTTP_403_FORBIDDEN
    code = "policy_denied"
    title = "Permission denied"
    detail = "The authenticated principal is not authorized for this resource."


class ResourceNotFoundError(APIError):
    status = HTTP_404_NOT_FOUND
    code = "not_found"
    title = "Resource not found"
    detail = "The requested resource was not found."


class ServiceUnavailableError(APIError):
    status = HTTP_503_SERVICE_UNAVAILABLE
    code = "unavailable"
    title = "Service unavailable"
    detail = "A required service is unavailable."


def _correlation_id(request: Request) -> str:
    value = getattr(request.state, "correlation_id", "")
    return str(value)


def _problem(
    request: Request,
    *,
    status: int,
    code: str,
    title: str,
    detail: str,
) -> JSONResponse:
    correlation_id = _correlation_id(request)
    return JSONResponse(
        status_code=status,
        content={
            "type": f"urn:enterprise-ai-ops:error:{code}",
            "title": title,
            "status": status,
            "detail": detail,
            "instance": request.url.path,
            "code": code,
            "correlationId": correlation_id,
        },
        headers={"X-Correlation-Id": correlation_id},
        media_type=PROBLEM_MEDIA_TYPE,
    )


def install_error_handlers(app: FastAPI) -> None:
    async def api_error_handler(request: Request, exc: Exception) -> JSONResponse:
        error = cast(APIError, exc)
        return _problem(
            request,
            status=error.status,
            code=error.code,
            title=error.title,
            detail=error.detail,
        )

    async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
        del exc
        return _problem(
            request,
            status=HTTP_422_UNPROCESSABLE_CONTENT,
            code="invalid_request",
            title="Invalid request",
            detail="Request validation failed.",
        )

    async def http_error_handler(request: Request, exc: Exception) -> JSONResponse:
        status = cast(StarletteHTTPException, exc).status_code
        if status == HTTP_404_NOT_FOUND:
            error: APIError = ResourceNotFoundError()
        elif status == HTTP_401_UNAUTHORIZED:
            error = AuthenticationError()
        elif status == HTTP_403_FORBIDDEN:
            error = PolicyDeniedError()
        else:
            return _problem(
                request,
                status=status,
                code="invalid_request",
                title="Request failed",
                detail="The request could not be completed.",
            )
        return _problem(
            request,
            status=error.status,
            code=error.code,
            title=error.title,
            detail=error.detail,
        )

    async def permission_error_handler(request: Request, exc: Exception) -> JSONResponse:
        del exc
        error = PolicyDeniedError()
        return _problem(
            request,
            status=error.status,
            code=error.code,
            title=error.title,
            detail=error.detail,
        )

    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled API request failure", exc_info=exc)
        return _problem(
            request,
            status=HTTP_500_INTERNAL_SERVER_ERROR,
            code="internal_error",
            title="Internal server error",
            detail="An unexpected error occurred.",
        )

    app.add_exception_handler(APIError, api_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
    app.add_exception_handler(PermissionError, permission_error_handler)
    app.add_exception_handler(Exception, unexpected_error_handler)
