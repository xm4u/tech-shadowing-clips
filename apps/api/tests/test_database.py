from sqlalchemy import create_engine, inspect, text

from app.database import migrate_clip_columns


def test_migrates_existing_sqlite_clip_table():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(
            text("CREATE TABLE clips (id INTEGER PRIMARY KEY, importance_score FLOAT)")
        )

    migrate_clip_columns(engine)

    columns = {column["name"] for column in inspect(engine).get_columns("clips")}
    assert {
        "shadowing_score",
        "vocabulary_score",
        "technical_score",
        "completeness_score",
        "category",
        "is_recommended",
    } <= columns
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO clips (id) VALUES (1)"))
        recommended = connection.scalar(
            text("SELECT is_recommended FROM clips WHERE id = 1")
        )
    assert recommended == 0
