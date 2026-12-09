from django.db import models
class YouthStatus(models.TextChoices):
    REGISTERED="registered","Registered"; SCREENED="screened","Screened"; ELIGIBLE="eligible","Eligible"; INELIGIBLE="ineligible","Ineligible"; TRAINED="trained","Trained"; GROUPED="grouped","Grouped"; ALLOCATED="allocated","Allocated"; ACTIVE="active","Active"; HARVESTED="harvested","Harvested"; SETTLED="settled","Settled"; EXITED="exited","Exited"
class GroupStatus(models.TextChoices):
    FORMING="forming","Forming"; ACTIVE="active","Active"; SUSPENDED="suspended","Suspended"; CLOSED="closed","Closed"
class MembershipRole(models.TextChoices):
    MEMBER="member","Member"; CHAIR="chair","Chair"; SECRETARY="secretary","Secretary"; TREASURER="treasurer","Treasurer"
class PartyType(models.TextChoices):
    DONOR="donor","Donor"; LANDOWNER="landowner","Landowner"; SUPPLIER="supplier","Supplier"; BUYER="buyer","Buyer"; CONSULTANT="consultant","Consultant"; PARTNER="partner","Partner"
class PaymentMethod(models.TextChoices):
    MPESA="mpesa","M-Pesa"; BANK="bank","Bank"; CASH="cash","Cash"; NONE="none","None"
