from celery import Celery

from src.core.config import settings

celery_app = Celery(
    "liveinfo",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Ho_Chi_Minh",
    enable_utc=False,
    worker_max_tasks_per_child=200,
    task_acks_late=True,
)

# Beat schedule (defaults can be overridden via env if needed)
celery_app.conf.beat_schedule = {
    "collect-and-process-active-packages": {
        "task": "automation.collect_and_process_active_packages",
        "schedule": 30.0 * 60,  # every 30 minutes
    },
    "publish-approved": {
        "task": "publishers.publish_approved",
        "schedule": 60.0 * 60,  # every 1 hour
    },
}

# Ensure Celery workers register task modules on startup.
celery_app.autodiscover_tasks(
    packages=[
        "src.automation",
        "src.collectors",
        "src.processors",
        "src.publishers",
    ],
    force=True,
)
