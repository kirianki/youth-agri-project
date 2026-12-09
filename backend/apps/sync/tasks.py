from celery import shared_task


@shared_task
def noop_task():
    return "ok"


@shared_task
def process_sync_batch_task(credential_id, device_uuid, items):
    """Celery wrapper around :func:`apps.sync.services.process_sync_batch`.

    Runs eagerly in dev/test (``CELERY_TASK_ALWAYS_EAGER``); in production
    a batch can be queued here instead of processed inline.
    """
    from apps.accounts.models import YouthCredential
    from .services import process_sync_batch

    credential = YouthCredential.objects.get(pk=credential_id)
    return process_sync_batch(credential=credential, device=device_uuid, items=items)
