// Typed errors, mapped from the API's stable error codes (docs/api-errors.md), then from the HTTP status.

export interface ErrorInit {
  code?: string
  status?: number
  details?: unknown
  headers?: Headers
}

export class SuperstepError extends Error {
  readonly code: string
  readonly status?: number
  readonly details?: unknown
  readonly headers?: Headers

  constructor(message: string, init: ErrorInit = {}) {
    super(message)
    this.name = new.target.name
    this.code = init.code ?? 'UNKNOWN'
    this.status = init.status
    this.details = init.details
    this.headers = init.headers
  }
}

/** Missing base URL, token or workflow id. */
export class ConfigError extends SuperstepError {}
/** The request did not reach the server, or the response was not the API envelope. */
export class APIConnectionError extends SuperstepError {}
/** 401 TRIGGER_TOKEN_INVALID: missing, invalid or revoked token, or a token of another workflow. */
export class AuthenticationError extends SuperstepError {}
/** 403: the authenticated caller is not allowed to use this resource or origin. */
export class PermissionDeniedError extends SuperstepError {}
/** 404, e.g. RUN_NOT_FOUND or SCHEDULE_NOT_FOUND. */
export class NotFoundError extends SuperstepError {}
/** 400 / 422: RUN_INPUT_INVALID, SCHEDULE_CRON_INVALID, SCHEDULE_LIMIT, VALIDATION_ERROR (see `details`). */
export class InvalidRequestError extends SuperstepError {}
/** 413 RUN_INPUT_TOO_LARGE. */
export class PayloadTooLargeError extends SuperstepError {}
/** 5xx, e.g. INTERNAL_ERROR. */
export class ServerError extends SuperstepError {}

/** 429 RATE_LIMITED. `retryAfter` is the number of seconds to wait. */
export class RateLimitError extends SuperstepError {
  get retryAfter(): number | undefined {
    const value = Number(this.headers?.get('retry-after'))
    return Number.isFinite(value) && this.headers?.has('retry-after') ? value : undefined
  }
}

/** `runAndWait` / `wait` gave up before the run finished. `run` is the last state seen. */
export class WaitTimeoutError<R = unknown> extends SuperstepError {
  readonly run: R
  constructor(message: string, run: R) {
    super(message, { code: 'WAIT_TIMEOUT' })
    this.run = run
  }
}

type ErrorClass = new (message: string, init?: ErrorInit) => SuperstepError

