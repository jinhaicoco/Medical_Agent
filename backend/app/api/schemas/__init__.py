"""Domain-grouped Pydantic request models for the API."""

from app.api.schemas.common import *  # noqa: F401,F403
from app.api.schemas.auth import *  # noqa: F401,F403
from app.api.schemas.profile import *  # noqa: F401,F403
from app.api.schemas.records import *  # noqa: F401,F403
from app.api.schemas.diet_templates import *  # noqa: F401,F403
from app.api.schemas.medicine import *  # noqa: F401,F403
from app.api.schemas.family import *  # noqa: F401,F403
from app.api.schemas.chat import *  # noqa: F401,F403
from app.api.schemas.appointments import *  # noqa: F401,F403
from app.api.schemas.notifications import *  # noqa: F401,F403
from app.api.schemas.wearables import *  # noqa: F401,F403
from app.api.schemas.tangkang import *  # noqa: F401,F403
from app.api.schemas.admin import *  # noqa: F401,F403

__all__ = ['AdminArticleCreate', 'AdminArticleUpdate', 'AdminBannerCreate', 'AdminBannerUpdate', 'AdminCouponTemplateCreate', 'AdminCouponTemplateUpdate', 'AdminDictionaryCreate', 'AdminDictionaryUpdate', 'AdminFaqCreate', 'AdminFaqUpdate', 'AdminFeedbackReply', 'AdminTipCreate', 'AdminTipUpdate', 'AppointmentCreate', 'AppointmentUpdate', 'BindAccept', 'ChangePassword', 'ChatFeedback', 'ChatRequest', 'ChatSessionRename', 'ContactAdd', 'ContactUpdate', 'DeleteAccount', 'DietAdd', 'DietTemplateCreate', 'DietTemplateFromRecord', 'DietTemplateUpdate', 'DietTemplateUse', 'DietUpdate', 'FamilyPermission', 'FamilyPermissionUpdate', 'GlucoseAdd', 'GlucoseUpdate', 'HealthConnectRecordIn', 'HealthConnectSyncBatch', 'HealthObservationCreate', 'Intensity', 'LogoutRequest', 'MealType', 'MeasurePeriod', 'MedicineAdd', 'MedicineIntakeAdd', 'MedicinePlanAdd', 'MedicinePlanUpdate', 'MedicineStockRestock', 'MedicineTakenUpdate', 'MedicineUpdate', 'NotificationPreferencesUpdate', 'RefreshRequest', 'ReminderSubscribe', 'SportAdd', 'SportUpdate', 'StockUnit', 'TkDeviceCreate', 'TkDeviceUpdate', 'TkDietItem', 'TkDietRecordCreate', 'TkExerciseCreate', 'TkFamilyBindCreate', 'TkFamilyPermissionUpdate', 'TkFeedbackCreate', 'TkGlucoseAdd', 'TkGlucoseUpdate', 'TkHealthGoalCreate', 'TkHealthGoalUpdate', 'TkMedicationCreate', 'TkMedicationIntake', 'TkMedicationUpdate', 'TkProfileUpdate', 'TkReportGenerate', 'TkUserRegister', 'TkUserSettingUpdate', 'UpdateProfile', 'UserRegister', 'WeRunData', 'WearableRecordType', 'WechatLogin', 'WechatPhoneLogin', 'validate_password', 'validate_past_datetime', 'validate_phone']
