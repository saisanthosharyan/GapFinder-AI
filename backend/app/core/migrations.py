from sqlalchemy import inspect

from app.core.database import engine


def upgrade_schema():
    inspector = inspect(engine)
    columns = {
        column["name"]
        for column in inspector.get_columns("topics")
    }

    if "source_page" not in columns:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "ALTER TABLE topics ADD COLUMN source_page INTEGER"
            )
        print("Added topics.source_page.")
    else:
        print("topics.source_page already exists.")


if __name__ == "__main__":
    upgrade_schema()
