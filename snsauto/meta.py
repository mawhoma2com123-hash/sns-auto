"""인스타그램·스레드 API (메타 공식 API)."""
from __future__ import annotations

import time

import requests

from .common import env


class MetaError(RuntimeError):
    pass


def _check(resp: requests.Response) -> dict:
    try:
        data = resp.json()
    except ValueError:
        raise MetaError(f"HTTP {resp.status_code}: {resp.text[:300]}")
    if resp.status_code >= 400 or "error" in data:
        err = data.get("error", {})
        raise MetaError(f"{err.get('message', data)} (code {err.get('code')})")
    return data


class Instagram:
    """인스타그램 비즈니스 계정 발행 (Instagram Graph API)."""

    def __init__(self, cfg: dict):
        # 기본: 인스타그램 로그인 방식(페이스북 페이지 불필요). false면 페이스북 로그인 방식.
        host = "graph.instagram.com" if cfg["publish"].get("instagram_login", True) else "graph.facebook.com"
        self.base = f"https://{host}/{cfg['publish']['graph_api_version']}"
        self.user = env("IG_USER_ID")
        self.token = env("IG_ACCESS_TOKEN")

    def _post(self, path: str, **params) -> dict:
        params["access_token"] = self.token
        return _check(requests.post(f"{self.base}/{path}", data=params, timeout=60))

    def _get(self, path: str, **params) -> dict:
        params["access_token"] = self.token
        return _check(requests.get(f"{self.base}/{path}", params=params, timeout=60))

    def _wait(self, container_id: str, max_wait: int = 300) -> None:
        """업로드한 이미지/영상 처리가 끝날 때까지 기다려요."""
        waited = 0
        while waited < max_wait:
            status = self._get(container_id, fields="status_code").get("status_code")
            if status == "FINISHED":
                return
            if status in ("ERROR", "EXPIRED"):
                raise MetaError(f"인스타 처리 실패: {status}")
            time.sleep(5); waited += 5
        raise MetaError("인스타 처리 시간 초과")

    def publish_carousel(self, image_urls: list[str], caption: str) -> str:
        if not 2 <= len(image_urls) <= 10:
            raise MetaError(f"캐러셀은 2~10장이어야 해요 (지금 {len(image_urls)}장)")
        children = []
        for url in image_urls:
            item = self._post(f"{self.user}/media", image_url=url, is_carousel_item="true")
            children.append(item["id"])
        for c in children:
            self._wait(c)
        box = self._post(f"{self.user}/media", media_type="CAROUSEL",
                         children=",".join(children), caption=caption)
        self._wait(box["id"])
        return self._post(f"{self.user}/media_publish", creation_id=box["id"])["id"]

    def publish_reel(self, video_url: str, caption: str) -> str:
        box = self._post(f"{self.user}/media", media_type="REELS", video_url=video_url, caption=caption)
        self._wait(box["id"], max_wait=900)
        return self._post(f"{self.user}/media_publish", creation_id=box["id"])["id"]

    def insights(self, media_id: str) -> dict:
        """조회·공유·저장·팔로우. 게시물 종류마다 되는 지표가 달라서 하나씩 시도해요."""
        out = {}
        for metric in ("views", "shares", "saved", "follows"):
            try:
                data = self._get(f"{media_id}/insights", metric=metric)
                values = data["data"][0].get("values") or [{}]
                out[metric] = data["data"][0].get("total_value", {}).get("value", values[0].get("value", 0))
            except (MetaError, KeyError, IndexError):
                out[metric] = ""
        return out


class Threads:
    """스레드 글 발행 (Threads API)."""

    def __init__(self):
        self.base = "https://graph.threads.net/v1.0"
        self.token = env("THREADS_ACCESS_TOKEN")

    def publish_text(self, text: str) -> str:
        box = _check(requests.post(f"{self.base}/me/threads", timeout=60, data={
            "media_type": "TEXT", "text": text[:500], "access_token": self.token}))
        time.sleep(3)
        done = _check(requests.post(f"{self.base}/me/threads_publish", timeout=60, data={
            "creation_id": box["id"], "access_token": self.token}))
        return done["id"]
