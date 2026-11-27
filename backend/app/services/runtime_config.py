from sqlalchemy.orm import Session

from app.models import SystemConfig


def get_config_int(db: Session, key: str, default: int) -> int:
    item = db.query(SystemConfig).filter(SystemConfig.key == key).first()
    if not item:
        return default
    try:
        return int((item.value or {}).get("value", default))
    except (TypeError, ValueError):
        return default
