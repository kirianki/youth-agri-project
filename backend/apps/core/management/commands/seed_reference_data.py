"""Idempotent seed (32, 43): roles, config defaults (37.1), chart of
accounts (39), message templates (41). NOT client data."""
from django.core.management.base import BaseCommand
from django.contrib.auth.models import Group, Permission
from apps.config_rules.models import ConfigSetting
from apps.accounting.models import Account
from apps.messaging.models import MessageTemplate

ROLES = ["project_manager", "finance_officer", "field_officer", "agronomist",
         "training_coordinator", "procurement_officer", "me_officer", "data_clerk", "auditor"]
CONFIG_DEFAULTS = [
    ("group.target_size", "int", 10), ("group.size_min", "int", 8), ("group.size_max", "int", 12),
    ("allocation.mode", "enum", "group"),
    ("lease.signer_type", "enum", "project"), ("lease.payer_type", "enum", "project"),
    ("lease.rent_basis", "enum", "per_acre"),
    ("inputs.recovery_mode", "enum", "deduction"),
    ("reporting.frequency", "enum", "weekly"), ("reporting.lateness_basis", "enum", "observed"),
    ("settlement.split", "json", {"mode": "equal"}), ("settlement.min_payout", "decimal", 0),
    ("payment.method", "enum", "mpesa_b2c"), ("payment.timing_days", "int", 7),
    ("training.completion_rule", "enum", "attendance"),
]
CHART = [
    ("1000", "Bank", "asset"), ("1010", "M-Pesa float", "asset"),
    ("1100", "Receivables - buyers", "asset"), ("1150", "Harvest clearing", "asset"),
    ("1200", "Input stock", "asset"), ("1300", "Advances - youth inputs", "asset"),
    ("2000", "Payables - suppliers", "liability"), ("2100", "Payables - landowners", "liability"),
    ("2200", "Payables - youth settlements", "liability"),
    ("3000", "Grant fund balance", "equity"),
    ("4000", "Grant income", "income"), ("4100", "Harvest sale income", "income"),
    ("5000", "Lease expense", "expense"), ("5100", "Input expense", "expense"),
    ("5200", "Training expense", "expense"), ("5300", "Transport", "expense"),
    ("5400", "Project staff costs", "expense"), ("5500", "Admin", "expense"),
]
# All 13 §41 templates, taken from messaging.DEFAULT_TEMPLATES so the seed
# can never drift from the templates the service actually uses.
from apps.messaging.services import DEFAULT_TEMPLATES
TEMPLATES = [
    (key, channel, en, sw, variables)
    for key, (channel, en, sw, variables) in sorted(DEFAULT_TEMPLATES.items())
]

class Command(BaseCommand):
    help = "Seed reference data (roles, config defaults, chart of accounts, message templates)."
    def handle(self, *args, **options):
        for role in ROLES:
            Group.objects.get_or_create(name=role)
        for key, vtype, default in CONFIG_DEFAULTS:
            ConfigSetting.objects.get_or_create(key=key, defaults={"value_type": vtype, "description": f"Seed default: {default}"})
        for code, name, atype in CHART:
            Account.objects.get_or_create(code=code, defaults={"name": name, "account_type": atype})
        for key, channel, en, sw, variables in TEMPLATES:
            MessageTemplate.objects.update_or_create(
                key=key, defaults={"channel": channel, "body_en": en,
                                   "body_sw": sw, "variables": list(variables)})
        self.stdout.write(self.style.SUCCESS("Seeded roles, config defaults, chart of accounts, message templates."))
