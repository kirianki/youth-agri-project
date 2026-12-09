from rest_framework import serializers
from .models import Season, Crop, SeasonCrop, GrowthStage, CropCalendarEntry
class SeasonSerializer(serializers.ModelSerializer):
    class Meta: model = Season; fields = "__all__"
class CropSerializer(serializers.ModelSerializer):
    class Meta: model = Crop; fields = "__all__"
class SeasonCropSerializer(serializers.ModelSerializer):
    class Meta: model = SeasonCrop; fields = "__all__"
class GrowthStageSerializer(serializers.ModelSerializer):
    class Meta: model = GrowthStage; fields = "__all__"
class CropCalendarEntrySerializer(serializers.ModelSerializer):
    class Meta: model = CropCalendarEntry; fields = "__all__"
