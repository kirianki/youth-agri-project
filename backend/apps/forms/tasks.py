from celery import shared_task
@shared_task
def generate_obligations():
    return {"generated": 0}
@shared_task
def obligation_status_sweep():
    from .services import sweep_obligation_statuses
    return sweep_obligation_statuses()


@shared_task
def generate_obligations_for_active_assignments():
    """Expand obligations 60 days ahead for every active assignment."""
    from datetime import date, timedelta
    from .models import FormAssignment
    from .services import generate_obligations_for_assignment

    total = 0
    for assignment in FormAssignment.objects.filter(is_active=True):
        # Owners are resolved per scope by the staff generate endpoint;
        # the scheduled task covers region-scoped assignments here.
        if assignment.scope_type != "region" or assignment.region is None:
            continue
        from apps.people.models import Group
        owners = []
        due = max(date.today(), assignment.starts_on)
        for _ in range(9):  # ~60 days weekly
            for group in Group.objects.filter(region=assignment.region, is_deleted=False):
                owners.append({"group": group, "region": assignment.region,
                               "due_date": due, "grace_days": 3,
                               "season_crop": assignment.season_crop})
            due += timedelta(days=7)
        total += generate_obligations_for_assignment(assignment, owners)
    return {"generated": total}
