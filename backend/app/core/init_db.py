from app.core.database import Base, engine
from app import models


def initialize_database():
    Base.metadata.create_all(bind=engine)

    print("DATABASE INITIALIZED SUCCESSFULLY")
    print("Registered tables:")

    for table_name in Base.metadata.tables:
        print(f"  - {table_name}")


if __name__ == "__main__":
    initialize_database()
