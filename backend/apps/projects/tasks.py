from celery import shared_task
@shared_task
def calendar_regenerate():
    return {"regenerated": 0}
