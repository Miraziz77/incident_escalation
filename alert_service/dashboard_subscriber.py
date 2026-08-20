import os
import time
import pika
from dotenv import load_dotenv

load_dotenv()


def connect_with_retry(max_attempts=10, delay_seconds=3):
    """RabbitMQ healthcheck может отрапортовать 'healthy' чуть раньше,
    чем брокер реально готов принимать AMQP-соединения - защищаемся
    ретраями на старте, той же логикой, что мы применяли к Celery-задачам."""
    for attempt in range(1, max_attempts + 1):
        try:
            params = pika.URLParameters(os.environ["CELERY_BROKER_URL"])
            connection = pika.BlockingConnection(params)
            print(f"Подключение к RabbitMQ успешно (попытка {attempt})")
            return connection
        except pika.exceptions.AMQPConnectionError as e:
            print(f"Попытка {attempt}/{max_attempts} не удалась: {e}")
            time.sleep(delay_seconds)
    raise RuntimeError("Не удалось подключиться к RabbitMQ после всех попыток")


connection = connect_with_retry()
channel = connection.channel()

channel.exchange_declare(exchange="incidents", exchange_type="topic")

result = channel.queue_declare(queue="", exclusive=True)
queue_name = result.method.queue

channel.queue_bind(exchange="incidents", queue=queue_name, routing_key="*.critical")
channel.queue_bind(
    exchange="incidents", queue=queue_name, routing_key="*.critical.exhausted"
)


def callback(ch, method, properties, body):
    print(f"[DASHBOARD] ({method.routing_key}) {body.decode()}")


channel.basic_consume(queue=queue_name, on_message_callback=callback, auto_ack=True)
print("Dashboard слушает ВСЕ критичные инциденты по всем командам...")
channel.start_consuming()
