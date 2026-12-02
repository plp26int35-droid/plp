from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Hook, TrainUnit
from app.models.enums import HOOK_EN_SERVICE


async def create_unit_with_hooks(db: AsyncSession, label: str, cars: int, hooks_per_car: int) -> TrainUnit:
    unit = TrainUnit(label=label)
    db.add(unit)
    await db.flush()
    for c in range(1, cars + 1):
        for h in range(1, hooks_per_car + 1):
            db.add(Hook(unit_id=unit.id, car_number=c, hook_number=h, status=HOOK_EN_SERVICE))
    await db.flush()
    return unit
