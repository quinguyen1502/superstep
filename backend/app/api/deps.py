"""FastAPI dependency wiring: one Database per process, services built per request (cheap)."""
from functools import lru_cache
from urllib.parse import urlparse
from fastapi import Depends, Request, WebSocket
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from .origin import same_origin
from ..core import config, security
from ..engine import activity, embeddings, llm
from ..core.errors import AppError
from ..services.notification_hub import NotificationHub, make_notification_hub
from ..models.database import Database
from ..repositories import AgentThreadRepository, ChatAttachmentRepository, ChatSessionRepository, CliDeviceRepository, CredentialRepository, OAuthRepository, PersonalAccessTokenRepository, RunRepository, UserRepository, WorkflowRepository, WorkflowTokenRepository, WorkflowVersionRepository, NotificationRepository, WebhookDeliveryRepository, NodeResultRepository, ApprovalRepository, KnowledgeRepository, McpServerRepository, WorkflowShareRepository, TeamRepository, AuditRepository, SettingsRepository, UserDataRepository, TemplateRepository, AuthSecurityRepository, ScheduleRepository, ChatTriggerRepository, ChatMessageRepository, WorkflowTestRepository, CredentialRepository as _Creds
from ..services.audit_service import AuditService
from ..services.code_service import CodeService
from ..services.code_environment_service import CodeEnvironmentService
from ..repositories.code_environments import CodeEnvironmentRepository
from ..services.inbox_service import InboxService
from ..services.policy_service import PolicyService
from ..repositories.dataset_access import DatasetAccessRepository
from ..repositories.dataset_rows import DatasetRowRepository
from ..repositories.dataset_shares import DatasetShareRepository
from ..repositories.datasets import DatasetRepository
from ..services.dataset_access import DatasetAccessService
from ..services.dataset_connected import DatasetConnectedService
from ..services.dataset_csv import DatasetCsvService
from ..services.dataset_rows import DatasetRowService
from ..services.dataset_runtime import DatasetRuntimeService
from ..services.dataset_service import DatasetService
from ..services.dataset_shares import DatasetShareService
from ..services.team_service import TeamService
from ..services.ownership_service import OwnershipService
from ..core import permissions as P
from ..services.access import AccessService
from ..services.auto_approval_service import AutoApprovalService
from ..services.auto_review_service import AutoReviewService
from ..services.share_service import ShareService
from ..services.user_service import UserService
from ..services.template_service import TemplateService
from ..services.slack_oauth import SlackOAuthService
from ..services.mcp_service import McpService
from ..services.knowledge_service import KnowledgeService
from ..services.approval_service import ApprovalService
from ..services.identity_service import IdentityService
from ..services.channel_service import ChannelService
from ..services.approval_channels import ADAPTERS
from ..services.auth_service import AuthService
from ..services.oauth_service import OAuthService
from ..services.pat_service import PatService
from ..services.credential_service import CredentialService
from ..services.import_service import ImportService
from ..services.studio_mcp_service import StudioMcpService
from ..services.run_bus import RunBus, make_run_bus
from ..services.job_queue import JobQueue, make_job_queue
from ..services.run_service import RunService
from ..services.run_worker import RunWorker
from ..services.delivery_service import DeliveryService
from ..services.notification_service import NotificationService
from ..services.demo_service import DemoService, start_visit
from ..services.rate_limit import Counter, RateLimiter, make_counter, make_rate_limiter
from ..services.trigger_service import TriggerService
from ..services.workflow_mcp_service import WorkflowMcpService
from ..services.langsmith import LangSmithService
from ..services.agent_server_service import AgentServerService
from ..services.schedule_service import ScheduleService
from ..services.chat_trigger_service import ChatTriggerService
from ..services.chat_run_service import ChatRunService
from ..services.chat_session_service import ChatSessionService
from ..services.public_chat_service import PublicChatService
from ..services.chat_attachment_service import ChatAttachmentService
from ..services.attachment_files import AttachmentFiles
from ..services.storage_library import StorageService
from ..services.storage_runtime import StorageRuntimeService
from ..services.storage_shares import StorageShareService
from ..services.storage_tokens import StorageTokenService
from ..repositories.storage_library import StorageRepository
from ..repositories.storage_shares import StorageShareRepository
from ..repositories.storage_tokens import StorageTokenRepository
from ..services.browser_artifact_service import BrowserArtifactService
from ..repositories.browser_artifacts import BrowserArtifactRepository
from ..repositories.browser_sessions import BrowserSessionRepository
from ..services.browser_session_service import BrowserSessionService
from ..services.browser_approval_service import BrowserApprovalService
from ..repositories.browser_intents import BrowserIntentRepository
from ..services.browser_runtime_service import BrowserRuntimeService
from .. import storage
from ..services.health_probes import Probes
from ..services.usage_service import UsageService
from ..services.usage_budgets import UsageBudgetService
from ..repositories.usage_budgets import UsageBudgetRepository
from ..repositories.usage import UsageRepository
from ..repositories.run_usage import RunUsageRepository
from ..services.telemetry import Telemetry
from ..services.workflow_service import WorkflowService
from ..services.workflow_test_service import WorkflowTestService


