from rest_framework import serializers


class DeadlineReminderEventSerializer(serializers.Serializer):
    task_id = serializers.UUIDField()
    due_date = serializers.DateField()
    deadline_revision = serializers.CharField()
    reminder_window = serializers.DateField()
    recipient_ids = serializers.ListField(child=serializers.UUIDField())
    intent_id = serializers.RegexField(r"^[0-9a-f]{64}$")
