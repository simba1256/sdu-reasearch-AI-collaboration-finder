
    
  
"""Run with python -m app.scripts.match_worker."""
import logging
import time

import pika
from redis import RedisError

from app.core.config import get_settings
from app.services.match_jobs import QUEUE, broker_connection, process_job

logger = logging.getLogger(__name__)


def consume(channel, method, _properties, body):
    try:
        process_job(body)
    except RedisError:
        # Close the connection so RabbitMQ requeues the unacknowledged job.
        raise
    except (ValueError, KeyError, TypeError):
        logger.exception("Invalid match job")
        channel.basic_reject(method.delivery_tag, requeue=False)
    else:
        channel.basic_ack(method.delivery_tag)


def main():
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    if not settings.redis_url or not settings.rabbitmq_url:
        raise SystemExit("Set REDIS_URL and RABBITMQ_URL before running the match worker.")
    while True:
        try:
            with broker_connection() as connection:
                channel = connection.channel()
                channel.queue_declare(queue=QUEUE, durable=True)
                channel.basic_qos(prefetch_count=1)
                channel.basic_consume(queue=QUEUE, on_message_callback=consume)
                channel.start_consuming()
        except (pika.exceptions.AMQPError, RedisError, OSError):
            logger.warning("Match worker disconnected; reconnecting in two seconds")
            time.sleep(2)


if __name__ == "__main__":
    main()