@lru_cache
def get_db() -> Database:
    return Database()


def browser_artifact_service() -> BrowserArtifactService:
    return BrowserArtifactService(BrowserArtifactRepository(get_db()))


def browser_session_service():
    import json, os
    from ..engine.browser_remote import ApprovedController
    try:
        controllers=[ApprovedController(**item) for item in json.loads(os.environ.get('STUDIO_BROWSER_CONTROLLERS','[]'))]
        proxies=json.loads(os.environ.get('STUDIO_BROWSER_PROXY_ORIGINS','[]'))
        default=json.loads(os.environ.get('STUDIO_BROWSER_PROXY_DEFAULT','null'))
        if not isinstance(proxies,list) or not all(isinstance(item,str) for item in proxies):raise ValueError()
    except Exception:raise AppError('BROWSER_RUNTIME_UNAVAILABLE') from None
    db=get_db()
    service=BrowserSessionService(BrowserSessionRepository(db),mcp_service(),BrowserRuntimeService(browser_artifact_service()),
        controllers=controllers,approved_proxies=proxies,operator_default=default,runs=RunRepository(db))
    service.approvals=BrowserApprovalService(BrowserIntentRepository(db),ApprovalRepository(db),UserRepository(db),service,enqueue=get_job_queue().enqueue,active=lambda rid:get_run_bus().owner(rid) is not None)
    return service


@lru_cache
def get_run_bus() -> RunBus:
    return make_run_bus(config.REDIS_URL)  # Redis when REDIS_URL is set, else in-memory


@lru_cache
def get_job_queue() -> JobQueue:
    return make_job_queue(config.REDIS_URL)  # Redis list when REDIS_URL is set, else in-process


@lru_cache
def run_worker() -> RunWorker:
    return RunWorker(get_job_queue(), run_service, delivery_service, schedule_service, approval_service, chat_run_service, langsmith_service,browser=browser_session_service,
                     telemetry=get_telemetry(), expire_dataset_receipts=lambda: dataset_row_service().expire_receipts(),
                     sweep_storage=lambda: storage_service().sweep())


@lru_cache
def get_rate_limiter() -> RateLimiter:
    return make_rate_limiter(config.REDIS_URL)  # shared via Redis, else per process


@lru_cache
def get_counter() -> Counter:
    return make_counter(config.REDIS_URL)  # blocking twin of the rate limiter for quotas inside runs


def delivery_service() -> DeliveryService:
    db = get_db(); return DeliveryService(WebhookDeliveryRepository(db), WorkflowRepository(db), get_job_queue(), trigger_service().signing_secrets,
                                          access=access_service())


@lru_cache
def get_notification_hub() -> NotificationHub:
    return make_notification_hub(config.REDIS_URL)  # Redis pub/sub when REDIS_URL is set, else in-process


