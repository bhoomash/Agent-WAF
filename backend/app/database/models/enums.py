import enum


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    SECURITY_OFFICER = "security_officer"
    DEVELOPER = "developer"
    AGENT = "agent"
    AUDITOR = "auditor"


class AgentStatus(str, enum.Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    REVOKED = "revoked"


class Decision(str, enum.Enum):
    ALLOW = "allow"
    CONFIRM = "confirm"
    BLOCK = "block"


class RiskCategory(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ActionType(str, enum.Enum):
    READ = "read"
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    DELETE_ALL = "delete_all"
    EXECUTE = "execute"


class ViolationSeverity(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ToolExecutionStatus(str, enum.Enum):
    PENDING = "pending"
    ALLOWED = "allowed"
    BLOCKED = "blocked"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    EXECUTED = "executed"
    FAILED = "failed"


class NotificationChannel(str, enum.Enum):
    SLACK = "slack"
    EMAIL = "email"
    WEBSOCKET = "websocket"


class AlertSeverity(str, enum.Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"
