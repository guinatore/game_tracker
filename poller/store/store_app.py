"""What a store knows about an app: returned by each store's read_app()."""

from dataclasses import dataclass


@dataclass(frozen=True)
class StoreApp:
    """An app in the store that installed it. All None when no store did."""

    store: str | None  # app.store, e.g 'steam'
    app_id: str | None  # The app's id in that store, e.g '367520'
    name: str | None
    icon_png: bytes | None  # None when the store gives none: the exe's is used.