def notification_service() -> NotificationService:
    db = get_db(); return NotificationService(NotificationRepository(db), UserRepository(db), WorkflowRepository(db), hub=get_notification_hub())


def schedule_service() -> ScheduleService:
    db = get_db(); return ScheduleService(ScheduleRepository(db), WorkflowRepository(db), RunRepository(db), get_job_queue(), access=access_service())


def chat_trigger_service() -> ChatTriggerService:
    db = get_db(); return ChatTriggerService(ChatTriggerRepository(db), WorkflowRepository(db), channel_service(), access=access_service())


def chat_run_service() -> ChatRunService:
    db = get_db(); return ChatRunService(ChatMessageRepository(db), ChatTriggerRepository(db), channel_service(), UserRepository(db), WorkflowRepository(db),
                                         RunRepository(db), get_job_queue(), access=access_service(), limiter=get_rate_limiter(), web=chat_session_service())


def chat_session_service() -> ChatSessionService:
    db = get_db(); return ChatSessionService(ChatSessionRepository(db), ChatTriggerRepository(db), ChatMessageRepository(db), WorkflowRepository(db),
                                             RunRepository(db), access=access_service(), jobs=get_job_queue(), attachments=ChatAttachmentRepository(db),
                                             files=attachment_files(), users=UserRepository(db))


@lru_cache(maxsize=4)
def _attachment_stores(db) -> storage.Stores:
    """One set of storage backends per database (a backend's client, such as S3's, is built once)."""
    return storage.default(ChatAttachmentRepository(db))


def attachment_files() -> AttachmentFiles:
    db = get_db(); return AttachmentFiles(ChatAttachmentRepository(db), _attachment_stores(db))

def storage_service() -> StorageService:
    return StorageService(StorageRepository(get_db()), access_service())


def storage_runtime_service() -> StorageRuntimeService:
    return StorageRuntimeService(storage_service(), audit_service())


def storage_share_service() -> StorageShareService:
    return StorageShareService(storage_service(), StorageShareRepository(get_db()), get_rate_limiter(), audit_service())


def storage_token_service() -> StorageTokenService:
    return StorageTokenService(storage_service(), StorageTokenRepository(get_db()), audit_service())


def attachment_migration():
    """Moving files between backends; used by the admin route and `app.admin_cmd`."""
    from ..services.attachment_migration import AttachmentMigration
    db = get_db(); return AttachmentMigration(ChatAttachmentRepository(db), _attachment_stores(db), access_service())

def attachment_archive():
    """Attachment bytes in and out of a backup archive; used by `app.admin_cmd`."""
    from ..services.attachment_archive import AttachmentArchive
    db = get_db(); return AttachmentArchive(ChatAttachmentRepository(db), _attachment_stores(db))


def public_chat_service() -> PublicChatService:
    from ..repositories.chat_app_keys import ChatAppKeyRepository
    from ..services.chat_token_verifier import Hs256ChatTokenVerifier
    return PublicChatService(chat_session_service(), limiter=get_rate_limiter(), counter=get_counter(), verifier=Hs256ChatTokenVerifier(ChatAppKeyRepository(get_db())))


def chat_app_key_service():
    from ..repositories.chat_app_keys import ChatAppKeyRepository
    from ..services.chat_app_key_service import ChatAppKeyService
    db = get_db()
    return ChatAppKeyService(ChatAppKeyRepository(db), ChatTriggerRepository(db), WorkflowRepository(db), access_service(), audit_service())


def chat_attachment_service() -> ChatAttachmentService:
    pub = public_chat_service(); return ChatAttachmentService(pub.chat.attachments, pub.chat, pub)


def trigger_service() -> TriggerService:
    db = get_db(); return TriggerService(WorkflowRepository(db), RunRepository(db), WorkflowTokenRepository(db), get_job_queue(), get_rate_limiter(),
                                         access=access_service(),versions=WorkflowVersionRepository(db))


