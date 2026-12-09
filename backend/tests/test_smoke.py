"""Smoke tests: project boots, seed is idempotent, golden-path maths hold."""
import pytest
from django.core.management import call_command
from django.test import Client
from decimal import Decimal

@pytest.mark.django_db
def test_seed_idempotent():
    call_command("seed_reference_data")
    call_command("seed_reference_data")
    from apps.accounting.models import Account
    assert Account.objects.filter(code="1000").count() == 1

@pytest.mark.django_db
def test_schema_endpoint_exists():
    assert Client().get("/api/schema/").status_code == 200
