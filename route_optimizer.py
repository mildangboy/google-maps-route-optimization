import os
from itertools import permutations
from urllib.parse import quote

import googlemaps
import pyperclip

API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "YOUR_API_KEY")
gmaps = googlemaps.Client(key=API_KEY)


def normalize_priority(value):
    value = value.strip().lower()
    return value if value in {"first", "last"} else None


def geocode_address(address):
    result = gmaps.geocode(address)
    if not result:
        return None
    loc = result[0]
    return {
        "address": loc["formatted_address"],
        "lat": loc["geometry"]["location"]["lat"],
        "lng": loc["geometry"]["location"]["lng"],
        "name": loc["formatted_address"].split(",")[0],
    }


def suggest_addresses(query):
    suggestions = gmaps.places_autocomplete(query)
    return [s["description"] for s in suggestions]


def choose_valid_address(prompt):
    while True:
        raw = input(prompt).strip()
        if raw.lower() == "exit":
            return None

        info = geocode_address(raw)
        if info:
            print(f"유효한 주소: {info['address']}")
            return info

        print(f"주소 '{raw}'를 찾을 수 없습니다.")
        suggestions = suggest_addresses(raw)
        if suggestions:
            print("추천 주소:")
            for i, item in enumerate(suggestions, 1):
                print(f"{i}. {item}")
            sel = input("번호를 선택하거나 'retry'를 입력하세요: ").strip().lower()
            if sel.isdigit() and 1 <= int(sel) <= len(suggestions):
                info = geocode_address(suggestions[int(sel) - 1])
                if info:
                    print(f"선택한 주소: {info['address']}")
                    return info


def get_start_location():
    return choose_valid_address("출발지를 입력하세요 (종료하려면 'exit'): ")


def get_destinations():
    destinations = []
    count = int(input("입력할 목적지 개수를 입력하세요: ").strip())

    for i in range(count):
        info = choose_valid_address(f"목적지 {i + 1} 주소를 입력하세요 (종료하려면 'exit'): ")
        if info is None:
            break
        priority = normalize_priority(input("우선순위를 입력하세요 ('first', 'last' 또는 Enter): "))
        info["priority"] = priority
        destinations.append(info)

    return destinations


def distance_km(origin, destination, cache):
    key = (origin["address"], destination["address"])
    if key in cache:
        return cache[key]

    directions = gmaps.directions(
        (origin["lat"], origin["lng"]),
        (destination["lat"], destination["lng"]),
        mode="driving",
    )

    if not directions:
        cache[key] = float("inf")
        return cache[key]

    leg = directions[0]["legs"][0]
    cache[key] = leg["distance"]["value"] / 1000
    return cache[key]


def route_distance(route, cache):
    total = 0
    for i in range(len(route) - 1):
        total += distance_km(route[i], route[i + 1], cache)
    return total


def calculate_route(start, destinations):
    first_group = [d for d in destinations if d["priority"] == "first"]
    normal_group = [d for d in destinations if d["priority"] is None]
    last_group = [d for d in destinations if d["priority"] == "last"]

    first_perms = list(permutations(first_group)) if first_group else [()]
    normal_perms = list(permutations(normal_group)) if normal_group else [()]
    last_perms = list(permutations(last_group)) if last_group else [()]

    best_route = None
    min_distance = float("inf")
    cache = {}

    for first_perm in first_perms:
        for normal_perm in normal_perms:
            for last_perm in last_perms:
                route = [start] + list(first_perm) + list(normal_perm) + list(last_perm)
                total = route_distance(route, cache)
                if total < min_distance:
                    min_distance = total
                    best_route = route

    return best_route, min_distance


def create_google_maps_link(route):
    base_url = "https://www.google.com/maps/dir/?api=1"
    origin = quote(route[0]["address"])
    destination = quote(route[-1]["address"])
    url = f"{base_url}&origin={origin}&destination={destination}&travelmode=driving"

    if len(route) > 2:
        waypoint_text = "|".join(stop["address"] for stop in route[1:-1])
        url += f"&waypoints={quote(waypoint_text)}"

    return url


def copy_to_clipboard(text):
    pyperclip.copy(text)
    print("Google Maps 링크가 클립보드에 복사되었습니다.")


def print_route(route, total_km):
    print("
추천 경로:")
    for idx, stop in enumerate(route, 1):
        p = stop.get("priority")
        p_text = f" [{p}]" if p else ""
        print(f"{idx}. {stop['name']} - {stop['address']}{p_text}")
    print(f"총 이동 거리: {total_km:.1f} km")


def main():
    if API_KEY == "YOUR_API_KEY":
        print("GOOGLE_MAPS_API_KEY 환경변수를 설정하거나 route_optimizer.py의 API 키를 교체하세요.")
        return

    start = get_start_location()
    if start is None:
        print("프로그램을 종료합니다.")
        return

    destinations = get_destinations()
    if not destinations:
        print("목적지가 없어 프로그램을 종료합니다.")
        return

    if len(destinations) >= 9:
        print("목적지 수가 많아지면 완전탐색 방식 특성상 계산 시간이 길어질 수 있습니다.")

    route, total_km = calculate_route(start, destinations)
    print_route(route, total_km)

    link = create_google_maps_link(route)
    print("
Google Maps 링크:")
    print(link)
    copy_to_clipboard(link)


if __name__ == "__main__":
    main()