def workflow_mcp_service() -> WorkflowMcpService:
    return WorkflowMcpService(trigger_service(), WorkflowRepository(get_db()))


def agent_server_service() -> AgentServerService:
    db = get_db(); return AgentServerService(WorkflowRepository(db), RunRepository(db), AgentThreadRepository(db), trigger_service(),
                                             AuthService(UserRepository(db)).current, access=access_service(), runner=run_service)


def usage_budget_service() -> UsageBudgetService:
    return UsageBudgetService(UsageBudgetRepository(get_db()), access_service(), audit_service(), notification_service())


def usage_service() -> UsageService:
    return UsageService(UsageRepository(get_db()), access_service())


@lru_cache
def get_probes() -> Probes:
    db = get_db(); return Probes(db, RunRepository(db), get_job_queue(), get_run_bus(), bool(config.REDIS_URL), config.IS_PROD)


@lru_cache
def get_telemetry() -> Telemetry:
    t = Telemetry()  # exporters from OTEL_* / LANGSMITH_* env; no-op when none
    if t.metrics_enabled:
        llm.observe(t.model_call)  # per-call model latency and time to first token
        embeddings.observe(t.embedding_call)  # embedding tokens and cost, including ingestion outside a run
        activity.observe(t.activity_event)  # channels, MCP, browser, sandbox and product limits
    return t


def workflow_service() -> WorkflowService:
    db = get_db(); return WorkflowService(WorkflowRepository(db), RunRepository(db), WorkflowVersionRepository(db),
                                          access=access_service(), shares=WorkflowShareRepository(db), users=UserRepository(db),
                                          teams=TeamRepository(db), audit=audit_service(), tests=WorkflowTestRepository(db),
                                          chat_triggers=ChatTriggerRepository(db), chat_sessions=ChatSessionRepository(db),
                                          jobs=get_job_queue(), export_resources=mcp_service().check_export,
                                          dataset_runtime=dataset_runtime_service(), storage_runtime=storage_runtime_service(),
                                          code_environment=code_environment_service().resolve)

def template_service() -> TemplateService:
    return TemplateService(TemplateRepository(get_db()), workflow_service(), access_service(), tests=workflow_test_service)

def code_environment_service() -> CodeEnvironmentService:
    return CodeEnvironmentService(CodeEnvironmentRepository(get_db()), access_service(), audit_service())


def code_service() -> CodeService:
    return CodeService(access_service(), get_rate_limiter(), audit_service(), code_environment_service().resolve)

def access_service() -> AccessService:
    db = get_db(); return AccessService(UserRepository(db), WorkflowRepository(db), WorkflowShareRepository(db), TeamRepository(db))

def audit_service() -> AuditService:
    db = get_db(); return AuditService(AuditRepository(db), UserRepository(db), access_service())

def policy_service() -> PolicyService:
    return PolicyService(SettingsRepository(get_db()), access_service(), audit_service())

def auto_approval_service() -> AutoApprovalService:
    db = get_db(); return AutoApprovalService(SettingsRepository(db), access_service(), audit_service(), reviews=auto_review_service, workflows=WorkflowRepository(db))

def auto_review_service() -> AutoReviewService:
    db = get_db(); creds = credential_service()
    return AutoReviewService(ApprovalRepository(db), AutoApprovalService(SettingsRepository(db)), creds.resolve)

def dataset_service() -> DatasetService:
    return DatasetService(DatasetRepository(get_db()), access_service(), audit_service(), hub=get_notification_hub())

def dataset_row_service() -> DatasetRowService:
    datasets = dataset_service()
    return DatasetRowService(datasets, DatasetRowRepository(datasets.repo))

def dataset_access_service() -> DatasetAccessService:
    datasets = dataset_service()
    return DatasetAccessService(datasets, DatasetAccessRepository(datasets.repo))

