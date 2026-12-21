"""Fixed-work Python CPU comparison. Runs on each machine, no external modules."""
from concurrent.futures import ProcessPoolExecutor
import json
import math
import multiprocessing
import platform
from statistics import median
from time import perf_counter


def primes(_):
    count = 1  # prime 2
    for n in range(3, 200_000, 2):
        for d in range(3, math.isqrt(n) + 1, 2):
            if n % d == 0:
                break
        else:
            count += 1
    if count != 17984:
        raise RuntimeError("Prime count failed")
    return count


def benchmark():
    # Same four complete tasks per sample, rotating order to reduce warm-up bias.
    series = {1: [], 4: []}
    with ProcessPoolExecutor(max_workers=4, mp_context=multiprocessing.get_context("spawn")) as pool:
        primes(0)
        list(pool.map(primes, range(4)))
        for trial in range(3):
            for workers in ((1, 4) if trial % 2 == 0 else (4, 1)):
                start = perf_counter()
                job = map if workers == 1 else pool.map
                results = list(job(primes, range(4)))
                elapsed = perf_counter() - start
                if len(results) != 4:
                    raise RuntimeError("Incomplete CPU sample")
                series[workers].append(round(elapsed, 6))
    one, four = median(series[1]), median(series[4])
    return dict(python=platform.python_version(), architecture=platform.machine(),
                primes_per_task=17984, tasks_per_sample=4, seconds=series,
                serial_tasks_s=round(4 / one, 3), parallel_tasks_s=round(4 / four, 3),
                speedup=round(one / four, 2))


if __name__ == "__main__":
    print(json.dumps(benchmark()))
