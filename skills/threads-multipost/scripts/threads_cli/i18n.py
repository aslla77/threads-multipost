from typing import Optional

LANGS = ("en", "ko", "zh-Hant", "ja")

_T = {
    "lang_name": {"en": "English", "ko": "한국어", "zh-Hant": "繁體中文", "ja": "日本語"},
    "page_title": {"en": "Threads multipost", "ko": "Threads 멀티포스트", "zh-Hant": "Threads 多帳號發文", "ja": "Threads マルチポスト"},
    "c_title": {"en": "Save a Threads token", "ko": "Threads 토큰 저장", "zh-Hant": "儲存 Threads 權杖", "ja": "Threads トークンを保存"},
    "c_local": {"en": "This page runs only on your computer (127.0.0.1). Values are saved only to {path}.",
                "ko": "이 페이지는 내 컴퓨터(127.0.0.1)에서만 열립니다. 입력값은 {path}에만 저장됩니다.",
                "zh-Hant": "此頁面只會在你的電腦（127.0.0.1）上執行。輸入內容只會儲存在 {path}。",
                "ja": "このページはこのパソコン（127.0.0.1）でのみ動作します。入力内容は {path} にのみ保存されます。"},
    "c_alias": {"en": "Alias (e.g. kr, zh, jp, en)", "ko": "별칭 (예: kr, zh, jp, en)", "zh-Hant": "別名（例如 kr、zh、jp、en）", "ja": "別名（例：kr、zh、jp、en）"},
    "c_app_id": {"en": "Threads app ID", "ko": "Threads 앱 ID", "zh-Hant": "Threads 應用程式 ID", "ja": "Threads アプリ ID"},
    "c_app_id_where": {"en": "Find it: App settings → Basic → Threads app ID",
                       "ko": "찾는 곳: 앱 설정 → 기본 → Threads 앱 ID",
                       "zh-Hant": "位置：應用程式設定 → 基本 → Threads 應用程式 ID",
                       "ja": "確認場所：アプリの設定 → ベーシック → Threads アプリID"},
    "c_token": {"en": "Access token (copy from the token generator)", "ko": "액세스 토큰 (토큰 생성기에서 복사)",
                "zh-Hant": "存取權杖（從權杖產生器複製）", "ja": "アクセストークン（トークンジェネレーターからコピー）"},
    "c_secret": {"en": "Threads app secret (optional, only for a short-lived token; used once, not saved)",
                 "ko": "Threads 앱 시크릿 (선택, 단기 토큰일 때만. 한 번 쓰고 저장하지 않음)",
                 "zh-Hant": "Threads 應用程式密鑰（選填，僅限短期權杖；只使用一次，不會儲存）",
                 "ja": "Threads アプリシークレット（任意、短期トークンの場合のみ。一度だけ使い、保存しません）"},
    "c_profile": {"en": "Profile (optional, fill all three or none)", "ko": "프로필 (선택: 세 칸을 모두 채우거나 모두 비우세요)",
                  "zh-Hant": "個人資料（選填，三項全部填寫或全部留空）", "ja": "プロフィール（任意：3項目すべて入力するか、すべて空欄にしてください）"},
    "c_lang": {"en": "Language", "ko": "언어", "zh-Hant": "語言", "ja": "言語"},
    "c_lang_other": {"en": "Other language code", "ko": "다른 언어 코드", "zh-Hant": "其他語言代碼", "ja": "その他の言語コード"},
    "c_country": {"en": "Country (2 letters, e.g. KR)", "ko": "국가 (영문 두 글자, 예: KR)", "zh-Hant": "國家或地區（2 個英文字母，例如 TW）", "ja": "国（英字2文字、例：JP）"},
    "c_tz": {"en": "Time zone (e.g. Asia/Seoul)", "ko": "시간대 (예: Asia/Seoul)", "zh-Hant": "時區（例如 Asia/Taipei）", "ja": "タイムゾーン（例：Asia/Tokyo）"},
    "c_source": {"en": "This is my original (source) account", "ko": "원문 계정 (번역 기준)", "zh-Hant": "這是我撰寫原文的帳號", "ja": "原文を投稿するアカウントです"},
    "c_lang_other_opt": {"en": "Other", "ko": "기타", "zh-Hant": "其他", "ja": "その他"},
    "c_save": {"en": "Save", "ko": "저장", "zh-Hant": "儲存", "ja": "保存"},
    "c_failed": {"en": "Failed: {msg}", "ko": "실패: {msg}", "zh-Hant": "失敗：{msg}", "ja": "失敗しました：{msg}"},
    "c_saved": {"en": "Saved @{handle}.", "ko": "@{handle} 계정을 저장했습니다.", "zh-Hant": "已儲存 @{handle}。", "ja": "@{handle} を保存しました。"},
    "c_next": {"en": "Next", "ko": "다음 할 일", "zh-Hant": "下一步", "ja": "次のステップ"},
    "c_next_add": {"en": "Add another account", "ko": "다른 계정 추가", "zh-Hant": "再新增一個帳號", "ja": "別のアカウントを追加"},
    "c_next_doctor": {"en": "Run doctor", "ko": "doctor 실행", "zh-Hant": "執行 doctor", "ja": "doctor を実行"},
    "p_title": {"en": 'Post preview', "ko": '게시 미리보기', "zh-Hant": '發文預覽', "ja": '投稿プレビュー'},
    "p_sub_one": {"en": '{n} account · posts all at once after approval · replies are posted separately under each post', "ko": '{n}개 계정 · 승인하면 한 번에 게시 · 답글은 원글 아래에 따로 달림', "zh-Hant": '{n} 個帳號 · 核准後一次發佈 · 回覆會另外發在各貼文下方', "ja": '{n}アカウント · 承認すると一括投稿 · 返信は各投稿の下に個別に投稿されます'},
    "p_sub_other": {"en": '{n} accounts · posts all at once after approval · replies are posted separately under each post', "ko": '{n}개 계정 · 승인하면 한 번에 게시 · 답글은 원글 아래에 따로 달림', "zh-Hant": '{n} 個帳號 · 核准後一次發佈 · 回覆會另外發在各貼文下方', "ja": '{n}アカウント · 承認すると一括投稿 · 返信は各投稿の下に個別に投稿されます'},
    "p_posting_to": {"en": 'Posting to:', "ko": '게시할 계정:', "zh-Hant": '發佈到：', "ja": '投稿先：'},
    "p_count_one": {"en": '{n} account', "ko": '{n}개 계정', "zh-Hant": '{n} 個帳號', "ja": '{n}アカウント'},
    "p_count_other": {"en": '{n} accounts', "ko": '{n}개 계정', "zh-Hant": '{n} 個帳號', "ja": '{n}アカウント'},
    "p_blocked_one": {"en": 'Cannot post: {n} error', "ko": '게시 불가: 오류 {n}개', "zh-Hant": '無法發佈：{n} 個錯誤', "ja": '投稿できません：エラー{n}件'},
    "p_blocked_other": {"en": 'Cannot post: {n} errors', "ko": '게시 불가: 오류 {n}개', "zh-Hant": '無法發佈：{n} 個錯誤', "ja": '投稿できません：エラー{n}件'},
    "p_col_post": {"en": 'Will be posted', "ko": '올릴 글', "zh-Hant": '要發佈的貼文', "ja": '投稿する内容'},
    "p_col_tr": {"en": 'Translation / localization', "ko": '번역·현지화', "zh-Hant": '翻譯／在地化', "ja": '翻訳・ローカライズ'},
    "p_gloss": {"en": 'Meaning', "ko": '해석', "zh-Hant": '釋義', "ja": '意味'},
    "p_localize": {"en": 'Localization', "ko": '현지화', "zh-Hant": '在地化', "ja": 'ローカライズ'},
    "p_none": {"en": 'None', "ko": '없음', "zh-Hant": '無', "ja": 'なし'},
    "p_original": {"en": 'Original', "ko": '원문', "zh-Hant": '原文', "ja": '原文'},
    "p_original_note": {"en": "This is the original text in the author's language.", "ko": '작성자 언어로 쓴 원문입니다.', "zh-Hant": '這是以作者語言撰寫的原文。', "ja": '作成者の言語の原文です。'},
    "p_replies_one": {"en": '{n} reply', "ko": '답글 {n}개', "zh-Hant": '{n} 則回覆', "ja": '返信{n}件'},
    "p_replies_other": {"en": '{n} replies', "ko": '답글 {n}개', "zh-Hant": '{n} 則回覆', "ja": '返信{n}件'},
    "p_quota_one": {"en": '{left} left · token expires in {days} day', "ko": '한도 남음 {left} · 토큰 {days}일', "zh-Hant": '剩餘額度 {left} · 權杖剩 {days} 天', "ja": '残り {left} · トークン残り{days}日'},
    "p_quota_other": {"en": '{left} left · token expires in {days} days', "ko": '한도 남음 {left} · 토큰 {days}일', "zh-Hant": '剩餘額度 {left} · 權杖剩 {days} 天', "ja": '残り {left} · トークン残り{days}日'},
    "p_media_video": {"en": 'Video', "ko": '영상', "zh-Hant": '影片', "ja": '動画'},
    "p_media_image": {"en": 'Image', "ko": '이미지', "zh-Hant": '圖片', "ja": '画像'},
    "p_media_other": {"en": 'Media', "ko": '미디어', "zh-Hant": '媒體', "ja": 'メディア'},
    "p_ai": {"en": 'AI-generated label', "ko": 'AI 생성 표시', "zh-Hant": 'AI 生成標示', "ja": 'AI生成ラベル'},
    "g_title": {"en": 'Threads setup guide', "ko": 'Threads 설정 안내', "zh-Hant": 'Threads 設定指南', "ja": 'Threads セットアップガイド'},
    "g_intro": {"en": 'Do steps 1–4 once. For each account, do steps 5–10. Menu names are shown in English because the Meta dashboard language differs by user.', "ko": '1~4단계는 한 번만, 5~10단계는 계정마다 따라 하세요. Meta 대시보드 언어는 사용자마다 달라서 메뉴 이름은 영어 원문을 함께 적었습니다.', "zh-Hant": '步驟 1–4 只需做一次，步驟 5–10 每個帳號各做一次。Meta 後台的語言因人而異，因此選單名稱一併附上英文原文。', "ja": '手順1〜4は最初に1回だけ、手順5〜10はアカウントごとに行ってください。Meta ダッシュボードの表示言語は人によって異なるため、メニュー名は英語の原文も併記しています。'},
    "g_s1": {"en": 'Create a Meta developer account at {link} and sign in.', "ko": '{link}에서 Meta 개발자 계정을 만들고 로그인합니다.', "zh-Hant": '前往 {link} 建立 Meta 開發人員帳號並登入。', "ja": '{link} で Meta 開発者アカウントを作成し、ログインします。'},
    "g_s2": {"en": 'Create an app (My Apps → Create app).', "ko": '앱을 만듭니다 (내 앱 → 앱 만들기, My Apps → Create app).', "zh-Hant": '建立應用程式（我的應用程式 → 建立應用程式，My Apps → Create app）。', "ja": 'アプリを作成します（マイアプリ → アプリを作成、My Apps → Create app）。'},
    "g_s3": {"en": 'Choose the use case "Access the Threads API".', "ko": '이용 사례(use case)에서 "Threads API 액세스"(Access the Threads API)를 선택합니다.', "zh-Hant": '在使用案例（use case）中選擇「Access the Threads API」。', "ja": 'ユースケース（use case）で「Access the Threads API」を選択します。'},
    "g_s4": {"en": 'Add these permissions:', "ko": '다음 권한을 추가합니다:', "zh-Hant": '新增下列權限：', "ja": '次の権限を追加します。'},
    "g_s5": {"en": 'Invite the account as a tester: App roles → Add People → Threads Tester.', "ko": '계정을 테스터로 초대합니다: 앱 역할 → 사람 추가 → Threads 테스터 (App roles → Add People → Threads Tester).', "zh-Hant": '將該帳號邀請為測試人員：應用程式角色 → 新增人員 → Threads 測試人員（App roles → Add People → Threads Tester）。', "ja": 'アカウントをテスターとして招待します：アプリの役割 → 人を追加 → Threads テスター（App roles → Add People → Threads Tester）。'},
    "g_s6": {"en": 'Accept the invite on your phone: Threads app → Settings → Account → Website permissions → Invites.', "ko": '폰에서 초대를 수락합니다: Threads 앱 → 설정 → 계정 → 웹사이트 권한 → 초대 (Settings → Account → Website permissions → Invites).', "zh-Hant": '在手機上接受邀請：Threads App → 設定 → 帳號 → 網站權限 → 邀請（Settings → Account → Website permissions → Invites）。', "ja": 'スマホで招待を承認します：Threads アプリ → 設定 → アカウント → ウェブサイトの権限 → 招待（Settings → Account → Website permissions → Invites）。'},
    "g_s7_warn": {"en": 'Before generating each token, switch the Threads login in Chrome to that account. The token is created for the account logged in to Chrome; if it differs from the account you mean, error 1349245 appears.', "ko": '토큰을 만들 때마다 먼저 Chrome의 Threads 로그인을 그 계정으로 바꾸세요. 토큰은 Chrome에 로그인된 Threads 계정용으로 만들어지며, 의도한 계정과 다르면 오류 1349245가 납니다.', "zh-Hant": '請先在 Chrome 把 Threads 切換成以該帳號登入。權杖會發給 Chrome 目前登入的 Threads 帳號；若與你要的帳號不同，就會出現錯誤 1349245。', "ja": 'トークンを生成する前に毎回、Chrome の Threads ログインをそのアカウントに切り替えてください。トークンは Chrome にログインしているアカウント用に作られ、目的のアカウントと異なるとエラー 1349245 が出ます。'},
    "g_s8": {"en": 'Generate the token: Use cases → Customize → Settings → User Token Generator → Generate access token.', "ko": '토큰을 만듭니다: 이용 사례 → 맞춤 설정 → 설정 탭 → 사용자 토큰 생성기 → 액세스 토큰 생성하기 (Use cases → Customize → Settings → User Token Generator → Generate access token).', "zh-Hant": '產生權杖：使用案例 → 自訂 → 設定 → 使用者權杖產生器 → 產生存取權杖（Use cases → Customize → Settings → User Token Generator → Generate access token）。', "ja": 'トークンを生成します：ユースケース → カスタマイズ → 設定 → ユーザートークンジェネレーター → アクセストークンを生成（Use cases → Customize → Settings → User Token Generator → Generate access token）。'},
    "g_s9": {"en": 'Run this to open the local connect page, then enter the App ID, token and account details:', "ko": '다음 명령으로 로컬 connect 페이지를 열고 앱 ID, 토큰, 계정 정보를 입력해 저장합니다:', "zh-Hant": '執行以下指令開啟本機的 connect 頁面，輸入應用程式編號、權杖與帳號資訊後儲存：', "ja": '次のコマンドでローカルの connect ページを開き、アプリID・トークン・アカウント情報を入力して保存します：'},
    "g_s10": {"en": 'Run this to check everything:', "ko": '다음 명령으로 전체 상태를 확인합니다:', "zh-Hant": '執行以下指令，用 doctor 檢查整體狀態：', "ja": '次のコマンドで全体の状態を確認します：'},
    "g_more_title": {"en": 'Adding another account', "ko": '계정 추가', "zh-Hant": '新增其他帳號', "ja": 'アカウントを追加する'},
    "g_more": {"en": 'Repeat from the tester invite (step 5) for each additional account. Do not forget to switch the Chrome login again (step 7). Create new Threads accounts over several days, not many in one day: Meta may restrict accounts created at very high frequency.', "ko": '계정을 더 추가하려면 테스터 초대(5단계)부터 반복합니다. 7단계의 Chrome 로그인 전환을 잊지 마세요. 새 Threads 계정은 하루에 여러 개 만들지 말고 며칠에 나눠 만드세요. Meta는 매우 높은 빈도로 만든 계정을 제한할 수 있습니다.', "zh-Hant": '要再新增帳號，請從邀請測試人員（步驟 5）開始重複，別忘了再次切換 Chrome 的登入帳號（步驟 7）。新的 Threads 帳號請分幾天建立，不要在一天內建立很多個；Meta 可能會限制以極高頻率建立的帳號。', "ja": 'アカウントを追加するには、テスター招待（手順5）から繰り返します。手順7の Chrome ログインの切り替えも忘れずに行ってください。新しい Threads アカウントは1日にまとめて作らず、数日に分けて作ってください。Meta は非常に高い頻度で作成されたアカウントを制限することがあります。'},
    "g_remind_title": {"en": 'Keep in mind', "ko": '꼭 기억하세요', "zh-Hant": '請注意', "ja": '注意事項'},
    "g_remind1": {"en": 'Enter passwords, complete human verification, accept terms and press final confirm buttons yourself.', "ko": '비밀번호 입력, 사람 확인(캡차), 약관 동의, 최종 확인 버튼은 직접 하세요.', "zh-Hant": '輸入密碼、真人驗證、同意條款與最後的確認按鈕，都請你自己操作。', "ja": 'パスワードの入力、CAPTCHA などの確認、利用規約への同意、最後の確認ボタンはご自身で行ってください。'},
    "g_remind2": {"en": 'Never paste the token into a chat. Paste it only into the local connect page.', "ko": '토큰을 채팅에 붙여 넣지 마세요. 로컬 connect 페이지에만 붙여 넣으세요.', "zh-Hant": '請勿把權杖貼到聊天對話中，只貼在本機的 connect 頁面。', "ja": 'トークンをチャットに貼り付けないでください。ローカルの connect ページにのみ貼り付けてください。'},
}

_PREFIX = {"ko": "ko", "ja": "ja", "zh": "zh-Hant", "en": "en"}


def t(key: str, lang: str, **kw) -> str:
    entry = _T[key]
    text = entry.get(lang) or entry["en"]
    return text.format(**kw) if kw else text


def tn(key: str, lang: str, count, **kw) -> str:
    return t("%s_%s" % (key, "one" if count == 1 else "other"), lang, **kw)


def page_lang(data: dict) -> str:
    ui = data.get("ui_lang")
    if ui in LANGS:
        return ui
    for acct in (data.get("accounts") or {}).values():
        if acct.get("source"):
            prefix = str(acct.get("lang") or "").split("-")[0].lower()
            return _PREFIX.get(prefix, "en")
    return "en"
