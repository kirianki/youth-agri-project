from django.db import models
class SubmissionStatus(models.TextChoices):
    DRAFT="draft","Draft"; QUEUED="queued","Queued"; RECEIVED="received","Received"; RECEIVED_MEDIA_PENDING="received_media_pending","Received — media pending"; ACCEPTED="accepted","Accepted"; QUERIED="queried","Queried"; SUPERSEDED="superseded","Superseded"
class ObligationStatus(models.TextChoices):
    UPCOMING="upcoming","Upcoming"; DUE="due","Due"; OVERDUE="overdue","Overdue"; SUBMITTED="submitted","Submitted"; ACCEPTED="accepted","Accepted"; WAIVED="waived","Waived"
class Channel(models.TextChoices):
    APP="app","App"; USSD="ussd","USSD"; SMS="sms","SMS"; STAFF_WEB="staff_web","Staff web"
