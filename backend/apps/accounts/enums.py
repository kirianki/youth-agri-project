from django.db import models
class ScopeLevel(models.TextChoices):
    VIEW = "view", "View"
    OPERATE = "operate", "Operate"
    APPROVE = "approve", "Approve"
class CredentialStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    SUSPENDED = "suspended", "Suspended"
    REVOKED = "revoked", "Revoked"
class OwnerType(models.TextChoices):
    INDIVIDUAL = "individual", "Individual"
    GROUP = "group", "Group"
