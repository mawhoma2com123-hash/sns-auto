"""Upload-Post 로 인스타그램·스레드 발행 (페이스북 계정·메타 개발자 앱 필요 없음).

Upload-Post 대시보드에서 인스타·스레드를 '인스타 로그인'으로 연결해두면,
API 키 하나로 두 곳에 동시에 올리고 성과도 가져올 수 있어요.
문서: https://docs.upload-post.com
"""
from __future__ import annotations

import requests

from .common import env

BASE = "https://api.upload-post.com/api"


class UploadPostError(RuntimeError):
    pass


class UploadPost:
    def __init__(self):
        self.key = env("UPLOADPOST_API_KEY")
        self.user = env("UPLOADPOST_USER")  # 대시보드에서 만든 프로필 이름

    def _headers(self):
        return {"Authorization": f"Apikey {self.key}"}

    def _post(self, path: str, fields: list[tuple[str, str]], timeout: int = 180) -> dict:
        resp = requests.post(f"{BASE}/{path}", headers=self._headers(), data=fields, timeout=timeout)
        try:
            data = resp.json()
        except ValueError:
            raise UploadPostError(f"HTTP {resp.status_code}: {resp.text[:300]}")
        if resp.status_code >= 400 or data.get("success") is False:
            raise UploadPostError(f"{data.get('error') or data.get('message') or data} (HTTP {resp.status_code})")
        return data

    @staticmethod
    def _ids(data: dict) -> dict:
        """응답에서 플랫폼별 게시물 ID와 추적용 request_id 를 꺼내요."""
        out = {"request_id": data.get("request_id", "")}
        results = data.get("results") or {}
        for platform in ("instagram", "threads"):
            r = results.get(platform) or {}
            out[platform] = str(r.get("post_id") or r.get("id") or "")
            if r and r.get("success") is False:
                out[f"{platform}_error"] = str(r.get("error") or r)
        return out

    def carousel(self, image_urls: list[str], caption: str, threads_text: str,
                 platforms: list[str]) -> dict:
        """카드뉴스: 인스타 캐러셀 + 스레드(같은 이미지 + 스레드용 글)."""
        fields = [("user", self.user)] + [("platform[]", p) for p in platforms]
        fields += [("photos[]", u) for u in image_urls]
        fields += [("title", caption), ("instagram_title", caption),
                   ("threads_title", (threads_text or caption)[:500])]
        return self._ids(self._post("upload_photos", fields))

    def carousel_files(self, files, caption: str, threads_text: str, platforms: list[str],
                       threads_topic: str = "", text_first: bool = False) -> dict:
        """카드뉴스를 파일로 직접 올려요 (저장소를 비공개로 둬도 됨).
        text_first=True 면 스레드에선 글만 있는 첫 게시물 + 이어지는 게시물에 카드 (업로드 1번)."""
        fields = [("user", self.user)] + [("platform[]", p) for p in platforms]
        fields += [("title", caption), ("instagram_title", caption),
                   ("threads_title", (threads_text or caption)[:500])]
        if "threads" in platforms:
            if text_first:
                fields.append(("threads_thread_media_layout", f"0,{len(files)}"))
            if threads_topic:
                fields.append(("threads_topic_tag", threads_topic.replace(".", "").replace("&", "")[:50]))
        handles = [open(f, "rb") for f in files]
        try:
            multipart = [("photos[]", (f.name, h, "image/jpeg")) for f, h in zip(files, handles)]
            resp = requests.post(f"{BASE}/upload_photos", headers=self._headers(), data=fields,
                                 files=multipart, timeout=600)
        finally:
            for h in handles:
                h.close()
        try:
            data = resp.json()
        except ValueError:
            raise UploadPostError(f"HTTP {resp.status_code}: {resp.text[:300]}")
        if resp.status_code >= 400 or data.get("success") is False:
            raise UploadPostError(f"{data.get('error') or data.get('message') or data} (HTTP {resp.status_code})")
        return self._ids(data)

    def _get(self, path: str, params: dict | None = None) -> dict:
        resp = requests.get(f"{BASE}/{path}", headers=self._headers(), params=params or {}, timeout=90)
        data = resp.json() if resp.content else {}
        if resp.status_code >= 400 or (isinstance(data, dict) and data.get("success") is False):
            raise UploadPostError(f"{str(data)[:300]} (HTTP {resp.status_code})")
        return data

    def check(self) -> str:
        """키·프로필 확인 (업로드 안 함)."""
        data = self._get("uploadposts/users")
        names = [str(p.get("username")) for p in (data.get("profiles") or [])]
        ok = self.user in names
        return f"키 정상 · 프로필 {names} · 설정한 프로필 '{self.user}' {'있음' if ok else '없음!'}"

    def post_analytics(self, request_id: str) -> dict:
        """게시물별 성과 + 플랫폼 게시물 ID·주소."""
        return self._get(f"uploadposts/post-analytics/{request_id}")

    def comments(self, platform: str, post_id: str) -> list[dict]:
        data = self._get("uploadposts/comments", {"platform": platform, "user": self.user, "post_id": post_id})
        return data.get("comments") or []

    def profile_analytics(self, platforms: list[str]) -> dict:
        """계정 전체: 팔로워·도달·조회 등."""
        return self._get(f"analytics/{self.user}", {"platforms": ",".join(platforms)})

    def reel(self, video_url: str, caption: str, threads_text: str, platforms: list[str]) -> dict:
        fields = [("user", self.user)] + [("platform[]", p) for p in platforms]
        fields += [("video", video_url), ("title", caption), ("media_type", "REELS"),
                   ("threads_title", (threads_text or caption)[:500])]
        return self._ids(self._post("upload", fields, timeout=600))

    def text(self, text: str) -> dict:
        fields = [("user", self.user), ("platform[]", "threads"), ("title", text)]
        return self._ids(self._post("upload_text", fields))

    def insights(self, request_id: str) -> dict:
        """게시물 성과 (조회·공유·저장·팔로우). 인스타 수치를 우선 사용."""
        resp = requests.get(f"{BASE}/uploadposts/post-analytics/{request_id}",
                            headers=self._headers(), timeout=60)
        data = resp.json() if resp.content else {}
        if resp.status_code >= 400:
            raise UploadPostError(str(data)[:300])

        def find(obj, platform):
            if isinstance(obj, dict):
                if platform in obj and isinstance(obj[platform], dict):
                    return obj[platform]
                for v in obj.values():
                    hit = find(v, platform)
                    if hit:
                        return hit
            return None

        def pick(d, *names):
            stack = [d]
            while stack:
                cur = stack.pop()
                if isinstance(cur, dict):
                    for n in names:
                        if isinstance(cur.get(n), (int, float)):
                            return cur[n]
                    stack.extend(v for v in cur.values() if isinstance(v, dict))
            return ""

        src = find(data, "instagram") or find(data, "threads") or data
        return {
            "views": pick(src, "views", "impressions", "reach"),
            "shares": pick(src, "shares", "reposts"),
            "saved": pick(src, "saves", "saved"),
            "follows": pick(src, "follows", "followers_gained"),
        }
