"""Zernio v2 transport, account listing, upload and post status."""

from __future__ import annotations

import http.client as http
import json
import re
import uuid
from dataclasses import dataclass
from urllib.parse import urlencode, urlsplit

from minecraft_studio.core.errors import StudioError
from minecraft_studio.settings import VERSION

DASHBOARD = "https://zernio.com/dashboard"


KEYS = DASHBOARD + "/api-keys"


TOGGLES = {
    "allowComment": ("allow_comment", "Comments"),
    "allowDuet": ("allow_duet", "Duet"),
    "allowStitch": ("allow_stitch", "Stitch"),
}


UNKNOWN = "The post has no confirmed result. Use Check status before trying anything else. It may still go live."


BAD_REPLY = (
    "The publishing service returned an incomplete response. Check the dashboard."
)


MAX_REPLY = 8_000_000


class Refused(StudioError):
    """An explicit rejection before a post could be accepted."""


class Stopped(StudioError):
    pass


def checkpoint(stop):
    if stop.is_set():
        raise Stopped(
            "Stopped. No further parts will be sent. A submitted post can still go live. Use Check status for any pending part."
        )


def safe_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,160}", value):
        raise StudioError(BAD_REPLY)
    return value


def secure_url(url):
    if not isinstance(url, str):
        raise StudioError(BAD_REPLY)
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username is not None
        or u.fragment
        or u.port not in (None, 443)
    ):
        raise StudioError("Zernio did not provide a valid HTTPS upload location.")
    return u


def api_error(code, payload):
    # Do not pass raw provider messages, request headers, or storage links to the UI.
    error = payload.get("error") if isinstance(payload, dict) else None
    tag = error.get("code") if isinstance(error, dict) else None
    message = {
        400: "Check the post settings, file and caption.",
        401: "Check the Zernio key and reconnect your TikTok account in the dashboard.",
        402: "Check your plan and available usage in Zernio.",
        403: "Check that your key can access the selected account and publish to it.",
        404: "Check this account, upload or post in Zernio.",
        409: "A duplicate or an earlier request may be processing. Check Zernio.",
        413: "The provider refused the size of this request.",
        422: "Check the account limits and post settings in Zernio.",
        429: "A provider limit was reached. Try again later.",
    }.get(code, "Check the Zernio dashboard and your connection.")
    if tag == "reconnect_required":
        message = "Reconnect TikTok in the Zernio dashboard."
    if isinstance(tag, str) and re.fullmatch("[a-z_]{1,45}", tag):
        message += " (" + tag + ")"
    exc = (
        Refused
        if code in (400, 401, 402, 403, 404, 405, 413, 415, 422, 429)
        else StudioError
    )
    raise exc(f"Zernio returned HTTP {code}. {message}")


@dataclass(frozen=True)
class Account:
    id: str
    name: str


