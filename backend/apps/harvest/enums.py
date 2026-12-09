from django.db import models
class HarvestStatus(models.TextChoices):
    COLLECTED="collected","Collected"; GRADED="graded","Graded"; AGGREGATED="aggregated","Aggregated"; SOLD="sold","Sold"; SETTLED="settled","Settled"; REJECTED="rejected","Rejected"
class SettlementStatus(models.TextChoices):
    DRAFT="draft","Draft"; COMPUTED="computed","Computed"; APPROVED="approved","Approved"; PAID="paid","Paid"; REVERSED="reversed","Reversed"
class PaymentStatus(models.TextChoices):
    DRAFT="draft","Draft"; APPROVED="approved","Approved"; SENT="sent","Sent"; CONFIRMED="confirmed","Confirmed"; FAILED="failed","Failed"; REVERSED="reversed","Reversed"; CANCELLED="cancelled","Cancelled"
