"""/tag-groups: every tag group with its tags and their apps, and the routes that create,
rename and delete a group or a tag (docs/tags.md)."""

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


class Name(BaseModel):
    # A tag's or a group's name. Trimmed, and 422 when blank: the columns' CHECK refuses
    # both.
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class TagColorUpdate(BaseModel):
    # 422 for a name TagColor doesn't list.
    color: TagColor | None


@router.get("/tag-groups")
def get_tag_groups():
    """
    Every tag group, the default one first, then by name. Each with whether it is the
    default group and its tags by name: each tag with its colour (null for none),
    whether it is a default tag and the ids of its apps ([] for none).
    """
    with get_database_connection() as connection:
        rows = connection.execute("""
            with
                -- Each tag with the ids of its apps.
                tag_with_app_ids as (
                    select
                        tag.id,
                        tag.tag_group_id,
                        tag.name,
                        tag.color,
                        tag.default_key,
                        json_group_array(app_tag.app_id)
                            filter (where app_tag.app_id is not null) as app_ids
                    from tag
                    left join app_tag on app_tag.tag_id = tag.id
                    group by tag.id
                )
            select
                tag_group.id as tag_group_id,
                tag_group.name,
                tag_group.default_key is not null as is_default,
                json_group_array(
                    json_object(
                        'tag_id', tag_with_app_ids.id,
                        'name', tag_with_app_ids.name,
                        'color', tag_with_app_ids.color,
                        'is_default', json(iif(
                            tag_with_app_ids.default_key is null, 'false', 'true'
                        )),
                        'app_ids', json(tag_with_app_ids.app_ids)
                    )
                    order by tag_with_app_ids.name collate nocase
                ) filter (where tag_with_app_ids.id is not null) as tags
            from tag_group
            left join tag_with_app_ids
                on tag_with_app_ids.tag_group_id = tag_group.id
            group by tag_group.id
            order by tag_group.default_key is null, tag_group.name collate nocase
            """).fetchall()
    return dictify_rows(rows, bool_columns=("is_default",), json_columns=("tags",))


@contextmanager
def _conflict_if_name_taken(detail: str):
    """409 with `detail` when the block writes a name taken, case ignored."""
    try:
        yield
    except sqlite3.IntegrityError as error:
        # The names' unique indexes are the only ones a tag or group route can break.
        if error.sqlite_errorname != "SQLITE_CONSTRAINT_UNIQUE":
            raise
        raise HTTPException(status_code=409, detail=detail) from error


@router.post("/tag-groups", status_code=204)
def create_tag_group(group: Name):
    """Create a group with no tag. Returns no content, 409 when the name is taken."""
    with get_database_connection() as connection:
        with _conflict_if_name_taken("Another group has this name"):
            connection.execute(
                "insert into tag_group (name) values (:name)", {"name": group.name}
            )
        connection.commit()


@router.put("/tag-groups/{tag_group_id}/name", status_code=204)
def rename_tag_group(tag_group_id: int, group: Name):
    """
    Rename a group. Returns no content, 404 when the group doesn't exist, 409 when
    another group has the name.
    """
    with get_database_connection() as connection:
        with _conflict_if_name_taken("Another group has this name"):
            row = connection.execute(
                """
                update tag_group set name = :name where id = :tag_group_id returning id
                """,
                {"tag_group_id": tag_group_id, "name": group.name},
            ).fetchone()
        row_or_404(row, "No such tag_group")
        connection.commit()


@router.delete("/tag-groups/{tag_group_id}", status_code=204)
def delete_tag_group(tag_group_id: int):
    """
    Delete a group a person created, its tags and their app_tag rows, in one
    transaction. Returns no content, 404 when the group doesn't exist, 409 for the
    default group: it holds the default tags.
    """
    with get_database_connection() as connection:
        row = row_or_404(
            connection.execute(
                "select default_key from tag_group where id = :tag_group_id",
                {"tag_group_id": tag_group_id},
            ).fetchone(),
            "No such tag_group",
        )
        # The poller suggests the default tags by their key: their group stays.
        if row["default_key"] is not None:
            raise HTTPException(
                status_code=409, detail="The default group can't be deleted"
            )
        params = {"tag_group_id": tag_group_id}
        connection.execute(
            "delete from app_tag where tag_group_id = :tag_group_id", params
        )
        connection.execute("delete from tag where tag_group_id = :tag_group_id", params)
        connection.execute("delete from tag_group where id = :tag_group_id", params)
        connection.commit()


@router.post("/tag-groups/{tag_group_id}/tags", status_code=204)
def create_tag(tag_group_id: int, tag: Name):
    """
    Create a tag with no app in a group. Returns no content, 404 when the group doesn't
    exist, 409 when the group has a tag with the name.
    """
    with get_database_connection() as connection:
        check_existence(connection, "tag_group", tag_group_id)
        with _conflict_if_name_taken("Another tag of this group has this name"):
            connection.execute(
                "insert into tag (name, tag_group_id) values (:name, :tag_group_id)",
                {"name": tag.name, "tag_group_id": tag_group_id},
            )
        connection.commit()


@router.put("/tags/{tag_id}/name", status_code=204)
def rename_tag(tag_id: int, tag: Name):
    """
    Rename a tag. Returns no content, 404 when the tag doesn't exist, 409 when another
    tag of its group has the name.
    """
    with get_database_connection() as connection:
        with _conflict_if_name_taken("Another tag of this group has this name"):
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