def dataset_share_service() -> DatasetShareService:
    datasets = dataset_service()
    return DatasetShareService(datasets, DatasetShareRepository(datasets.repo),
                               DatasetRowRepository(datasets.repo), get_rate_limiter())

def dataset_runtime_service() -> DatasetRuntimeService:
    access = dataset_access_service()
    return DatasetRuntimeService(access, DatasetRowService(access.datasets, DatasetRowRepository(access.datasets.repo)))

def dataset_connected_service() -> DatasetConnectedService:
    access = dataset_access_service()
    return DatasetConnectedService(access, DatasetRowService(access.datasets, DatasetRowRepository(access.datasets.repo)))

def dataset_csv_service() -> DatasetCsvService:
    datasets = dataset_service()
    return DatasetCsvService(datasets, DatasetRowRepository(datasets.repo))

def team_service() -> TeamService:
    db = get_db(); return TeamService(TeamRepository(db), UserRepository(db), access_service(), audit_service())

def ownership_service() -> OwnershipService:
    db = get_db()
    return OwnershipService(WorkflowRepository(db), UserRepository(db), access_service(), WorkflowShareRepository(db), _Creds(db),
                            KnowledgeRepository(db), McpServerRepository(db), audit_service(), workflow_service())

def user_service() -> UserService:
    db = get_db()
    return UserService(UserRepository(db), access_service(), audit_service(), UserDataRepository(db), ownership_service(), WorkflowRepository(db),browser=browser_session_service)

def share_service() -> ShareService:
    db = get_db(); return ShareService(WorkflowShareRepository(db), UserRepository(db), access_service(), TeamRepository(db), audit_service())

def pat_service() -> PatService:
    db = get_db(); return PatService(PersonalAccessTokenRepository(db), CliDeviceRepository(db), UserRepository(db), limiter=get_rate_limiter())


def oauth_service() -> OAuthService:
    db = get_db()
    return OAuthService(OAuthRepository(db), UserRepository(db), limiter=get_rate_limiter(), audit=audit_service())

def _auth() -> AuthService:
    db = get_db(); return AuthService(UserRepository(db), pats=PersonalAccessTokenRepository(db))

def auth_service() -> AuthService:
    db = get_db(); return AuthService(UserRepository(db), workflow_service(), AuthSecurityRepository(db), audit=audit_service(),
                                      visit=lambda: start_visit(db, jobs=get_job_queue()), pats=PersonalAccessTokenRepository(db))

def demo_service() -> DemoService:
    return DemoService(get_rate_limiter())

def run_service() -> RunService:
    db = get_db(); return RunService(WorkflowRepository(db), RunRepository(db), credential_service(), get_run_bus(), get_telemetry(), WorkflowVersionRepository(db), notification_service(), NodeResultRepository(db), approval_service(), delivery_service,
                      knowledge=knowledge_service(), mcp=mcp_service(), access=access_service(),
                      policy=policy_service(), quota=get_counter(), audit=audit_service(), tests=workflow_test_service, chat=chat_run_service,
                      jobs=get_job_queue,browser=browser_session_service() if config.browser_runtime_enabled() else None,
                      usage=RunUsageRepository(db), budgets=usage_budget_service(), dataset_runtime=dataset_runtime_service(),
                      storage_runtime=storage_runtime_service(), code_environment=code_environment_service().resolve)

def langsmith_service() -> LangSmithService:
    db = get_db(); return LangSmithService(SettingsRepository(db), access_service(), WorkflowTestRepository(db), WorkflowRepository(db),
                                           RunRepository(db), audit=audit_service(), sessions=ChatSessionRepository(db))

def workflow_test_service() -> WorkflowTestService:
    db = get_db(); return WorkflowTestService(WorkflowTestRepository(db), WorkflowRepository(db), RunRepository(db), WorkflowVersionRepository(db),
                                              get_job_queue(), run_service, access=access_service(), langsmith=langsmith_service)

def channel_service() -> ChannelService:
    db = get_db(); return ChannelService(ApprovalRepository(db), UserRepository(db), ADAPTERS, policy_service().org_allowed, triggers=ChatTriggerRepository(db))

