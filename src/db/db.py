from argparse import ArgumentParser
from pathlib import Path

from sqlmodel import create_engine
from sqlmodel import SQLModel

import models  # needed for database creation
from data import create_sample_data

DEFAULT_DATABASE_URL = f"sqlite:///{Path(__file__).resolve().parent.parent.parent / "database.db"}"


def create_db_and_tables(
        database_url: str = DEFAULT_DATABASE_URL,
        sample_data: bool = False,
        sample_size: int = 20,
):
    engine = create_engine(database_url, echo=True)
    SQLModel.metadata.create_all(engine)

    if sample_data:
        create_sample_data(engine, sample_size)


def get_parser() -> ArgumentParser:
    _parser = ArgumentParser()
    _parser.add_argument(
        "database_url",
        nargs="?",
        type=str,
        help="Database URL, e.g. sqlite:///database.db",
        default=DEFAULT_DATABASE_URL,
    )
    _parser.add_argument(
        "--sample-data",
        action="store_true",
        help="Create sample data and insert into database",
    )
    _parser.add_argument(
        "--sample-size",
        type=int,
        default=20,
        help="Sample size of orders to create if --sample-data is set",
    )

    return _parser


if __name__ == "__main__":
    parser = get_parser()
    args = parser.parse_args()
    create_db_and_tables(args.database_url, args.sample_data)