export const BY_CODE: Record<string, ErrorClass> = {
  TRIGGER_TOKEN_INVALID: AuthenticationError,
  RUN_NOT_FOUND: NotFoundError,
  WORKFLOW_NOT_FOUND: NotFoundError,
  NOT_FOUND: NotFoundError,
  RUN_INPUT_INVALID: InvalidRequestError,
  CALLBACK_URL_INVALID: InvalidRequestError,
  VALIDATION_ERROR: InvalidRequestError,
  BAD_REQUEST: InvalidRequestError,
  RUN_INPUT_TOO_LARGE: PayloadTooLargeError,
  PAYLOAD_TOO_LARGE: PayloadTooLargeError,
  RATE_LIMITED: RateLimitError,
  INTERNAL_ERROR: ServerError,
  SCHEDULE_NOT_FOUND: NotFoundError,
  SCHEDULE_CRON_INVALID: InvalidRequestError,
  SCHEDULE_LIMIT: InvalidRequestError,
  // Dataset Connected v1
  AUTH_REQUIRED: AuthenticationError,
  AUTH_TOKEN_INVALID: AuthenticationError,
  DATASET_TOKEN_SCOPE: PermissionDeniedError,
  DATASET_GRANT_DENIED: PermissionDeniedError,
  DATASET_NODE_ARGUMENTS_INVALID: InvalidRequestError,
  DATASET_FILTER_INVALID: InvalidRequestError,
  DATASET_SUMMARY_INVALID: InvalidRequestError,
  DATASET_UPSERT_KEY_INVALID: InvalidRequestError,
  DATASET_COLUMN_READ_ONLY: InvalidRequestError,
  DATASET_COLUMN_RULE_VIOLATION: InvalidRequestError,
  DATASET_VALUE_INVALID: InvalidRequestError,
  DATASET_ROW_NOT_FOUND: NotFoundError,
  DATASET_BINDING_SCHEMA_MISMATCH: SuperstepError,
  DATASET_SCHEMA_CONFLICT: SuperstepError,
  DATASET_RELATION_REFERENCED: SuperstepError,
  DATASET_RELATION_DISABLED: PermissionDeniedError,
  DATASET_RELATION_TARGET_INVALID: NotFoundError,
  DATASET_RECEIPT_CONFLICT: SuperstepError,
  DATASET_UNIQUE_CONFLICT: SuperstepError,
  DATASET_ROW_LIMIT: SuperstepError,
  DATASET_ROW_TOO_LARGE: PayloadTooLargeError,
  WORKFLOW_TOO_LARGE: PayloadTooLargeError,
  // Storage v1
  STORAGE_DISABLED: NotFoundError,
  STORAGE_FILE_NOT_FOUND: NotFoundError,
  STORAGE_NAME_INVALID: InvalidRequestError,
  STORAGE_UPLOAD_KEY_INVALID: InvalidRequestError,
  STORAGE_UPLOAD_KEY_CONFLICT: SuperstepError,
  STORAGE_UPLOAD_PENDING: SuperstepError,
  STORAGE_QUOTA_EXCEEDED: SuperstepError,
  STORAGE_TOKEN_SCOPE: PermissionDeniedError,
  // the Chat API v1
  CHAT_NOT_PUBLISHED: NotFoundError,
  CHAT_SESSION_NOT_FOUND: NotFoundError,
  CHAT_TURN_NOT_FOUND: NotFoundError,
  CHAT_ATTACHMENT_NOT_FOUND: NotFoundError,
  CHAT_LOGO_NOT_FOUND: NotFoundError,
  CHAT_SIGN_IN_REQUIRED: AuthenticationError,
  CHAT_TOKEN_REQUIRED: AuthenticationError,
  CHAT_TOKEN_INVALID: AuthenticationError,
  CHAT_TOKEN_EXPIRED: AuthenticationError,
  CHAT_APP_KEY_REVOKED: AuthenticationError,
  CHAT_ORIGIN_FORBIDDEN: PermissionDeniedError,
  CHAT_REGENERATE_INVALID: InvalidRequestError,
  CHAT_REGENERATE_UNSUPPORTED: InvalidRequestError,
  CHAT_EDIT_INVALID: InvalidRequestError,
  CHAT_EDIT_CONTEXT_UNAVAILABLE: InvalidRequestError,
  CHAT_EDIT_BUSY: InvalidRequestError,
  CHAT_EDIT_STALE: InvalidRequestError,
  CHAT_EDIT_CONFLICT: InvalidRequestError,
  CHAT_EDIT_GONE: NotFoundError,
  CHAT_EDIT_PENDING: InvalidRequestError,
  CHAT_EDIT_STARTED: InvalidRequestError,
  CHAT_EDIT_UNSUPPORTED: InvalidRequestError,
  CHAT_FRAME_INVALID: InvalidRequestError,
  CHAT_ATTACHMENT_TYPE: InvalidRequestError,
  CHAT_ATTACHMENT_TOO_MANY: InvalidRequestError,
  CHAT_ATTACHMENTS_OFF: InvalidRequestError,
  CHAT_ATTACHMENT_DEMO: InvalidRequestError,
  CHAT_RATING_INVALID: InvalidRequestError,
  CHAT_RATING_NOT_ALLOWED: InvalidRequestError,
  CHAT_ATTACHMENT_TOO_LARGE: PayloadTooLargeError,
}
const BY_STATUS: Record<number, ErrorClass> = {
  400: InvalidRequestError, 401: AuthenticationError, 403: PermissionDeniedError, 404: NotFoundError, 413: PayloadTooLargeError, 422: InvalidRequestError, 429: RateLimitError,
}

export function errorFor(status: number, code: string, message: string, details?: unknown, headers?: Headers): SuperstepError {
  const Cls = BY_CODE[code] ?? BY_STATUS[status] ?? (status >= 500 ? ServerError : SuperstepError)
  return new Cls(message, { code, status, details, headers })
}
