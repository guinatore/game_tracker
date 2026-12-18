"""/tags: every tag with its apps, and the routes that create, rename and delete a tag
(docs/tags.md)."""

import sqlite3
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints

from backend.db_helper import dictify_rows, get_database_connection

router = APIRouter()


class TagName(BaseModel):
    # Trimmed, and 422 when blank: the column's CHECK refuses both.
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


@router.get("/tags")
def get_tags():
    """
    Every tag by name, with whether it is a default tag and the ids of its apps: [] for
    a tag with no app.
    """
    with get_database_connection() as connection:
        rows = connection.execute("""
            select
                tag.id AS tag_id,
                tag.name,
                tag.default_key is not null AS is_default,
                json_group_array(app_tag.app_id) filter (where app_tag.app_id is not null)
                    AS app_ids
            from tag
            left join app_tag on app_tag.tag_id = tag.id
            group by tag.id
            order by tag.name collate nocase
            """).fetchall()
    return dictify_rows(rows, bool_columns=("is_default",), json_columns=("app_ids",))


def _write_tag_name(connection, statement: str, params: dict) -> sqlite3.Row | None:
    """
    Run an insert or an update that writes tag.name, and return its first row. 409 when
    another tag has the name, case ignored (the tag_name_nocase index).
    """
    try:
        return connection.execute(statement, params).fetchone()
    except sqlite3.IntegrityError as error:
        # The name is the only unique column these statements write.
        if error.sqlite_errorname != "SQLITE_CONSTRAINT_UNIQUE":
            raise
        raise HTTPException(status_code=409, detail="Another tag has this name")


@router.post("/tags", status_code=204)
def create_tag(tag: TagName):
    """Create a tag with no app. Returns no content, 409 when the name is taken."""
    with get_database_connection() as connection:
        _write_tag_name(
            connection, "insert into tag (name) values (:name)", {"name": tag.name}
        )
        connection.commit()


@router.put("/tags/{tag_id}/name", status_code=204)
def rename_tag(tag_id: int, tag: TagName):
    """
    Rename a tag. Returns no content, 404 when the tag doesn't exist, 409 when another
    tag has the name.
    """
    with get_database_connection() as connection:
        row = _write_tag_name(
            connection,
            "update tag set name = :name where id = :tag_id returning id",
            {"tag_id": tag_id, "name": tag.name},
        )
        connection.commit()
    if row is None:
        raise HTTPException(status_code=404, detail="No such tag")


@router.delete("/tags/{tag_id}", status_code=204)
def delete_tag(tag_id: int):
    """
    Delete a tag a person created and take it off its apps, in one transaction. Returns
    no content, 404 when the tag doesn't exist, 409 for a default tag (docs/tags.md).
    """
    with get_database_connection() as connection:
        row = connection.execute(
            "select default_key from tag where id = :tag_id", {"tag_id": tag_id}
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="No such tag")
        # The poller suggests the default tags by their key: they stay.
        if row["default_key"] is not None:
            raise HTTPException(
                status_code=409, detail="A default tag can't be deleted"
            )
        connection.execute(
            "delete from app_tag where tag_id = :tag_id", {"tag_id": tag_id}
        )
        connection.execute("delete from tag where id = :tag_id", {"tag_id": tag_id})
        connection.commit()
