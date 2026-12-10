# Google Maps Route Optimization

Google Maps의 자동차 도로 거리를 이용해 여러 목적지의 방문 순서를 추천하는 Python CLI입니다. 출발지를 고정하고 `first` → 일반 → `last` 순서를 지킵니다. 마지막 방문지에서 경로를 마칩니다.

## 프로젝트 배경

물류 현장에서 동선을 수작업으로 정리하는 데 시간이 많이 들었고, 방문 우선순위가 있는 경우 단순 거리 기준만으로는 효율적인 경로를 정하기 어려웠습니다. 이를 개선하기 위해 주소 검증, 우선순위 반영, 링크 공유 기능을 포함한 경로 최적화 도구를 개발했습니다.

## 실행

Python 3.11 이상을 사용합니다. API 키나 패키지 설치 없이 예시 경로를 계산할 수 있습니다.

```bash
python3 route_optimizer.py --demo
```

실제 주소를 입력하려면 Google Cloud 프로젝트에서 결제를 설정하고 **Geocoding API**, **Places API (New)**, **Routes API**를 활성화하세요. 발급한 API 키는 환경변수로 설정하세요. `pyperclip`을 설치하면 링크를 클립보드에도 복사합니다.

```bash
python3 -m pip install -r requirements.txt
export GOOGLE_MAPS_API_KEY="YOUR_API_KEY"
python3 route_optimizer.py
```

Windows PowerShell에서는 다음 명령으로 키를 설정하고 실행합니다.

```powershell
$env:GOOGLE_MAPS_API_KEY="YOUR_API_KEY"
python route_optimizer.py
```

1. 출발지 주소와 목적지 개수를 입력합니다.
2. 목적지 주소를 입력합니다. 주소 검색 결과가 없으면 추천 목록에서 번호로 선택할 수 있습니다.
3. 우선순위로 `first`, `last`, 또는 Enter를 입력합니다. `exit`를 입력하면 그때까지 등록한 목적지로 계산합니다.
4. 추천 방문 순서, 총 이동 거리, Google Maps 링크가 표시됩니다. 긴 경로는 앞 구간의 도착 지점을 다음 구간의 출발 지점으로 이어 여러 링크로 나눕니다.

## 경로 계산

- 양방향 도로 거리를 각각 반영합니다. Routes API가 반환한 교통 상황과 무관한 기본 자동차 이동 거리의 합을 최소화합니다.
- 우선순위 그룹당 12곳까지는 Held–Karp 동적 계획법으로 거리 합이 최소인 순서를 구합니다. 그룹 경계에서 다음 그룹에 진입하는 거리도 반영합니다.
- 13곳 이상인 그룹은 빔 탐색으로 후보를 줄이고, 이후 그룹 안에서 방문 지점을 옮겨 거리를 개선합니다. 이 경우 결과를 근사해로 표시하며, 탐색 범위에 따라 도달 가능한 경로를 놓칠 수 있습니다.
- Routes API의 Compute Route Matrix로 필요한 그룹 간 및 그룹 내 구간을 묶어서 조회합니다. 과금 단위는 출발지·목적지 조합 1개입니다. Google의 기본 한도는 분당 3,000개이므로 많은 목적지를 입력할 때는 프로젝트의 할당량을 확인하세요. [Routes API 사용량 및 과금](https://developers.google.com/maps/documentation/routes/usage-and-billing)

## 지원 지역과 테스트

Google의 공식 지원 표에서 대한민국의 자동차 길찾기는 지원 표시가 없습니다. 실제 도로 경로를 확인할 때는 자동차 길찾기를 지원하는 지역의 주소를 사용하세요. [Google Maps Platform 지역별 지원](https://developers.google.com/maps/coverage)

경로 계산과 API 응답 처리를 외부 요청 없이 테스트할 수 있습니다.

```bash
python3 -m unittest discover -s tests -v
```
