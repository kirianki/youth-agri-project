from django.db import models
class LeaseStatus(models.TextChoices):
    IDENTIFIED="identified","Identified"; NEGOTIATED="negotiated","Negotiated"; APPROVED="approved","Approved"; SIGNED="signed","Signed"; ACTIVE="active","Active"; EXPIRED="expired","Expired"; TERMINATED="terminated","Terminated"
class PlotStatus(models.TextChoices):
    AVAILABLE="available","Available"; ALLOCATED="allocated","Allocated"; FALLOW="fallow","Fallow"; RETIRED="retired","Retired"
class AllocationStatus(models.TextChoices):
    ACTIVE="active","Active"; RELEASED="released","Released"; COMPLETED="completed","Completed"
