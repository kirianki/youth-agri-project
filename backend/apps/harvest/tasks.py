from celery import shared_task
@shared_task
def noop_task():
    return "ok"