def approval_service() -> ApprovalService:
    db = get_db(); return ApprovalService(ApprovalRepository(db), UserRepository(db), WorkflowRepository(db), RunRepository(db), channel_service(), get_job_queue().enqueue,
                                         limiter=get_rate_limiter(), notifier=notification_service(), chat=chat_run_service,
                                         reviewer=auto_review_service(),browser=lambda:browser_session_service().approvals, telemetry=get_telemetry())

def inbox_service() -> InboxService:
    return InboxService(approval_service(), run_service(), access_service())

def slack_oauth_service() -> SlackOAuthService:
    return SlackOAuthService(channel_service(), access_service())

def credential_service() -> CredentialService:
    return CredentialService(CredentialRepository(get_db()))

def knowledge_service() -> KnowledgeService:
    return KnowledgeService(KnowledgeRepository(get_db()), credential_service())

def mcp_service() -> McpService:
    db = get_db(); users = UserRepository(db)
    return McpService(McpServerRepository(db), lambda uid: bool((u := users.get_by_id(uid)) and u.active and P.can(u.role, P.ORG_MANAGE)),
                      policy_service().org_allowed, channel_service(), get_counter(),browser_lifecycle=browser_session_service)

def import_service() -> ImportService:
    return ImportService(workflow_service())

def studio_mcp_service() -> StudioMcpService:
    return StudioMcpService(
        workflows=workflow_service(),
        templates=template_service(),
        tests=workflow_test_service(),
        datasets=dataset_service(),
        dataset_rows=dataset_row_service(),
        dataset_access=dataset_access_service(),
        credentials=credential_service(),
        knowledge=knowledge_service(),
        mcp=mcp_service(),
        storage=storage_service(),
        storage_runtime=storage_runtime_service(),
        channels=channel_service(),
    )


bearer = HTTPBearer(auto_error=False)

UNSAFE = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def current_user(request: Request, cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    """The signed-in, active user with role and permissions (database-checked per request, ).
    A Bearer token wins; otherwise the session cookie, whose writes must carry X-Requested-With (CSRF)."""
    token = cred.credentials if cred else None
    if token is None and (token := request.cookies.get(security.SESSION_COOKIE)):
        if request.method in UNSAFE and request.headers.get(security.CSRF_HEADER) != security.CSRF_VALUE: raise AppError("AUTH_CSRF")
    return _auth().current(token)


def _same_origin(origin: str | None, host: str | None) -> bool:
    """The page's host is the server's host (ports ignored: nginx forwards `$host` without one), or an allowed CORS origin."""
    return not origin or urlparse(origin).hostname == (host or "").rsplit(":", 1)[0].strip("[]") or origin in config.cors_origins()


def ws_user(ws: WebSocket, *, session_only: bool = False) -> dict:
    """Check a Studio socket cookie, with optional URL token support for API clients."""
    token = None if session_only else ws.query_params.get("token")
    if not token and (token := ws.cookies.get(security.SESSION_COOKIE)):
        allowed = same_origin(ws) if session_only else _same_origin(ws.headers.get("origin"), ws.headers.get("host"))
        if not allowed:
            raise AppError("AUTH_CSRF")
    auth = _auth()
    return auth.current_session(token) if session_only else auth.current(token)


def need(permission: str):
    """Route dependency: the current user if their role grants `permission`, else PERMISSION_DENIED."""
    def dep(user: dict = Depends(current_user)) -> dict:
        if permission not in user["permissions"]: raise AppError("PERMISSION_DENIED", permission=permission)
        return user
    return dep


async def limit_body(request: Request):
    n = int(request.headers.get("content-length") or 0)
    if n > config.workflow_max(): raise AppError("WORKFLOW_TOO_LARGE", max_kb=config.workflow_max() // 1024)


def identity_service() -> IdentityService:
    ch = channel_service(); return IdentityService(ch.repo, ch.users, ch)
