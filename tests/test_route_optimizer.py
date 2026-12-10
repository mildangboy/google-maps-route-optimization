import io
import json
import unittest
from itertools import chain, permutations, product
from math import inf, isfinite
from random import Random
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from maps_client import MapsClient, MapsError, Stop, directions_links
from route_optimizer import main
from route_search import optimize_route, priority_groups


def route_meters(distances, order):
    return sum(distances[a][b] for a, b in zip(order, order[1:]))


class RouteSearchTests(unittest.TestCase):
    def test_exact_matches_brute_force_on_directed_disconnected_matrices(self):
        random = Random(1234)
        for case in range(40):
            with self.subTest(case=case):
                stops = random.randint(2, 8)
                priorities = [random.choice((None, "first", "last")) for _ in range(stops)]
                distances = [
                    [random.randint(0, 40) if random.random() > 0.25 else inf for _ in range(stops + 1)]
                    for _ in range(stops + 1)
                ]
                groups = priority_groups(priorities)
                orders = (
                    (0, *chain.from_iterable(parts))
                    for parts in product(*(permutations(group) for group in groups))
                )
                meters, order = min((route_meters(distances, order), order) for order in orders)
                route = optimize_route(distances, groups)
                if isfinite(meters):
                    self.assertTrue(route.exact)
                    self.assertEqual((route.meters, route.order), (meters, order))
                else:
                    self.assertIsNone(route)

    def test_group_endpoint_depends_on_cost_to_the_next_group(self):
        distances = [
            [0, 1, 2, inf],
            [inf, 0, 1, 1],
            [inf, 1, 0, 100],
            [inf, inf, inf, 0],
        ]
        route = optimize_route(distances, priority_groups(["first", "first", "last"]))
        self.assertEqual(route.order, (0, 2, 1, 3))
        self.assertEqual(route.meters, 4)

    def test_approximate_route_preserves_all_groups_and_distance(self):
        random = Random(413)
        priorities = [None, "first", "last"] * 14
        distances = [
            [random.randint(1, 1000) for _ in range(len(priorities) + 1)]
            for _ in range(len(priorities) + 1)
        ]
        groups = priority_groups(priorities)
        route = optimize_route(distances, groups)
        self.assertFalse(route.exact)
        self.assertEqual(route.order[0], 0)
        start = 1
        for group in groups:
            self.assertCountEqual(route.order[start:start + len(group)], group)
            start += len(group)
        self.assertEqual(route.meters, route_meters(distances, route.order))


