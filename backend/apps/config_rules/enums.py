from django.db import models
class ValueType(models.TextChoices):
    INT="int","Integer"; DECIMAL="decimal","Decimal"; BOOL="bool","Boolean"; STRING="string","String"; ENUM="enum","Enum"; FORMULA="formula","Formula"; JSON="json","JSON"
class ScopeType(models.TextChoices):
    PROJECT="project","Project"; REGION="region","Region"; SEASON_CROP="season_crop","Season/Crop"; GROUP="group","Group"
class ConfigStatus(models.TextChoices):
    DRAFT="draft","Draft"; PENDING="pending_approval","Pending approval"; APPROVED="approved","Approved"; SUPERSEDED="superseded","Superseded"; REJECTED="rejected","Rejected"
class ApprovalStatus(models.TextChoices):
    PENDING="pending","Pending"; APPROVED="approved","Approved"; REJECTED="rejected","Rejected"; EXPIRED="expired","Expired"
