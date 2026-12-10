import argparse
import os
import sys
from dataclasses import replace
from datetime import date

from maps_client import MapsClient, MapsError, Stop, directions_links
from route_search import optimize_route, priority_groups


def choose_address(client, prompt):
    while True:
        address = input(prompt).strip()
        if address.lower() == "exit":
            return None
        if not address:
            print("주소를 입력하세요.")
            continue

        stop = client.geocode(address)
        if stop:
            print(f"확인된 주소: {stop.address} (Google Maps)")
            return stop

        print(f"'{address}' 주소를 찾을 수 없습니다.")
        suggestions = client.suggest(address)
        if not suggestions:
            continue
        print("추천 주소 (Google Maps)")
        for index, suggestion in enumerate(suggestions, 1):
            print(f"{index}. {suggestion.address}")
        choice = input("주소 번호를 선택하거나 Enter를 눌러 다시 검색하세요: ").strip()
        if choice in {str(i) for i in range(1, len(suggestions) + 1)}:
            stop = client.geocode(place_id=suggestions[int(choice) - 1].place_id)
            if stop:
                print(f"선택한 주소: {stop.address} (Google Maps)")
                return stop
            print("추천 주소를 확인할 수 없습니다. 주소를 다시 입력하세요.")


def read_count():
    while True:
        value = input("입력할 목적지 개수를 입력하세요 (0은 종료): ").strip()
        try:
            count = int(value)
        except ValueError:
            count = -1
        if count >= 0:
            return count
        print("0 이상의 정수를 입력하세요.")


def read_priority():
    while True:
        priority = input("우선순위 (first, last 또는 Enter): ").strip().lower()
        if priority in {"first", "last", ""}:
            return priority or None
        print("first, last 또는 Enter를 입력하세요.")


def read_destinations(client):
    destinations = []
    for i in range(read_count()):
        stop = choose_address(client, f"목적지 {i + 1} 주소 (입력 마침: exit): ")
        if stop is None:
            break
        destinations.append(replace(stop, priority=read_priority()))
    return destinations


def print_route(stops, route):
    method = "최적해" if route.exact else "근사해"
    print(f"\n추천 경로 ({method})")
    for index, stop in enumerate(stops, 1):
        priority = f" [{stop.priority}]" if stop.priority else ""
        print(f"{index}. {stop.address}{priority}")
    print(f"총 이동 거리: {route.meters / 1000:.2f} km")


def print_links(links):
    print("\nGoogle Maps 링크")
    for i, url in enumerate(links, 1):
        label = f"구간 {i}. " if len(links) > 1 else ""
        print(f"{label}{url}")
    try:
        import pyperclip
    except ImportError:
        return
    try:
        pyperclip.copy("\n".join(links))
    except (pyperclip.PyperclipException, OSError):
        print("클립보드를 사용할 수 없습니다. 출력된 링크를 복사하세요.")
    else:
        print("Google Maps 링크를 클립보드에 복사했습니다.")


def run_demo():
    stops = [
        Stop("출발지"), Stop("오전 배송지 A", priority="first"), Stop("일반 배송지 B"),
        Stop("오전 배송지 C", priority="first"), Stop("마감 배송지 D", priority="last"),
    ]
    distances = [
        [0, 2100, 4700, 1300, 3600],
        [2800, 0, 950, 1500, 2200],
        [4100, 1500, 0, 2600, 1800],
        [1700, 800, 3100, 0, 3900],
        [4400, 3300, 3200, 2800, 0],
    ]
    route = optimize_route(distances, priority_groups([stop.priority for stop in stops[1:]]))
    print("오프라인 데모 · 예시 거리 데이터")
    print_route([stops[i] for i in route.order], route)


def main():
    parser = argparse.ArgumentParser(description="Google Maps 도로 거리로 배송 경로를 최적화합니다.")
    parser.add_argument("--demo", action="store_true", help="API 키 없이 예시 배송 경로를 계산합니다.")
    args = parser.parse_args()
    if args.demo:
        run_demo()
        return 0

    api_key = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    if not api_key or api_key == "YOUR_API_KEY":
        print("GOOGLE_MAPS_API_KEY 환경변수를 설정하세요. 예시 실행은 --demo를 사용하세요.", file=sys.stderr)
        return 2

    client = MapsClient(api_key)
    try:
        start = choose_address(client, "출발지 주소 (종료: exit): ")
        if start is None:
            return 0
        destinations = read_destinations(client)
        if not destinations:
            print("입력된 목적지가 없습니다.")
            return 0

        groups = priority_groups([stop.priority for stop in destinations])
        stops = [start, *destinations]
        print("Google Maps 도로 거리를 조회하는 중입니다.")
        route = optimize_route(client.distance_matrix(stops, groups), groups)
        if route is None:
            print("모든 목적지를 방문할 수 있는 경로를 찾지 못했습니다. 도로 연결과 서비스 지역을 확인하세요.",
                  file=sys.stderr)
            return 1

        ordered = [stops[i] for i in route.order]
        print_route(ordered, route)
        print(f"Powered by Google, ©{date.today().year} Google")
        print_links(directions_links(ordered))
    except MapsError as error:
        print(error, file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\n입력을 종료합니다.")
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
