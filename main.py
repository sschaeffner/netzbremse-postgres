import datetime
import json
import os
import uuid
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlmodel import Field, SQLModel, Session, select


class SpeedtestResult(SQLModel, table=True):
    filename: str = Field(default=None, primary_key=True)
    sessionId: uuid.UUID
    timestamp: datetime.datetime = Field(index=True)
    endpoint: str
    success: bool
    download: float = Field(nullable=True)
    upload: float = Field(nullable=True)
    latency: float = Field(nullable=True)
    jitter: float = Field(nullable=True)
    downloadLatency: float = Field(nullable=True)
    downloadJitter: float = Field(nullable=True)
    uploadLatency: float = Field(nullable=True)
    uploadJitter: float = Field(nullable=True)
    errorMessage: str = Field(nullable=True)


def make_session():
    engine = create_engine(os.getenv("DB_URL"))

    SQLModel.metadata.create_all(engine)

    return Session(engine)


def read_last_timestamp() -> datetime.datetime | None:
    with make_session() as session:
        statement = select(SpeedtestResult).order_by(SpeedtestResult.timestamp.desc()).limit(1)
        result = session.exec(statement).first()

        if result:
            return result.timestamp
        else:
            return None


def list_files() -> list[Path]:
    p = Path(os.getenv("INPUT_DIR"))
    return [x for x in p.iterdir() if x.is_file()]


def filename_to_datetime(file: Path) -> datetime.datetime:
    timestamp = file.name[10:-6]  # also removes Z
    ts_split = timestamp.split("T")
    date = ts_split[0]
    time = ts_split[1].replace("-", ":", 2).replace("-", ".", 1)

    iso_timestamp = f"{date}T{time}"
    return datetime.datetime.fromisoformat(iso_timestamp)


def filter_files(files: list[Path], min_timestamp: datetime.datetime | None) -> list[Path]:
    if not min_timestamp:
        return files

    def filter_file(file: Path):
        ts = filename_to_datetime(file)

        result = ts > min_timestamp

        return result

    return [
        f
        for f
        in files
        if filter_file(f)
    ]


def read_files(files: list[Path]) -> list[SpeedtestResult]:
    def read_file(path: Path) -> SpeedtestResult:
        print(f"reading {path}...")
        with open(path) as f:
            d = json.load(f)

            if d["success"]:
                return SpeedtestResult(
                    filename=str(path),
                    sessionId=d["sessionID"],
                    timestamp=filename_to_datetime(path),
                    endpoint=d["endpoint"],
                    success=d["success"],
                    download=d["result"]["download"],
                    upload=d["result"]["upload"],
                    latency=d["result"]["latency"],
                    jitter=d["result"]["jitter"],
                    downloadLatency=d["result"]["downLoadedLatency"],
                    downloadJitter=d["result"]["downLoadedJitter"],
                    uploadLatency=d["result"]["upLoadedLatency"],
                    uploadJitter=d["result"]["upLoadedJitter"],
                    error=None
                )
            else:
                return SpeedtestResult(
                    filename=str(path),
                    sessionId=d["sessionID"],
                    timestamp=filename_to_datetime(path),
                    endpoint=d["endpoint"],
                    success=d["success"],
                    download=None,
                    upload=None,
                    latency=None,
                    jitter=None,
                    downloadLatency=None,
                    downloadJitter=None,
                    uploadLatency=None,
                    uploadJitter=None,
                    errorMessage=d["error"]["message"]
                )

    return [read_file(file) for file in files]


def write_data(filtered_results: list[SpeedtestResult]):
    print("inserting...")

    with make_session() as session:
        for result in filtered_results:
            session.add(result)
        session.commit()

    print("...committed")


def main():
    load_dotenv()
    print("Hello from netzbremse-postgres!")

    last_timestamp = read_last_timestamp()
    print(f"last timestamp (from DB): {last_timestamp}")

    input_files = list_files()

    filtered_files = filter_files(input_files, last_timestamp)
    print(f"filtered input files (timestamp >= last from DB): {filtered_files}")

    results = read_files(filtered_files)
    print(f"read {len(results)} results")

    write_data(results)

    print("goodbye")


if __name__ == "__main__":
    main()
