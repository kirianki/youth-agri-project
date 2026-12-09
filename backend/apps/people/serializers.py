from rest_framework import serializers
from .models import Youth, Group, RegisterParty, EligibilityCheck, Consent, GroupMembership
class YouthSerializer(serializers.ModelSerializer):
    class Meta: model = Youth; fields = "__all__"; read_only_fields = ("code", "national_id_hash", "national_id_last4")
class GroupSerializer(serializers.ModelSerializer):
    class Meta: model = Group; fields = "__all__"; read_only_fields = ("code",)
class RegisterPartySerializer(serializers.ModelSerializer):
    class Meta: model = RegisterParty; fields = "__all__"; read_only_fields = ("code",)
class EligibilityCheckSerializer(serializers.ModelSerializer):
    class Meta: model = EligibilityCheck; fields = "__all__"
class ConsentSerializer(serializers.ModelSerializer):
    class Meta: model = Consent; fields = "__all__"
class GroupMembershipSerializer(serializers.ModelSerializer):
    class Meta: model = GroupMembership; fields = "__all__"
