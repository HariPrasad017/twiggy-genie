import asyncio
from datetime import datetime, timezone
import logging
from app.config import get_settings
from app.database import db_session
from app.models import new_uuid, utcnow_iso

logger = logging.getLogger(__name__)

ORDER_PIPELINE = [
    ("PLACED", "ACCEPTED", "Restaurant accepted your order."),
    ("ACCEPTED", "PREPARING", "Chef is preparing your dishes."),
    ("PREPARING", "OUT_FOR_DELIVERY", "Delivery partner picked up your order."),
    ("OUT_FOR_DELIVERY", "DELIVERED", "Order delivered. Enjoy your meal!"),
]


def advance_due_orders(delay_seconds: float | None = None) -> int:
    """Synchronously advance any active orders whose current stage elapsed >= delay_seconds."""
    settings = get_settings()
    delay = delay_seconds if delay_seconds is not None else settings.ORDER_STATUS_DELAY_SECONDS
    now_dt = datetime.now(timezone.utc)
    advanced = 0

    with db_session() as conn:
        rows = conn.execute(
            "SELECT id, status, updated_at FROM orders WHERE status IN ('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY')"
        ).fetchall()
        for row in rows:
            updated_dt = datetime.fromisoformat(row["updated_at"])
            elapsed = (now_dt - updated_dt).total_seconds()
            if elapsed < delay:
                continue
            for curr, nxt, note in ORDER_PIPELINE:
                if row["status"] == curr:
                    now_iso = utcnow_iso()
                    conn.execute(
                        "UPDATE orders SET status = ?, updated_at = ? WHERE id = ? AND status = ?",
                        (nxt, now_iso, row["id"], curr),
                    )
                    conn.execute(
                        "INSERT INTO order_status_history (id, order_id, status, note, created_at) VALUES (?, ?, ?, ?, ?)",
                        (new_uuid(), row["id"], nxt, note, now_iso),
                    )
                    advanced += 1
                    break
        if advanced:
            conn.commit()
    return advanced


async def order_simulator_loop(stop_event: asyncio.Event) -> None:
    """Background task advancing active orders through the lifecycle."""
    while not stop_event.is_set():
        try:
            advance_due_orders()
        except Exception as exc:
            logger.warning("Order simulator tick error: %s", exc)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=0.5)
        except asyncio.TimeoutError:
            pass
