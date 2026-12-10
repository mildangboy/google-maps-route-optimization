from dataclasses import dataclass
from heapq import nsmallest
from math import inf


EXACT_GROUP_LIMIT = 12
BEAM_WIDTH = 96
RELOCATION_PASSES = 12


@dataclass(frozen=True)
class Route:
    order: tuple[int, ...]
    meters: int
    exact: bool


def priority_groups(priorities):
    return [
        group
        for priority in ("first", None, "last")
        if (group := tuple(i for i, value in enumerate(priorities, 1) if value == priority))
    ]


def optimize_route(distances, groups):
    """Find an open route from stop 0 through the ordered groups."""
    exact = all(len(group) <= EXACT_GROUP_LIMIT for group in groups)
    endings = [(0, (0,))]
    for group in groups:
        endings = search_group(distances, group, endings)
        if not endings:
            return None

    meters, order = min(endings)
    if not exact:
        meters, order = improve_by_relocation(distances, groups, meters, order)
    return Route(order, meters, exact)


def search_group(distances, group, endings):
    # Keep the cheapest complete prefix for each (visited set, last stop).
    # Retaining different group endpoints lets the next group influence the route.
    states = {(0, order[-1]): (meters, order) for meters, order in endings}
    full_mask = (1 << len(group)) - 1
    for visited_count in range(1, len(group) + 1):
        next_states = {}
        for (visited, last), (meters, order) in states.items():
            remaining = full_mask ^ visited
            while remaining:
                bit = remaining & -remaining
                remaining ^= bit
                stop = group[bit.bit_length() - 1]
                leg = distances[last][stop]
                if leg == inf:
                    continue
                key = (visited | bit, stop)
                candidate = (meters + leg, (*order, stop))
                previous = next_states.get(key)
                if previous is None or candidate < previous:
                    next_states[key] = candidate

        if not next_states:
            return []
        if len(group) > EXACT_GROUP_LIMIT and visited_count < len(group):
            states = dict(nsmallest(BEAM_WIDTH, next_states.items(), key=lambda item: item[1]))
        else:
            states = next_states
    return list(states.values())


def improve_by_relocation(distances, groups, meters, order):
    # A virtual end with zero-cost incoming edges handles open-route moves.
    end = len(distances)
    edges = [(*row, 0) for row in distances]
    order = (*order, end)
    spans = []
    start = 1
    for group in groups:
        stop = start + len(group)
        spans.append(range(start, stop))
        start = stop

    for _ in range(RELOCATION_PASSES):
        best_move = None
        best_meters = meters
        for span in spans:
            for source in span:
                before, moved, after = order[source - 1:source + 2]
                removed_cost = edges[before][moved] + edges[moved][after]
                shortcut = edges[before][after]
                if shortcut == inf:
                    continue
                shorter = order[:source] + order[source + 1:]
                for target in span:
                    if target == source:
                        continue
                    left, right = shorter[target - 1:target + 1]
                    candidate = (
                        meters - removed_cost + shortcut - edges[left][right]
                        + edges[left][moved] + edges[moved][right]
                    )
                    if candidate < best_meters:
                        best_meters = candidate
                        best_move = (shorter, target, moved)
        if best_move is None:
            break
        shorter, target, moved = best_move
        order = (*shorter[:target], moved, *shorter[target:])
        meters = best_meters
    return meters, order[:-1]
