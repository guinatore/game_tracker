import os

# Local DB in the database folder, to change when in production
DATABASE_FOLDER = os.path.dirname(__file__)
DATABASE_NAME = "game_tracker.db"
DATABASE_FULLY_QUALIFIED_NAME = os.path.join(DATABASE_FOLDER, DATABASE_NAME)
