# threads-multipost

[English](README.md)

언어마다 Threads 계정을 따로 운영하는 홍보 계정을 위한 Claude Code·Codex 플러그인입니다. 예를 들어 한국어, 번체 중국어, 일본어, 영어 계정 4개가 있다면, 글을 한 번 쓰면 한 번 실행으로 계정마다 현지화한 글을 하나씩 올립니다(계정 4개, 글 4개). 어시스턴트가 계정마다 언어, 앱 이름, 통화, 현지 날짜를 맞춘 글을 만들고 미리보기 페이지를 보여 준 뒤, 채팅에서 승인해야만 올립니다.

**Meta와 관계없는 비공식 도구이며, 공식 Threads API를 씁니다.** (Unofficial, not affiliated with Meta; uses the official Threads API.)

![동작 방식: 한 번 쓰고 미리보기와 승인을 거쳐 언어별 계정마다 글 하나](assets/how-it-works-ko.png)

## 하는 일

- 같은 제품이나 브랜드를 홍보하는 언어별 계정 묶음용입니다. 원문 계정 언어로 쓴 원문 하나와, 대상 계정마다 번역·현지화한 글 하나. 한 번 실행에 계정마다 글은 하나씩만 올라갑니다.
- 내 컴퓨터에서 열리는 미리보기 페이지: 왼쪽에 올릴 글, 오른쪽에 뜻과 현지화 내용, 글마다 답글은 접어서 표시.
- 그 미리보기를 채팅에서 명시적으로 승인한 뒤에만 게시. 승인 뒤 고치면 새 미리보기와 새 승인이 필요합니다.
- 내 규칙 파일에 적은 앱에 한해 App Store·Google Play 링크 답글(선택).
- 안전장치: 같은 계정에 두 번 올리지 않음, 동시 실행 잠금, 토큰은 내 컴퓨터에만 저장하고 출력에서는 가림.

## 시작 전에: 계정은 천천히 만드세요

**하루에 Threads(또는 Instagram) 계정을 여러 개 만들지 마세요.** Meta의 스팸 정책은 계정을 "수동이든 자동이든 매우 높은 빈도로" 만드는 것을 다루며, 빈도가 낮더라도 다른 스팸 신호가 있으면 계정을 제한할 수 있다고 합니다 [1]. 정확한 개수는 공개하지 않으니, 언어별 계정은 며칠에 나눠 만들고 연결하기 전에 한동안 평소처럼 써 주세요.

같은 정책은 반복되는 콘텐츠도 스팸 신호로 봅니다 [1]. 그래서 계정마다 같은 글을 복사하지 않고 현지화한 글을 따로 올립니다.

## 필요한 것

- macOS 또는 Linux
- Python 3.10 이상 권장(표준 라이브러리만 사용). 3.8과 3.9도 동작하지만 보안 수정이 끝난 버전이라 `doctor`가 `[note]` 줄로 알려 줍니다.
- [`cloudflared`](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/): 내 컴퓨터의 사진·동영상 파일을 올릴 때 필요
- Claude Code 또는 Codex
- **내 Meta 개발자 앱**(Threads API 이용 사례). 사용자마다 자기 앱을 만듭니다. 공용 앱이나 서버는 없습니다.

## 설치

### Claude Code

Claude Code 세션에서:

```
/plugin marketplace add aslla77/threads-multipost
/plugin install threads-multipost@threads-multipost
```

셸에서:

```
claude plugin marketplace add aslla77/threads-multipost
claude plugin install threads-multipost@threads-multipost
```

### Codex

```
codex plugin marketplace add aslla77/threads-multipost
codex plugin add threads-multipost@threads-multipost
```

마켓플레이스를 추가한 뒤 Codex CLI의 `/plugins`에서 설치해도 됩니다. 설치 뒤에는 새 세션을 시작하세요.

## 처음 설정

어시스턴트에게 threads-multipost 설정을 부탁하면 아래 순서로 같이 진행합니다.

