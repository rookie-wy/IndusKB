from celery import Celery
from ikb.core.config import settings

celery_app = Celery(
    'industrial_kb',
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=['ikb.tasks']
)

celery_app.conf.update(
    task_serializer='json',
    result_serializer='json',
    accept_content=['json'],
    timezone='Asia/Shanghai',
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_default_queue='default',
)