class MapsTests(unittest.TestCase):
    @patch("maps_client.urlopen")
    def test_matrix_batches_directed_routes_by_response_indices(self, urlopen):
        seen = []

        def respond(request, timeout):
            payload = json.loads(request.data)
            origins = [int(waypoint["waypoint"]["placeId"]) for waypoint in payload["origins"]]
            destinations = [int(waypoint["waypoint"]["placeId"]) for waypoint in payload["destinations"]]
            self.assertEqual(payload["travelMode"], "DRIVE")
            self.assertEqual(payload["routingPreference"], "TRAFFIC_UNAWARE")
            self.assertEqual(request.get_header("X-goog-api-key"), "test-key")
            self.assertLessEqual(len(origins) * len(destinations), 625)
            seen.append((origins, destinations))
            result = []
            for i, origin in enumerate(origins):
                for j, destination in enumerate(destinations):
                    if (origin, destination) == (0, 2):
                        entry = {"condition": "ROUTE_NOT_FOUND"}
                    elif (origin, destination) == (0, 1):
                        entry = {"condition": "ROUTE_EXISTS"}
                    else:
                        entry = {"condition": "ROUTE_EXISTS", "distanceMeters": origin * 100 + destination}
                    if i:
                        entry["originIndex"] = i
                    if j:
                        entry["destinationIndex"] = j
                    result.append(entry)
            return io.BytesIO(json.dumps(list(reversed(result))).encode())

        urlopen.side_effect = respond
        stops = [Stop(f"장소 {i}", str(i)) for i in range(27)]
        groups = priority_groups([None] * 25 + ["last"])
        distances = MapsClient("test-key").distance_matrix(stops, groups)
        self.assertEqual(len(seen), 3)
        self.assertEqual(distances[0][1], 0)
        self.assertEqual(distances[0][2], inf)
        self.assertEqual(distances[25][1], 2501)
        self.assertEqual(distances[1][25], 125)
        self.assertEqual(distances[25][26], 2526)
        self.assertEqual(distances[0][26], inf)
        self.assertEqual(distances[26][25], inf)

    @patch("maps_client.urlopen")
    def test_matrix_errors_do_not_look_like_unreachable_roads(self, urlopen):
        urlopen.return_value = io.BytesIO(b'[{"status":{"code":8}}]')
        with self.assertRaisesRegex(MapsError, "한도"):
            MapsClient("test-key").distance_matrix([Stop("A", "A"), Stop("B", "B")], [(1,)])

    @patch("maps_client.urlopen")
    def test_matrix_rejects_truncated_result(self, urlopen):
        urlopen.return_value = io.BytesIO(b"[]")
        with self.assertRaisesRegex(MapsError, "누락"):
            MapsClient("test-key").distance_matrix([Stop("A", "A"), Stop("B", "B")], [(1,)])

    def test_mobile_links_preserve_waypoints_and_overlap_endpoints(self):
        stops = [Stop(f"장소 {i} & 상가", f"id{i}") for i in range(12)]
        links = directions_links(stops)
        self.assertEqual(len(links), 3)
        recovered = []
        for link in links:
            query = parse_qs(urlsplit(link).query)
            if recovered:
                self.assertEqual(query["origin_place_id"][0], recovered[-1])
            else:
                recovered.extend(query["origin_place_id"])
            waypoint_ids = query.get("waypoint_place_ids", [""])[0].split("|")
            self.assertLessEqual(len(waypoint_ids), 3)
            recovered.extend(waypoint_ids)
            recovered.extend(query["destination_place_id"])
        self.assertEqual(recovered, [stop.place_id for stop in stops])

    def test_url_length_can_require_shorter_segments(self):
        stops = [Stop(f"{i}" + "길" * 85, f"id{i}") for i in range(3)]
        links = directions_links(stops)
        self.assertEqual(len(links), 2)
        self.assertTrue(all(len(link) <= 2048 for link in links))


class CliTests(unittest.TestCase):
    @patch("route_optimizer.print_links")
    @patch("maps_client.urlopen")
    def test_cli_uses_autocomplete_place_id_and_matrix_to_output_route(self, urlopen, print_links):
        urlopen.side_effect = [
            io.BytesIO(b'{"status":"OK","results":[{"formatted_address":"Start","place_id":"s"}]}'),
            io.BytesIO(b'{"status":"ZERO_RESULTS","results":[]}'),
            io.BytesIO(b'{"suggestions":[{"placePrediction":{"text":{"text":"Suggested"},"placeId":"p"}}]}'),
            io.BytesIO(b'{"status":"OK","results":[{"formatted_address":"Destination","place_id":"p"}]}'),
            io.BytesIO(b'[{"condition":"ROUTE_EXISTS","distanceMeters":1250}]'),
        ]
        console = io.StringIO()
        inputs = ["start", "-1", "1", "partial", "1", "first"]
        with (
            patch("sys.argv", ["route_optimizer.py"]),
            patch.dict("os.environ", {"GOOGLE_MAPS_API_KEY": "test-key"}),
            patch("builtins.input", side_effect=inputs),
            patch("sys.stdout", console),
        ):
            self.assertEqual(main(), 0)
        self.assertIn("Destination [first]", console.getvalue())
        self.assertIn("1.25 km", console.getvalue())
        selected = urlopen.call_args_list[3].args[0]
        self.assertEqual(parse_qs(urlsplit(selected.full_url).query)["place_id"], ["p"])
        printed_url = print_links.call_args.args[0][0]
        self.assertEqual(parse_qs(urlsplit(printed_url).query)["destination_place_id"], ["p"])
