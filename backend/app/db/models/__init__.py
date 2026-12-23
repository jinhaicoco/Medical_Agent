"""Domain-grouped SQLAlchemy ORM models."""

from app.db.models.base import (
    DATABASE_URL,
    AsyncSessionLocal,
    Base,
    Gender,
    create_all_tables,
    engine,
)
from app.db.models.users import (
    User,
    UserChat,
    AuthSession,
    TokenBlacklist,
)
from app.db.models.records import (
    BloodGlucoseRecord,
    DietRecord,
    DietTemplate,
    SportRecord,
    DailySteps,
    HealthObservation,
    WearableDataPoint,
    WearableSyncState,
)
from app.db.models.medicine import (
    MedicineRecord,
    MedicinePlan,
    MedicineIntakeLog,
    ReminderSubscription,
    ReminderLog,
    MedicineStockLog,
)
from app.db.models.care import (
    FamilyContact,
    FamilyBinding,
    CareAppointment,
    ChatSession,
    AuditLog,
    UserNotificationPreference,
    UserNotification,
)

__all__ = ['AsyncSessionLocal', 'AuditLog', 'AuthSession', 'Base', 'BloodGlucoseRecord', 'CareAppointment', 'ChatSession', 'DATABASE_URL', 'DailySteps', 'DietRecord', 'DietTemplate', 'FamilyBinding', 'FamilyContact', 'Gender', 'HealthObservation', 'MedicineIntakeLog', 'MedicinePlan', 'MedicineRecord', 'MedicineStockLog', 'ReminderLog', 'ReminderSubscription', 'SportRecord', 'TokenBlacklist', 'User', 'UserChat', 'UserNotification', 'UserNotificationPreference', 'WearableDataPoint', 'WearableSyncState', 'create_all_tables', 'engine']
