"""/tags: every tag with its apps (docs/tags.md)."""

import json

from fastapi import APIRouter

from backend.db_helper import dictify_rows, get_database_connection

router = APIRouter()


@router.get("/tags")
def get_tags():
    """Every tag by name, with the ids of its apps: [] for a tag with no app."""
    with get_database_connection() as connection:
        rows = connection.execute("""
            select
                tag.id AS tag_id,
                tag.name,
                json_group_array(app_tag.app_id) filter (where app_tag.app_id is not null)
                    AS app_ids
            from tag
            left join app_tag on app_tag.tag_id = tag.id
            group by tag.id
            order by tag.name collate nocase
            """).fetchall()
    return [
        {**row, "app_ids": json.loads(row["app_ids"])} for row in dictify_rows(rows)
    ]