1. `doctor`가 Python, `cloudflared`, 설정 폴더, 계정을 점검하고 할 일마다 `[fix]` 줄을 보여 줍니다.
2. `guide`가 설정 안내 페이지를 엽니다(영어, 한국어, 번체 중국어, 일본어). Meta 앱 만들기, "Access the Threads API" 이용 사례 선택, 권한 `threads_basic`·`threads_content_publish`·`threads_manage_replies` 추가, 내 Threads 계정을 테스터로 초대하고 Threads 앱에서 수락, 토큰 생성 순서입니다. Chrome을 쓸 수 있는 Claude Code에서는 어시스턴트가 Meta 화면을 같이 보며 안내할 수도 있습니다.
3. `connect`가 내 컴퓨터(127.0.0.1)에서만 열리는 페이지를 엽니다. 앱 ID와 토큰을 붙여 넣고 계정의 언어, 나라, 시간대를 정합니다. 토큰은 채팅에 붙여 넣지 마세요. 브라우저가 토큰을 비밀번호로 저장할지 물으면 거절하세요.
4. `doctor`를 다시 실행해 `[fix]` 줄이 없어질 때까지 고칩니다. 그다음 기본으로 올릴 계정을 정합니다.

**계정마다 토큰을 만들기 전에 Chrome의 Threads 로그인을 그 계정으로 바꾸세요.** 토큰은 Chrome에 로그인된 계정 것으로 만들어집니다.

CLI는 설치된 플러그인 안의 `skills/threads-multipost/scripts/threads_multipost.py`이고, 어시스턴트가 대신 실행합니다. 설정은 `~/.config/threads-multipost/`(환경변수 `THREADS_MULTIPOST_HOME`이 있으면 그 폴더)에 있습니다. `accounts.json`(토큰, 권한 600), `rules.md`(내 글쓰기 규칙과 앱 표), 초안이 여기에 저장됩니다.

## 사용 예

> **나:** 이거 내 Threads 계정들에 올려 줘. "오늘 처음으로 10km를 완주했어요. 다음 목표는 봄 하프 마라톤입니다."
>
> **어시스턴트:** 원문 계정용 원문과 기본 대상 계정별 현지화 글로 초안을 만들고, 점검을 돌리고, 미리보기를 열고, 올릴 계정을 알려 줍니다.
>
> **나:** 올려.
>
> **어시스턴트:** 모든 계정에 올리고 계정별 게시 주소를 알려 줍니다.

![미리보기 페이지: 계정마다 올라갈 글과 해석](assets/preview-ko.png)

미리보기 뒤에 고쳐 달라고 하면 새 미리보기를 만들고 다시 승인을 받습니다.

`post --confirm`과 `reply`는 자동 허용 명령에 넣지 마세요. 게시 전 권한 확인 창이 두 번째 확인으로 남아야 합니다.

## 미디어와 Cloudflare Quick Tunnel

Threads API는 공개 주소에서 미디어를 가져갑니다. 내 컴퓨터의 파일(초안의 `media.path`)을 올릴 때는 게시하는 동안만 Cloudflare Quick Tunnel을 열어 그 초안의 파일만 내보내고, 끝나면 닫습니다.

Cloudflare 문서에 따르면 "Quick Tunnels are for testing and development."(Quick Tunnel은 테스트와 개발용)이고 가동 시간을 보장하지 않습니다. 운영 용도에는 정식 Cloudflare Tunnel을 권하는데, 쓰려면 Cloudflare에 내 도메인이 있어야 합니다. 미디어를 이미 공개 `https://` 주소(정식 터널, 내 서버, 저장소)에 두었다면 그 주소를 `media.url`에 넣으세요. 이 경우 터널을 열지 않습니다.

승인은 초안 글, 내 컴퓨터 미디어 파일의 내용(파일이 바뀌면 새 미리보기가 필요합니다), 별칭에 연결된 계정까지 묶습니다. `media.url` 주소가 내보내는 내용은 확인할 수 없습니다. 내가 관리하는 주소만 쓰고, 승인한 뒤 게시가 끝날 때까지 그 내용을 바꾸지 마세요.

## 테스트 실행

```
PYTHONPATH=skills/threads-multipost/scripts python3 -W error -m unittest discover -s tests -p 'test_*.py'
```

## 라이선스

MIT. [LICENSE](LICENSE)를 보세요.

## References

- [1] Meta 투명성 센터, 스팸 정책: https://transparency.meta.com/policies/community-standards/spam/

- Threads API: https://developers.facebook.com/docs/threads
- Cloudflare Quick Tunnels: https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/
- Cloudflare Tunnel(원격 관리형): https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/get-started/create-remote-tunnel/
- Claude Code 플러그인 마켓플레이스: https://code.claude.com/docs/en/plugin-marketplaces
- Codex 플러그인: https://developers.openai.com/codex/plugins/build/
