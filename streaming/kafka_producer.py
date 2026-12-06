"""Sends a simulated stream of events to a Kafka topic, so that the streaming pieces have something
to read. Two kinds: sensor readings and card transactions. A drift option adds a new field partway
through, which the consumer must notice.

    python -m streaming.kafka_producer --kind sensor --rate 5
"""

import argparse
import json
import random
import time
from datetime import datetime, timedelta, timezone

TOPIC = "prism-events"
KINDS = ("sensor", "transaction")
START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def make_event(kind: str, number: int, rng: random.Random, drift: bool = False) -> dict:
    """One event. The same seed and number give the same event (apart from the timestamp's clock)."""
    at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    if kind == "sensor":
        event = {
            "event_id": number,
            "sensor_id": f"s-{rng.randint(1, 8):02d}",
            "ts": at,
            "temperature": round(rng.gauss(21.0, 3.0), 2),
            "humidity": round(min(max(rng.gauss(55.0, 10.0), 0.0), 100.0), 1),
            "pressure": round(rng.gauss(1013.0, 6.0), 1),
        }
        if drift:
            event["firmware"] = rng.choice(["1.4", "1.5"])
    elif kind == "transaction":
        event = {
            "event_id": number,
            "account_id": f"a-{rng.randint(1, 50):03d}",
            "ts": at,
            "amount": round(rng.lognormvariate(3.2, 1.0), 2),
            "currency": "USD",
            "merchant_category": rng.choice(["grocery", "fuel", "travel", "dining", "online"]),
            "status": rng.choices(["approved", "declined"], weights=[93, 7])[0],
        }
        if drift:
            event["channel"] = rng.choice(["card", "wallet"])
    else:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    return event


def run(args: argparse.Namespace) -> int:
    from confluent_kafka import Producer

    rng = random.Random(args.seed)
    producer = Producer(
        {"bootstrap.servers": args.bootstrap, "linger.ms": 20, "broker.address.family": "v4"}
    )
    problems = []

    def delivered(error, message) -> None:
        if error:
            problems.append(str(error))

    sent = 0
    try:
        while args.count == 0 or sent < args.count:
            drift = args.drift_after > 0 and sent >= args.drift_after
            event = make_event(args.kind, sent + 1, rng, drift)
            producer.produce(args.topic, json.dumps(event).encode(), callback=delivered)
            producer.poll(0)
            sent += 1
            if args.rate > 0:
                time.sleep(1 / args.rate)
    except KeyboardInterrupt:
        pass
    waiting = producer.flush(15)
    if problems or waiting:
        reason = problems[0] if problems else "the broker did not answer"
        print(f"{len(problems) + waiting} events were not delivered: {reason}")
        return 1
    print(f"Sent {sent} {args.kind} events to {args.topic}.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Send simulated events to Kafka.")
    parser.add_argument("--kind", choices=KINDS, default="sensor")
    parser.add_argument(
        "--rate", type=float, default=5.0, help="events per second; 0 is as fast as possible"
    )
    parser.add_argument("--count", type=int, default=0, help="stop after this many; 0 keeps going")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--drift-after", type=int, default=0, help="add a new field after this many events"
    )
    parser.add_argument("--topic", default=TOPIC)
    parser.add_argument("--bootstrap", default="localhost:9092")
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