class Zernio:
    def __init__(self, key):
        if not re.fullmatch(r"sk_[a-fA-F0-9]{64}", key.strip()):
            raise StudioError(
                "Enter the complete Zernio API key from the API keys page."
            )
        self._key = key.strip()

    def request(self, method, path, data=None, request_id=None):
        headers = {
            "Authorization": "Bearer " + self._key,
            "Accept": "application/json",
            "User-Agent": f"MinecraftStudio/{VERSION}",
        }
        body = None
        if data is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(data, ensure_ascii=False).encode("utf8")
        if request_id:
            headers["Idempotency-Key"] = request_id
        conn = http.HTTPSConnection("api.zernio.com", timeout=40)
        try:
            # No redirects. The bearer is sent to this API host only.
            conn.request(method, "/v2" + path, body=body, headers=headers)
            res = conn.getresponse()
            raw = res.read(MAX_REPLY + 1)
            if len(raw) > MAX_REPLY:
                raise StudioError(BAD_REPLY)
            try:
                obj = json.loads(raw)
            except (ValueError, UnicodeError):
                obj = None
            if not 200 <= res.status < 300:
                api_error(res.status, obj)
            if not isinstance(obj, dict):
                raise StudioError(BAD_REPLY)
            return obj
        except (OSError, http.HTTPException):
            raise StudioError(
                "Could not reach Zernio securely. Check your internet connection."
            ) from None
        finally:
            conn.close()

    def accounts(self, stop):
        result = {}
        params = {"platform": "tiktok", "status": "connected", "limit": 100}
        cursors = set()
        while True:
            checkpoint(stop)
            page = self.request("GET", "/accounts?" + urlencode(params))
            for a in page.get("data", []):
                if (
                    a.get("platform") == "tiktok"
                    and a.get("status") == "connected"
                    and a.get("isActive", True)
                    and a.get("isEnabled", True)
                    and not a.get("needsReconnection")
                ):
                    aid = safe_id(a.get("id"))
                    name = (
                        "@" + a["username"].lstrip("@")
                        if a.get("username")
                        else a.get("displayName") or aid
                    )
                    result[aid] = Account(aid, name)
            cursor = (page.get("pagination") or {}).get("nextCursor")
            if not cursor:
                break
            if cursor in cursors:
                raise StudioError(BAD_REPLY)
            cursors.add(cursor)
            params["cursor"] = cursor
        if not result:
            raise StudioError(
                "No connected TikTok account was found. Connect or reconnect TikTok in the Zernio dashboard, then load accounts again."
            )
        return list(result.values())

    def limits(self, account):
        data = self.request(
            "GET", f"/accounts/{safe_id(account.id)}/publishing-limits?mediaType=video"
        )
        if data.get("platform") != "tiktok" or data.get("canPostMore") is not True:
            raise StudioError(
                "TikTok posting is unavailable for this account right now. Check your account limits."
            )
        if not data.get("privacyLevels") or not data.get("postingLimits", {}).get(
            "maxVideoDurationSec"
        ):
            raise StudioError(
                "TikTok did not provide the audience or duration limits. Reconnect the account and try again."
            )
        return data

    def upload(self, clip, progress, stop):
        meta = self.request(
            "POST",
            "/media/uploads",
            {"filename": clip.path.name, "contentType": "video/mp4", "size": clip.size},
            uuid.uuid4().hex,
        )
        uid = safe_id(meta.get("id"))
        target = secure_url(meta.get("uploadUrl"))
        path = (target.path or "/") + ("?" + target.query if target.query else "")
        checkpoint(stop)
        conn = http.HTTPSConnection(target.hostname, timeout=90)
        try:
            with clip.path.open("rb") as f:
                clip.check_file()
                conn.putrequest("PUT", path, skip_accept_encoding=True)
                conn.putheader("Content-Type", "video/mp4")
                conn.putheader("Content-Length", str(clip.size))
                conn.endheaders()
                sent = 0
                while sent < clip.size:
                    checkpoint(stop)
                    data = f.read(min(1024 * 1024, clip.size - sent))
                    if not data:
                        raise StudioError(
                            "The file changed during upload. Review the export again."
                        )
                    conn.send(data)
                    sent += len(data)
                    progress("Uploading video", int(100 * sent / clip.size))
                clip.check_file()
                response = conn.getresponse()
                if not 200 <= response.status < 300:
                    raise StudioError(
                        f"Media upload failed (HTTP {response.status}). No post was requested."
                    )
        except (OSError, http.HTTPException):
            raise StudioError(
                "Media upload was interrupted. No post was requested. Check your connection and file."
            ) from None
        finally:
            conn.close()
        checkpoint(stop)
        progress("Confirming upload", 100)
        info = self.request("POST", f"/media/uploads/{uid}/complete", {})
        if info.get("id") != uid or info.get("status") != "completed":
            raise StudioError(
                "The upload could not be verified. No post was requested."
            )
        secure_url(info.get("url"))
        return info["url"]

    def submit(self, account, caption, url, options, ref, scheduled_for=None):
        return self.request(
            "POST",
            "/posts",
            {
                "externalId": ref,
                "content": caption,
                **(
                    {"scheduledFor": scheduled_for}
                    if scheduled_for
                    else {"publishNow": True}
                ),
                "mediaItems": [{"type": "video", "url": url}],
                "platforms": [
                    {
                        "platform": "tiktok",
                        "accountId": account.id,
                        "platformOptions": options,
                    }
                ],
            },
            ref,
        )

    def find(self, account, ref):
        query = urlencode(
            {"accountId": account.id, "platform": "tiktok", "externalId": safe_id(ref)}
        )
        results = self.request("GET", "/posts?" + query).get("data", [])
        matches = [p for p in results if p.get("externalId") == ref]
        if len(matches) != 1:
            raise StudioError(UNKNOWN)
        return safe_id(matches[0].get("id"))

    def status(self, post_id, account):
        post = self.request("GET", "/posts/" + safe_id(post_id))
        matches = [
            p
            for p in post.get("platforms", [])
            if p.get("platform") == "tiktok" and p.get("accountId") == account.id
        ]
        if post.get("id") != post_id or len(matches) != 1:
            raise StudioError(
                "Couldn't verify the post for this TikTok account. Check the dashboard before continuing."
            )
        leg = matches[0]
        if (
            leg.get("status") == "pending"
            and (leg.get("deferral") or {}).get("reason") == "tiktok_daily_cap"
        ):
            raise StudioError(
                "The daily limit has been reached. Zernio has queued this part to publish later. Do not upload it again. Use Check status when the slot opens."
            )
        return leg.get("status", "pending")
