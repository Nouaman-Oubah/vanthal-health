"""A small factory that builds list/get/create/update/delete routes for a model."""

import datetime as dt
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import create_model
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import current_user, require_editor
from .db import get_db
from .models import AuditLog


def _to_dict(obj, fields: list[str], extra) -> dict[str, Any]:
    out = {"id": obj.id}
    for f in fields:
        out[f] = getattr(obj, f)
    if extra:
        out.update(extra(obj))
    return out


def build_crud(model, prefix: str, *, fields: dict[str, type], search: list[str],
               filters: list[str], default_sort: str, extra=None, extra_sort: dict | None = None,
               options=None) -> APIRouter:
    """fields: editable columns and their python types (used for the create/update schemas)."""
    router = APIRouter(prefix=f"/api/{prefix}", tags=[prefix])
    names = list(fields)
    Create = create_model(f"{model.__name__}Create", **{k: (t, ...) for k, t in fields.items()})
    Update = create_model(f"{model.__name__}Update", **{k: (Optional[t], None) for k, t in fields.items()})

    def base_query():
        q = select(model)
        if options:
            q = q.options(*options)
        return q

    @router.get("")
    def list_items(db: Session = Depends(get_db), _=Depends(current_user),
                   q: str = "", sort: str = default_sort, page: int = Query(1, ge=1),
                   page_size: int = Query(25, ge=1, le=500), filter: list[str] = Query(default=[])):
        stmt = base_query()
        if q:
            like = f"%{q.lower()}%"
            stmt = stmt.where(or_(*[func.lower(getattr(model, c)).like(like) for c in search]))
        for f in filter:  # filter=field:value
            key, _, val = f.partition(":")
            if key in filters and val != "":
                col = getattr(model, key)
                ptype = col.type.python_type
                if ptype is bool:
                    stmt = stmt.where(col == (val.lower() == "true"))
                elif ptype is int:
                    stmt = stmt.where(col == int(val))
                else:
                    stmt = stmt.where(col == val)
        total = db.scalar(select(func.count()).select_from(stmt.subquery()))
        direction = desc if sort.startswith("-") else asc
        key = sort.lstrip("-")
        if extra_sort and key in extra_sort:
            stmt = stmt.order_by(direction(extra_sort[key]))
        elif hasattr(model, key):
            stmt = stmt.order_by(direction(getattr(model, key)))
        stmt = stmt.order_by(model.id).offset((page - 1) * page_size).limit(page_size)
        rows = db.scalars(stmt).all()
        return {"total": total, "page": page, "page_size": page_size,
                "items": [_to_dict(r, names, extra) for r in rows]}

    @router.get("/{item_id}")
    def get_item(item_id: int, db: Session = Depends(get_db), _=Depends(current_user)):
        obj = db.get(model, item_id)
        if obj is None:
            raise HTTPException(404, "Not found")
        return _to_dict(obj, names, extra)

    def _save(db: Session, obj, user, action: str):
        try:
            db.flush()
            db.add(AuditLog(username=user.username, action=action, entity=prefix, entity_id=obj.id))
            db.commit()
        except IntegrityError as e:
            db.rollback()
            raise HTTPException(409, f"Conflicts with an existing record: {e.orig}")
        db.refresh(obj)
        return _to_dict(obj, names, extra)

    @router.post("", status_code=201)
    def create_item(body: Create, db: Session = Depends(get_db), user=Depends(require_editor)):
        obj = model(**body.model_dump())
        db.add(obj)
        return _save(db, obj, user, "create")

    @router.patch("/{item_id}")
    def update_item(item_id: int, body: Update, db: Session = Depends(get_db), user=Depends(require_editor)):
        obj = db.get(model, item_id)
        if obj is None:
            raise HTTPException(404, "Not found")
        for k, v in body.model_dump(exclude_unset=True).items():
            setattr(obj, k, v)
        return _save(db, obj, user, "update")

    @router.delete("/{item_id}", status_code=204)
    def delete_item(item_id: int, db: Session = Depends(get_db), user=Depends(require_editor)):
        obj = db.get(model, item_id)
        if obj is None:
            raise HTTPException(404, "Not found")
        try:
            db.delete(obj)
            db.add(AuditLog(username=user.username, action="delete", entity=prefix, entity_id=item_id))
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "This record is used elsewhere (orders, stock...). Mark it inactive instead.")

    return router
