"""Count primes below 200,000. Each shard handles a disjoint arithmetic progression."""
import json
import math
import os
import socket
import time

index = int(os.environ["JOB_COMPLETION_INDEX"])
parts = int(os.environ["PARTS"])
started = time.monotonic()


def is_prime(n):
    return all(n % divisor for divisor in range(2, math.isqrt(n) + 1))


count = sum(is_prime(n) for n in range(2 + index, 200_000, parts))
print(json.dumps({
    "node": os.environ.get("NODE_NAME", socket.gethostname()),
    "index": index, "parts": parts, "primes": count,
    "seconds": round(time.monotonic() - started, 4)
}))
