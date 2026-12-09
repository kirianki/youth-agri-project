from django.db import models
class DistributionStatus(models.TextChoices):
    PLANNED="planned","Planned"; APPROVED="approved","Approved"; ISSUED="issued","Issued"; ACKNOWLEDGED="acknowledged","Acknowledged"; RECONCILED="reconciled","Reconciled"; CANCELLED="cancelled","Cancelled"
class MovementType(models.TextChoices):
    RECEIPT="receipt","Receipt"; ISSUE="issue","Issue"; TRANSFER_OUT="transfer_out","Transfer out"; TRANSFER_IN="transfer_in","Transfer in"; RETURN="return","Return"; LOSS="loss","Loss"; ADJUSTMENT="adjustment","Adjustment"
class RecoveryMode(models.TextChoices):
    GRANT="grant","Grant"; LOAN="loan","Loan"; DEDUCTION="deduction","Deduction from harvest"
