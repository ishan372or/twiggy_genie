from __future__ import annotations

import argparse
import csv
import json
import logging
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from sqlalchemy.dialects.postgresql import insert

try:
    from app.database import SessionLocal
    from app.models.restaurant import Restaurant
    from app.models.dish import Dish
except ModuleNotFoundError:
    from backend.app.database import SessionLocal
    from backend.app.models.restaurant import Restaurant
    from backend.app.models.dish import Dish


logger = logging.getLogger("twiggy.seed")

DATASET_URL = (
    "https://d2ufls9ug2ki79.cloudfront.net/"
    "uploaded/1797832421911-twiggy_genie_v1.zip"
)

BATCH_SIZE = 500


def boolean(value: Any, default=False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return str(value).strip().lower() in {
        "1", "true", "yes", "y", "on"
    }


def number(value: Any, converter, default=None):
    try:
        return converter(value)
    except (TypeError, ValueError):
        return default


def allergens(value: Any) -> list[str]:
    if value is None or value == "":
        return []

    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]

    value = str(value).strip()

    try:
        parsed = json.loads(value)
        if isinstance(parsed, list):
            return [str(x).strip() for x in parsed if str(x).strip()]
    except json.JSONDecodeError:
        pass

    return [x.strip() for x in value.split(";") if x.strip()]


def read_records(root: Path, stem: str) -> list[dict]:
    for path in root.rglob(f"{stem}.json"):
        with path.open(encoding="utf-8") as f:
            data = json.load(f)
        return [x for x in data if isinstance(x, dict)]

    for path in root.rglob(f"{stem}.csv"):
        with path.open(encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    raise FileNotFoundError(f"Could not find {stem}.json or {stem}.csv")


def download_dataset(url: str) -> Path:
    temporary = tempfile.NamedTemporaryFile(
        prefix="twiggy-dataset-",
        suffix=".zip",
        delete=False,
    )
    path = Path(temporary.name)

    try:
        logger.info("Downloading dataset...")
        with urllib.request.urlopen(url, timeout=60) as response:
            while True:
                chunk = response.read(65536)
                if not chunk:
                    break
                temporary.write(chunk)

        temporary.close()
        logger.info("Download complete: %.2f MB", path.stat().st_size / 1_000_000)
        return path

    except Exception:
        temporary.close()
        path.unlink(missing_ok=True)
        raise


def chunks(records: list[dict], size: int):
    for start in range(0, len(records), size):
        yield records[start:start + size]


def prepare_restaurants(records: list[dict]):
    result = {}

    for raw in records:
        rid = str(raw.get("id", "")).strip()
        name = str(raw.get("name", "")).strip()
        city = str(raw.get("city", "")).strip()

        lat = number(raw.get("lat"), float)
        lng = number(raw.get("lng"), float)
        rating = number(raw.get("rating"), float, 0.0)
        price_band = number(raw.get("price_band"), int, 2)

        if (
            not rid or not name or not city
            or lat is None or lng is None
            or not 0 <= rating <= 5
            or not 1 <= price_band <= 4
        ):
            continue

        result[rid] = {
            "id": rid,
            "name": name,
            "city": city,
            "cuisine": str(raw.get("cuisine", "")).strip(),
            "description": str(raw.get("description", "")),
            "lat": lat,
            "lng": lng,
            "rating": rating,
            "open_hours": str(raw.get("open_hours", "")).strip(),
            "is_open": boolean(raw.get("is_open")),
            "price_band": price_band,
            "base_prep_minutes": number(
                raw.get("base_prep_minutes"), int, 0
            ),
        }

    return list(result.values())


def prepare_dishes(records: list[dict], restaurant_ids: set[str]):
    result = {}

    for raw in records:
        did = str(raw.get("id", "")).strip()
        rid = str(raw.get("restaurant_id", "")).strip()
        name = str(raw.get("name", "")).strip()
        veg_type = str(raw.get("veg_type", "")).strip().lower()

        price = number(raw.get("price"), float)
        spice = number(raw.get("spice_level"), int, 1)
        prep = number(raw.get("prep_minutes"), int, 0)
        rating = number(raw.get("rating"), float, 0.0)

        if (
            not did or not rid or rid not in restaurant_ids
            or not name
            or veg_type not in {"veg", "egg", "nonveg"}
            or price is None or price < 0
            or not 0 <= spice <= 5
            or prep < 0
            or not 0 <= rating <= 5
        ):
            continue

        result[did] = {
            "id": did,
            "restaurant_id": rid,
            "name": name,
            "veg_type": veg_type,
            "jain_friendly": boolean(raw.get("jain_friendly")),
            "spice_level": spice,
            "allergens": allergens(raw.get("allergens")),
            "price": price,
            "prep_minutes": prep,
            "rating": rating,
            "is_available": boolean(raw.get("is_available"), True),
            "description": raw.get("description"),
        }

    return list(result.values())


def bulk_upsert(db, model, records: list[dict]):
    if not records:
        return

    table = model.__table__

    for batch in chunks(records, BATCH_SIZE):
        statement = insert(table).values(batch)

        update_values = {
            column.name: getattr(statement.excluded, column.name)
            for column in table.columns
            if column.name != "id"
        }

        statement = statement.on_conflict_do_update(
            index_elements=["id"],
            set_=update_values,
        )

        db.execute(statement)


def seed_database(dataset_path: Path):
    temporary = None
    db = SessionLocal()

    try:
        if dataset_path.is_dir():
            root = dataset_path
        else:
            temporary = tempfile.TemporaryDirectory(
                prefix="twiggy-seed-"
            )
            with zipfile.ZipFile(dataset_path) as archive:
                archive.extractall(temporary.name)
            root = Path(temporary.name)

        logger.info("Reading restaurant and dish data...")

        raw_restaurants = read_records(root, "restaurants")
        raw_dishes = read_records(root, "dishes")

        logger.info(
            "Loaded %d restaurants and %d dishes",
            len(raw_restaurants),
            len(raw_dishes),
        )

        restaurants = prepare_restaurants(raw_restaurants)
        restaurant_ids = {x["id"] for x in restaurants}

        dishes = prepare_dishes(raw_dishes, restaurant_ids)

        logger.info(
            "Validated %d restaurants and %d dishes",
            len(restaurants),
            len(dishes),
        )

        logger.info("Inserting restaurants in batches...")
        bulk_upsert(db, Restaurant, restaurants)

        logger.info("Inserting dishes in batches...")
        bulk_upsert(db, Dish, dishes)

        logger.info("Committing database transaction...")
        db.commit()

        result = {
            "restaurants": len(restaurants),
            "dishes": len(dishes),
            "restaurants_skipped": len(raw_restaurants) - len(restaurants),
            "dishes_skipped": len(raw_dishes) - len(dishes),
        }

        logger.info("SEED SUCCESSFUL: %s", result)
        return result

    except Exception:
        db.rollback()
        logger.exception("SEED FAILED")
        raise

    finally:
        db.close()
        if temporary:
            temporary.cleanup()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--url", default=DATASET_URL)
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s: %(message)s",
    )

    downloaded = None

    try:
        dataset = args.dataset

        if dataset is None:
            downloaded = download_dataset(args.url)
            dataset = downloaded

        seed_database(dataset)

    finally:
        if downloaded:
            downloaded.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
