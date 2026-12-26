from __future__ import annotations

import argparse
import csv
import json
import logging
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Iterable

try:
    from app.database import SessionLocal, init_db
    from app.models.dish import Dish
    from app.models.restaurant import Restaurant
except ModuleNotFoundError:  # pragma: no cover - supports `python -m backend.seed_database`
    from backend.app.database import SessionLocal, init_db
    from backend.app.models.dish import Dish
    from backend.app.models.restaurant import Restaurant

logger = logging.getLogger("twiggy.seed")
DATASET_URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip"


def _bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def _number(value: Any, converter, default: Any = None) -> Any:
    try:
        return converter(value)
    except (TypeError, ValueError):
        return default


def _allergens(value: Any) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]
    except json.JSONDecodeError:
        pass
    return [item.strip() for item in text.split(";") if item.strip()]


def _json_records(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return [record for record in data if isinstance(record, dict)]


def _csv_records(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _find_dataset_file(root: Path, name: str) -> Path:
    matches = list(root.rglob(name))
    if not matches:
        raise FileNotFoundError(f"Dataset file not found: {name}")
    return matches[0]


def _dataset_root(dataset_path: Path) -> tuple[Path, tempfile.TemporaryDirectory[str] | None]:
    if dataset_path.is_dir():
        return dataset_path, None
    if dataset_path.suffix.lower() != ".zip":
        raise ValueError("Dataset path must be a ZIP file or extracted dataset directory")
    temporary = tempfile.TemporaryDirectory(prefix="twiggy-seed-")
    with zipfile.ZipFile(dataset_path) as archive:
        archive.extractall(temporary.name)
    return Path(temporary.name), temporary


def _records(root: Path, stem: str) -> list[dict[str, Any]]:
    json_path = root.rglob(f"{stem}.json")
    for path in json_path:
        return _json_records(path)
    return _csv_records(_find_dataset_file(root, f"{stem}.csv"))


def _download_dataset(url: str) -> Path:
    temporary = tempfile.NamedTemporaryFile(prefix="twiggy-dataset-", suffix=".zip", delete=False)
    path = Path(temporary.name)
    try:
        logger.info("Downloading dataset from %s", url)
        with urllib.request.urlopen(url, timeout=60) as response, temporary:
            while chunk := response.read(65536):
                temporary.write(chunk)
    except Exception:
        temporary.close()
        path.unlink(missing_ok=True)
        raise
    return path


def _upsert_restaurant(db, raw: dict[str, Any]) -> str | None:
    restaurant_id = str(raw.get("id", "")).strip()
    name = str(raw.get("name", "")).strip()
    city = str(raw.get("city", "")).strip()
    if not restaurant_id or not name or not city:
        return None
    lat = _number(raw.get("lat"), float)
    lng = _number(raw.get("lng"), float)
    rating = _number(raw.get("rating"), float, 0.0)
    price_band = _number(raw.get("price_band"), int, 2)
    if lat is None or lng is None or not 0 <= rating <= 5 or not 1 <= price_band <= 4:
        return None
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        restaurant = Restaurant(id=restaurant_id)
        db.add(restaurant)
    restaurant.name = name
    restaurant.city = city
    restaurant.cuisine = str(raw.get("cuisine", "")).strip()
    restaurant.description = str(raw.get("description", ""))
    restaurant.lat = lat
    restaurant.lng = lng
    restaurant.rating = rating
    restaurant.open_hours = str(raw.get("open_hours", "")).strip()
    restaurant.is_open = _bool(raw.get("is_open"))
    restaurant.price_band = price_band
    return restaurant_id


def _upsert_dish(db, raw: dict[str, Any], restaurant_ids: set[str]) -> bool:
    dish_id = str(raw.get("id", "")).strip()
    restaurant_id = str(raw.get("restaurant_id", "")).strip()
    name = str(raw.get("name", "")).strip()
    veg_type = str(raw.get("veg_type", "")).strip().lower()
    price = _number(raw.get("price"), float)
    if (
        not dish_id
        or not restaurant_id
        or restaurant_id not in restaurant_ids
        or not name
        or veg_type not in {"veg", "egg", "nonveg"}
        or price is None
        or price < 0
    ):
        return False
    spice_level = _number(raw.get("spice_level"), int, 1)
    prep_minutes = _number(raw.get("prep_minutes"), int, 0)
    rating = _number(raw.get("rating"), float, 0.0)
    if not 0 <= spice_level <= 5 or prep_minutes < 0 or not 0 <= rating <= 5:
        return False
    dish = db.get(Dish, dish_id)
    if dish is None:
        dish = Dish(id=dish_id)
        db.add(dish)
    dish.restaurant_id = restaurant_id
    dish.name = name
    dish.veg_type = veg_type
    dish.jain_friendly = _bool(raw.get("jain_friendly"))
    dish.spice_level = spice_level
    dish.allergens = _allergens(raw.get("allergens"))
    dish.price = price
    dish.prep_minutes = prep_minutes
    dish.rating = rating
    return True


def seed_database(dataset_path: str | Path, db=None) -> dict[str, int]:
    owns_session = db is None
    db = db or SessionLocal()
    temporary: tempfile.TemporaryDirectory[str] | None = None
    try:
        root, temporary = _dataset_root(Path(dataset_path))
        restaurant_records = _records(root, "restaurants")
        dish_records = _records(root, "dishes")
        restaurant_ids: set[str] = set()
        restaurant_inserted = restaurant_updated = restaurant_skipped = 0
        for raw in restaurant_records:
            restaurant_id = str(raw.get("id", "")).strip()
            existed = db.get(Restaurant, restaurant_id) if restaurant_id else None
            result = _upsert_restaurant(db, raw)
            if result is None:
                restaurant_skipped += 1
            else:
                restaurant_ids.add(result)
                if existed is None:
                    restaurant_inserted += 1
                else:
                    restaurant_updated += 1
        db.flush()
        dish_inserted = dish_updated = dish_skipped = 0
        seen_dishes: set[str] = set()
        for raw in dish_records:
            dish_id = str(raw.get("id", "")).strip()
            if dish_id in seen_dishes:
                dish_skipped += 1
                continue
            seen_dishes.add(dish_id)
            existed = db.get(Dish, dish_id) if dish_id else None
            if not _upsert_dish(db, raw, restaurant_ids):
                dish_skipped += 1
            elif existed is None:
                dish_inserted += 1
            else:
                dish_updated += 1
        db.commit()
        result = {
            "restaurants_inserted": restaurant_inserted,
            "restaurants_updated": restaurant_updated,
            "restaurants_skipped": restaurant_skipped,
            "dishes_inserted": dish_inserted,
            "dishes_updated": dish_updated,
            "dishes_skipped": dish_skipped,
        }
        logger.info("Seed complete: %s", result)
        return result
    except Exception:
        db.rollback()
        logger.exception("Seed failed")
        raise
    finally:
        if temporary is not None:
            temporary.cleanup()
        if owns_session:
            db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Twiggy Genie restaurants and dishes")
    parser.add_argument("--dataset", type=Path, help="Path to twiggy_genie_v1.zip or extracted dataset directory")
    parser.add_argument("--url", default=DATASET_URL, help="Dataset URL used when --dataset is omitted")
    parser.add_argument(
        "--initialize-schema",
        action="store_true",
        help="Use development-only SQLAlchemy schema creation before seeding; prefer Alembic in production",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if args.initialize_schema:
        init_db()
    downloaded: Path | None = None
    try:
        dataset = args.dataset
        if dataset is None:
            downloaded = _download_dataset(args.url)
            dataset = downloaded
        seed_database(dataset)
    finally:
        if downloaded is not None:
            downloaded.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
