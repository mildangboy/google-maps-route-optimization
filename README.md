# Google Maps Route Optimization

Google Maps API를 활용해 여러 목적지의 이동 순서를 추천하는 Python 기반 경로 최적화 프로그램입니다.

## 주요 기능
- Google Maps Geocoding API 기반 주소 검증
- Places Autocomplete 기반 유사 주소 추천
- `first` / `last` 우선순위 반영
- Brute Force 기반 경로 탐색
- Google Maps 링크 자동 생성 및 클립보드 복사

## 프로젝트 배경
물류 현장에서 동선을 수작업으로 정리하는 데 시간이 많이 들었고, 방문 우선순위가 있는 경우 단순 거리 기준만으로는 효율적인 경로를 정하기 어려웠습니다. 이를 개선하기 위해 주소 검증, 우선순위 반영, 링크 공유 기능을 포함한 경로 최적화 도구를 개발했습니다.

## 사용 기술
- Python
- Google Maps API
- Geocoding API
- Places Autocomplete API
- Directions API
- itertools.permutations
- pyperclip

## 실행 방법
### 1) 패키지 설치
```bash
pip install -r requirements.txt
```

### 2) 환경변수 설정
```bash
export GOOGLE_MAPS_API_KEY="YOUR_API_KEY"
```

Windows PowerShell:
```powershell
$env:GOOGLE_MAPS_API_KEY="YOUR_API_KEY"
```

### 3) 실행
```bash
python route_optimizer.py
```

## 입력 예시
- 출발지 입력
- 목적지 개수 입력
- 각 목적지 주소 입력
- 각 목적지의 우선순위 입력: `first`, `last`, 또는 Enter

## 파일 구성
- `route_optimizer.py`: 메인 실행 파일
- `requirements.txt`: 필요 패키지 목록
- `.gitignore`: Git 제외 파일 목록
- `.env.example`: 환경변수 예시

## 참고 사항
- 목적지 수가 많아질수록 Brute Force 특성상 계산 시간이 길어질 수 있습니다.
- 실제 API 사용량에 따라 과금이 발생할 수 있습니다.
- Geocoding, Directions, Places API 활성화 여부를 확인하세요.
