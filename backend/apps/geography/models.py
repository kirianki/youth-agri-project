from django.db import models
from apps.core.models import BaseModel
class Project(BaseModel):
    name = models.CharField(max_length=200); code = models.CharField(max_length=30, unique=True)
    start_date = models.DateField(); end_date = models.DateField()
    status = models.CharField(max_length=30, default="active", db_index=True)
    default_currency = models.CharField(max_length=3, default="KES")
    timezone = models.CharField(max_length=50, default="Africa/Nairobi")
    def __str__(self): return self.name
class Region(BaseModel):
    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name="regions")
    name = models.CharField(max_length=100); code = models.CharField(max_length=20, db_index=True)
    county = models.CharField(max_length=100, blank=True); is_active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "code"], name="uq_region_code_per_project")]
    def __str__(self): return self.name
class Site(BaseModel):
    region = models.ForeignKey(Region, on_delete=models.PROTECT, related_name="sites")
    name = models.CharField(max_length=150)
    site_type = models.CharField(max_length=30, choices=[("training","Training"),("store","Store"),("collection","Collection"),("office","Office"),("other","Other")], default="other")
    gps_lat = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    gps_lng = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    address = models.TextField(blank=True); is_active = models.BooleanField(default=True)
    def __str__(self): return self.name
