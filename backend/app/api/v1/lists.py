from fastapi import APIRouter
from sqlalchemy import delete, select

from app.core.deps import DB, OptionalUser, Writer
from app.core.errors import AppError, forbidden, not_found
from app.models import ListItem, MusicList
from app.repositories import catalog as catalog_repo
from app.schemas import ListIn, ListItemIn
from app.services import serialize

router = APIRouter(prefix="/lists", tags=["lists"])


async def _owned(db: DB, list_id: str, user_id: str) -> MusicList:
    entry = await db.get(MusicList, list_id)
    if entry is None:
        raise not_found("Список не знайдено")
    if entry.user_id != user_id:
        raise forbidden("Це чужий список")
    return entry


async def _payload(db: DB, entry: MusicList) -> dict:
    items = await db.scalars(select(ListItem).where(ListItem.list_id == entry.id).order_by(ListItem.position))
    return serialize.music_list(entry, items)


@router.get("/{list_id}")
async def get_list(list_id: str, db: DB, user: OptionalUser):
    entry = await db.get(MusicList, list_id)
    if entry is None or (not entry.is_public and (not user or user.id != entry.user_id)):
        raise not_found("Список не знайдено")
    return await _payload(db, entry)


@router.post("", status_code=201)
async def create_list(data: ListIn, user: Writer, db: DB):
    entry = MusicList(user_id=user.id, **data.model_dump())
    db.add(entry)
    await db.commit()
    return await _payload(db, entry)


@router.patch("/{list_id}")
async def update_list(list_id: str, data: ListIn, user: Writer, db: DB):
    entry = await _owned(db, list_id, user.id)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(entry, key, value)
    await db.commit()
    return await _payload(db, entry)


@router.put("/{list_id}/items")
async def set_items(list_id: str, items: list[ListItemIn], user: Writer, db: DB):
    """Replaces all items; their order in the body is the order in the list."""
    entry = await _owned(db, list_id, user.id)
    found = await catalog_repo.main_ids(db, [i.album_id for i in items])
    ids = [found.get(i.album_id) for i in items]
    if len(ids) != len(set(ids)) or len(ids) > 500 or None in ids:
        raise AppError(422, "bad_items", "Альбоми в списку мають існувати й не повторюватися")
    await db.execute(delete(ListItem).where(ListItem.list_id == list_id))
    db.add_all(ListItem(list_id=list_id, album_id=album_id, position=n, note=i.note)
               for n, (album_id, i) in enumerate(zip(ids, items, strict=True)))
    await db.commit()
    return await _payload(db, entry)


@router.delete("/{list_id}", status_code=204)
async def delete_list(list_id: str, user: Writer, db: DB):
    await db.delete(await _owned(db, list_id, user.id))
    await db.commit()
