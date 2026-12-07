"""Allow exact common Notification envelopes while retaining domain event guards."""

from django.db import migrations

SQL = """
CREATE OR REPLACE FUNCTION core_outbox_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'UPDATE' THEN
    IF ROW(NEW.id, NEW.topic, NEW.producer, NEW.partition_key, NEW.stream_sequence,
           NEW.aggregate_type, NEW.aggregate_id, NEW.event_type, NEW.event_version,
           NEW.created_at)
       IS DISTINCT FROM
       ROW(OLD.id, OLD.topic, OLD.producer, OLD.partition_key, OLD.stream_sequence,
           OLD.aggregate_type, OLD.aggregate_id, OLD.event_type, OLD.event_version,
           OLD.created_at) THEN
      RAISE EXCEPTION 'Immutable event envelope'
        USING ERRCODE='23514', CONSTRAINT='chk_core_outbox_immutable';
    END IF;
    IF NEW.data IS DISTINCT FROM OLD.data THEN
      -- Permit only expired mail secret redaction (data.data.secret -> null) for identity events.
      IF OLD.producer <> 'identity-service'
         OR NEW.data - 'data' IS DISTINCT FROM OLD.data - 'data'
         OR (NEW.data->'data') - 'secret' IS DISTINCT FROM (OLD.data->'data') - 'secret'
         OR jsonb_typeof(NEW.data->'data'->'secret') IS DISTINCT FROM 'null' THEN
        RAISE EXCEPTION 'Immutable event payload'
          USING ERRCODE='23514', CONSTRAINT='chk_core_outbox_immutable';
      END IF;
    END IF;
  END IF;
  IF TG_OP = 'INSERT' AND (
      jsonb_typeof(NEW.data) IS DISTINCT FROM 'object'
      OR NEW.data->>'event_id' IS DISTINCT FROM NEW.id::text
      OR NEW.data->>'event_type' IS DISTINCT FROM NEW.event_type
      OR NEW.data->>'event_version' IS DISTINCT FROM NEW.event_version::text
      OR (NEW.event_type NOT IN ('notification.email.requested', 'notification.deadletter.reported')
          AND NEW.data->>'aggregate_id' IS DISTINCT FROM NEW.aggregate_id)
      OR (NEW.event_type IN ('notification.email.requested', 'notification.deadletter.reported')
          AND NEW.data ? 'aggregate_id')
      OR NEW.data->>'producer' IS DISTINCT FROM NEW.producer
      OR jsonb_typeof(NEW.data->'data') IS DISTINCT FROM 'object'
  ) THEN
    RAISE EXCEPTION 'Event metadata mismatch'
      USING ERRCODE='23514', CONSTRAINT='chk_core_outbox_envelope';
  END IF;
  IF TG_OP = 'INSERT' AND NEW.producer = 'work-service' AND (
      NEW.stream_sequence IS NULL
      OR NEW.data->>'project_id' IS DISTINCT FROM NEW.partition_key
      OR NEW.data->>'project_sequence' IS DISTINCT FROM NEW.stream_sequence::text
      OR jsonb_typeof(NEW.data->'entity_version') IS DISTINCT FROM 'number'
  ) THEN
    RAISE EXCEPTION 'Work event metadata mismatch'
      USING ERRCODE='23514', CONSTRAINT='chk_core_outbox_envelope';
  END IF;
  RETURN NEW;
END $$;
"""

REVERSE = """
CREATE OR REPLACE FUNCTION core_outbox_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'UPDATE' THEN
    IF ROW(NEW.id, NEW.topic, NEW.producer, NEW.partition_key, NEW.stream_sequence,
           NEW.aggregate_type, NEW.aggregate_id, NEW.event_type, NEW.event_version,
           NEW.created_at)
       IS DISTINCT FROM
       ROW(OLD.id, OLD.topic, OLD.producer, OLD.partition_key, OLD.stream_sequence,
           OLD.aggregate_type, OLD.aggregate_id, OLD.event_type, OLD.event_version,
           OLD.created_at) THEN
      RAISE EXCEPTION 'Immutable event envelope'
        USING ERRCODE='23514', CONSTRAINT='chk_core_outbox_immutable';
    END IF;
    IF NEW.data IS DISTINCT FROM OLD.data THEN
      -- Permit only expired mail secret redaction (data.data.secret -> null) for identity events.
      IF OLD.producer <> 'identity-service'
         OR NEW.data - 'data' IS DISTINCT FROM OLD.data - 'data'
         OR (NEW.data->'data') - 'secret' IS DISTINCT FROM (OLD.data->'data') - 'secret'
         OR jsonb_typeof(NEW.data->'data'->'secret') IS DISTINCT FROM 'null' THEN
        RAISE EXCEPTION 'Immutable event payload'
          USING ERRCODE='23514', CONSTRAINT='chk_core_outbox_immutable';
      END IF;
    END IF;
  END IF;
  IF TG_OP = 'INSERT' AND (
      jsonb_typeof(NEW.data) IS DISTINCT FROM 'object'
      OR NEW.data->>'event_id' IS DISTINCT FROM NEW.id::text
      OR NEW.data->>'event_type' IS DISTINCT FROM NEW.event_type
      OR NEW.data->>'event_version' IS DISTINCT FROM NEW.event_version::text
      OR NEW.data->>'aggregate_id' IS DISTINCT FROM NEW.aggregate_id
      OR NEW.data->>'producer' IS DISTINCT FROM NEW.producer
      OR jsonb_typeof(NEW.data->'data') IS DISTINCT FROM 'object'
  ) THEN
    RAISE EXCEPTION 'Event metadata mismatch'
      USING ERRCODE='23514', CONSTRAINT='chk_core_outbox_envelope';
  END IF;
  IF TG_OP = 'INSERT' AND NEW.producer = 'work-service' AND (
      NEW.stream_sequence IS NULL
      OR NEW.data->>'project_id' IS DISTINCT FROM NEW.partition_key
      OR NEW.data->>'project_sequence' IS DISTINCT FROM NEW.stream_sequence::text
      OR jsonb_typeof(NEW.data->'entity_version') IS DISTINCT FROM 'number'
  ) THEN
    RAISE EXCEPTION 'Work event metadata mismatch'
      USING ERRCODE='23514', CONSTRAINT='chk_core_outbox_envelope';
  END IF;
  RETURN NEW;
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("messaging", "0003_alter_outboxevent_producer")]
    operations = [migrations.RunSQL(SQL, REVERSE)]
