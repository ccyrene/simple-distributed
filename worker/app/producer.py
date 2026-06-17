import argparse
import json
import time
from datetime import datetime, timezone

import redis

from .config import PM25_STREAM, REDIS_URL
from .sample_data import build_sample_payload
from .schema import seed_sample_areas


def enqueue(sequence: int) -> str:
    payload = build_sample_payload(sequence)
    job_id = f"demo-{int(datetime.now(timezone.utc).timestamp())}-{sequence}"
    r = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    r.xadd(
        PM25_STREAM,
        {
            "job_id": job_id,
            "source": payload["source"],
            "payload": json.dumps(payload, ensure_ascii=False),
        },
    )
    return job_id


def main() -> None:
    parser = argparse.ArgumentParser(description="Emit demo PM2.5 jobs into Redis Stream.")
    parser.add_argument("--loop", action="store_true", help="Keep emitting jobs.")
    parser.add_argument("--interval", type=int, default=20, help="Loop interval in seconds.")
    args = parser.parse_args()

    seed_sample_areas()
    sequence = 1
    while True:
        job_id = enqueue(sequence)
        print(f"queued {job_id}", flush=True)
        sequence += 1
        if not args.loop:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
