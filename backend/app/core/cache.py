"""Results that are the same until something is written to the database.

The key is `pg_current_snapshot()`: PostgreSQL changes it with every committed write, so two equal values see exactly
the same data. It is read before the data, therefore a stored result can be newer than its key but never older.
"""

import asyncio
from collections import OrderedDict
from collections.abc import Awaitable, Callable

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

SIZE = 64
_stored: OrderedDict[tuple, tuple[str, object]] = OrderedDict()
_locks: dict[tuple, asyncio.Lock] = {}


async def unchanged[T](db: AsyncSession, key: tuple, make: Callable[[], Awaitable[T]]) -> T:
    """The stored result of `make`, which must not be modified by the caller."""
    state, writing = (await db.execute(text(
        "SELECT pg_current_snapshot()::text, pg_current_xact_id_if_assigned() IS NOT NULL"))).one()
    if writing:  # this transaction has changes nobody else can see
        return await make()
    loop = asyncio.get_running_loop()
    async with _locks.setdefault((key[0], id(loop)), asyncio.Lock()):  # many requests at once count it only once
        if key in _stored and _stored[key][0] == state:
            _stored.move_to_end(key)
            return _stored[key][1]
        result = await make()
        _stored[key] = (state, result)
        _stored.move_to_end(key)
        if len(_stored) > SIZE:
            _stored.popitem(last=False)
        return result
