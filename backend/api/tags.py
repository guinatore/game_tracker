"""/tags: every tag with its group and its apps, and the routes that create, rename and
delete a tag (docs/tags.md)."""

import sqlite3
from contextlib import contextmanager
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints

from backend.api.helpers import check_existence, row_or_404
from backend.db_helper import dictify_rows, get_database_connection

router = APIRouter()

# The colours a tag can have, by name: the frontend draws each one (tokens.css).
TagColor = Literal["red", "orange", "yellow", "green", "teal", "blue", "violet", "pink"]


class TagName(BaseModel):
    # Trimmed, and 422 when blank: the column's CHECK refuses both.
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class TagColorUpdate(BaseModel):
    # 422 for a name TagColor doesn't list.
    color: TagColor | None


@router.get("/tags")
def get_tags():
    """
    Every tag by name, with its group, its colour (null for none), whether it is a
    default tag and the ids of its apps: [] for a tag with no app.
    """
    with get_database_connection() as connection:
        rows = connection.execute("""
            select
                tag.id AS tag_id,
                tag.name,
                tag.tag_group_id,
                tag.color,
                tag.default_key is not null AS is_default,
                json_group_array(app_tag.app_id) filter (where app_tag.app_id is not null)
                    AS app_ids
            from tag
            left join app_tag on app_tag.tag_id = tag.id
            group by tag.id
            order by tag.name collate nocase
            """).fetchall()
    return dictify_rows(rows, bool_columns=("is_default",), json_columns=("app_ids",))


@contextmanager
def _conflict_if_name_taken():
    """409 when the block writes a tag name another tag of its group has, case ignored."""
    try:
        yield
    except sqlite3.IntegrityError as error:
        # tag_name_nocase is the only unique constraint a tag route can break.
        if error.sqlite_errorname != "SQLITE_CONSTRAINT_UNIQUE":
            raise
        raise HTTPException(
            status_code=409, detail="Another tag of this group has this name"
        ) from error


@router.post("/tag-groups/{tag_group_id}/tags", status_code=204)
def create_tag(tag_group_id: int, tag: TagName):
    """
    Create a tag with no app in a group. Returns no content, 404 when the group doesn't
    exist, 409 when the group has a tag with the name.
    """
    with get_database_connection() as connection:
        check_existence(connection, "tag_group", tag_group_id)
        with _conflict_if_name_taken():
            connection.execute(
                "insert into tag (name, tag_group_id) values (:name, :tag_group_id)",
                {"name": tag.name, "tag_group_id": tag_group_id},
            )
        connection.commit()


@router.put("/tags/{tag_id}/name", status_code=204)
def rename_tag(tag_id: int, tag: TagName):
    """
    Rename a tag. Returns no content, 404 when the tag doesn't exist, 409 when another
    tag of its group has the name.
    """
    with get_database_connection() as connection:
        with _conflict_if_name_taken():
            row = connection.execute(
                "update tag set name = :name where id = :tag_id returning id",
                {"tag_id": tag_id, "name": tag.name},
            ).fetchone()
        row_or_404(row, "No such tag")
        connection.commit()


@router.delete("/tags/{tag_id}", status_code=204)
def delete_tag(tag_id: int):
    """
    Delete a tag a person created and take it off its apps, in one transaction. Returns
    no content, 404 when the tag doesn't exist, 409 for a default tag (docs/tags.md).
    """
    with get_database_connection() as connection:
        row = row_or_404(
            connection.execute(
                "select default_key from tag where id = :tag_id", {"tag_id": tag_id}
            ).fetchone(),
            "No such tag",
        )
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


@router.put("/tags/{tag_id}/color", status_code=204)
def set_tag_color(tag_id: int, update: TagColorUpdate):
    """
    Give a tag a colour, or none with null. Returns no content, 404 when the tag doesn't
    exist, 422 for a colour TagColor doesn't list.
    """
    with get_database_connection() as connection:
        row = connection.execute(
            "update tag set color = :color where id = :tag_id returning id",
            {"tag_id": tag_id, "color": update.color},
        ).fetchone()
        row_or_404(row, "No such tag")
        connection.commit()
