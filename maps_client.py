import json
from dataclasses import dataclass
from math import inf
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


GEOCODING_URL = "https://maps.googleapis.com/maps/api/geocode/json"
AUTOCOMPLETE_URL = "https://places.googleapis.com/v1/places:autocomplete"
MATRIX_URL = "https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix"
MATRIX_BATCH_SIZE = 25
MAX_LINK_STOPS = 5
MAX_LINK_LENGTH = 2048


@dataclass(frozen=True)
class Stop:
    address: str
    place_id: str = ""
    priority: str | None = None


class MapsError(Exception):
    pass


class MapsClient:
    def __init__(self, key):
        self.key = key

    def geocode(self, address=None, *, place_id=None):
        query = {"place_id": place_id} if place_id else {"address": address}
        query.update(key=self.key, language="ko")
        request = Request(f"{GEOCODING_URL}?{urlencode(query)}")
        result = self._read_json("Geocoding API", request)
        status = result.get("status")
        if status == "ZERO_RESULTS":
            return None
        if status != "OK":
            raise MapsError(f"Geocoding API 요청 실패 ({status or '응답 상태 누락'})")
        matches = result.get("results", [])
        if not matches or not matches[0].get("place_id") or not matches[0].get("formatted_address"):
            raise MapsError("Geocoding API 응답에서 주소 정보가 누락되었습니다.")
        match = matches[0]
        return Stop(match["formatted_address"], match["place_id"])

    def suggest(self, query):
        result = self._post(
            "Places API (New)", AUTOCOMPLETE_URL, {"input": query, "languageCode": "ko"},
            "suggestions.placePrediction.placeId,suggestions.placePrediction.text.text",
        )
        return [
            Stop(prediction["text"]["text"], prediction["placeId"])
            for item in result.get("suggestions", [])
            if (prediction := item.get("placePrediction"))
        ]

    def distance_matrix(self, stops, groups):
        distances = [[inf] * len(stops) for _ in stops]
        previous = (0,)
        for group in groups:
            # Only the previous group and this group can precede these destinations.
            origins = previous + group if len(group) > 1 else previous
            for start in range(0, len(origins), MATRIX_BATCH_SIZE):
                origin_batch = origins[start:start + MATRIX_BATCH_SIZE]
                for end in range(0, len(group), MATRIX_BATCH_SIZE):
                    destination_batch = group[end:end + MATRIX_BATCH_SIZE]
                    self._fill_batch(stops, distances, origin_batch, destination_batch)
            previous = group
        return distances

    def _fill_batch(self, stops, distances, origins, destinations):
        result = self._post(
            "Routes API", MATRIX_URL,
            {
                "origins": [{"waypoint": {"placeId": stops[i].place_id}} for i in origins],
                "destinations": [{"waypoint": {"placeId": stops[i].place_id}} for i in destinations],
                "travelMode": "DRIVE",
                "routingPreference": "TRAFFIC_UNAWARE",
            },
            "originIndex,destinationIndex,status,condition,distanceMeters",
        )
        seen = set()
        if not isinstance(result, list):
            raise MapsError("Routes API가 거리 행렬을 반환하지 않았습니다.")
        for leg in result:
            i, j = leg.get("originIndex", 0), leg.get("destinationIndex", 0)
            if not (0 <= i < len(origins) and 0 <= j < len(destinations)) or (i, j) in seen:
                raise MapsError("Routes API 응답에서 구간 번호가 잘못되었습니다.")
            seen.add((i, j))
            origin, destination = origins[i], destinations[j]
            if origin == destination:
                continue
            code = leg.get("status", {}).get("code", 0)
            if code == 8:
                raise MapsError("Routes API 거리 조회 한도에 도달했습니다. Google Cloud의 할당량을 확인하세요.")
            if code:
                raise MapsError(f"Routes API의 {origin + 1}→{destination + 1}번 구간 조회 실패 (코드 {code})")
            condition = leg.get("condition")
            if condition == "ROUTE_EXISTS":
                distances[origin][destination] = leg.get("distanceMeters", 0)
            elif condition != "ROUTE_NOT_FOUND":
                raise MapsError("Routes API 응답에서 구간의 경로 상태가 누락되었습니다.")
        if len(seen) != len(origins) * len(destinations):
            raise MapsError("Routes API 응답에서 일부 거리 정보가 누락되었습니다.")

    def _post(self, service, url, payload, fields):
        request = Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "X-Goog-Api-Key": self.key,
                "X-Goog-FieldMask": fields,
            },
        )
        return self._read_json(service, request)

    @staticmethod
    def _read_json(service, request):
        try:
            with urlopen(request, timeout=30) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code == 429:
                raise MapsError(f"{service} 요청 한도에 도달했습니다 (HTTP 429). Google Cloud의 할당량을 확인하세요.") from None
            raise MapsError(f"{service} 요청 실패 (HTTP {error.code})") from None
        except OSError:
            raise MapsError(f"{service}에 연결할 수 없습니다.") from None
        except (UnicodeError, json.JSONDecodeError):
            raise MapsError(f"{service} 응답을 읽을 수 없습니다.") from None


def directions_url(stops):
    origin, *waypoints, destination = stops
    query = {"api": 1, "travelmode": "driving", "origin": origin.address,
             "destination": destination.address}
    if origin.place_id and destination.place_id:
        query.update(origin_place_id=origin.place_id, destination_place_id=destination.place_id)
    if waypoints:
        query["waypoints"] = "|".join(stop.address for stop in waypoints)
        if all(stop.place_id for stop in waypoints):
            query["waypoint_place_ids"] = "|".join(stop.place_id for stop in waypoints)
    return "https://www.google.com/maps/dir/?" + urlencode(query)


def directions_links(stops):
    links = []
    start = 0
    while start < len(stops) - 1:
        end = min(start + MAX_LINK_STOPS, len(stops))
        for stop in range(end, start + 1, -1):
            url = directions_url(stops[start:stop])
            if len(url) <= MAX_LINK_LENGTH:
                links.append(url)
                start = stop - 1
                break
        else:
            raise MapsError("주소가 너무 길어 Google Maps 링크를 만들 수 없습니다.")
    return links
