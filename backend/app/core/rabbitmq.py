import aio_pika

from app.core.config import settings

_connection: aio_pika.abc.AbstractRobustConnection | None = None
_channel: aio_pika.abc.AbstractChannel | None = None

RESERVATION_QUEUE = "reservation_requests"
RESERVATION_RESULT_EXCHANGE = "reservation_results"


async def get_rabbitmq_channel() -> aio_pika.abc.AbstractChannel:
    global _connection, _channel
    if _connection is None or _connection.is_closed:
        _connection = await aio_pika.connect_robust(settings.RABBITMQ_URL)
    if _channel is None or _channel.is_closed:
        _channel = await _connection.channel()
        await _channel.set_qos(prefetch_count=10)
        await _channel.declare_queue(RESERVATION_QUEUE, durable=True)
    return _channel


async def publish_message(queue_name: str, body: bytes):
    channel = await get_rabbitmq_channel()
    await channel.default_exchange.publish(
        aio_pika.Message(body=body, delivery_mode=aio_pika.DeliveryMode.PERSISTENT),
        routing_key=queue_name,
    )


async def close_rabbitmq():
    global _connection, _channel
    if _channel and not _channel.is_closed:
        await _channel.close()
    if _connection and not _connection.is_closed:
        await _connection.close()
    _connection = None
    _channel = None
