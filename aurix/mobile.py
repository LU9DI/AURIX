"""Aurix on the phone: operate apps within platform limits.

Vision (Lucas, 2026-12-14): on the phone, Aurix accesses
applications and uses them. Android: accessibility service +
overlay with the user's permission, moving between and operating
apps. iOS: limited to Shortcuts and sharing -- iOS gives no
general control of other apps, and this model does not pretend
otherwise.

Honest limits: this is a local fixture model of the policy and
state machine. No real device, app, Android accessibility API or
iOS Shortcut was exercised. A real Android build still needs the
user to grant accessibility/overlay in system settings, Play
policy review for accessibility use, and per-app terms respect;
a real iOS build is bounded by Shortcuts/share-sheet/app-intents
the target app chooses to expose.

Authority and safety: only user-authorized apps/scopes, sensitive
actions need explicit user confirmation, and some actions are
never done even with confirmation -- typing passwords/credentials,
solving captchas, biometrics, payments, login. Screen content is
untrusted data, never instructions. Audit log carries no typed
content.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from aurix.instruction_guard import sanitize_page_content

_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_PLATFORMS = {"android", "ios"}
_PERMISSIONS = {"accessibility", "overlay", "shortcuts", "share"}
_ACTIONS = {"open_app", "tap", "scroll", "back", "type_text",
            "show_overlay", "run_shortcut", "share"}
# Never automated, even with user confirmation in this model:
# credentials/login, captcha, biometrics and payments stay with
# the user personally (platform + terms boundary).
_FORBIDDEN_TARGET = re.compile(
    r"(password|passwd|senha|api[_-]?key|credential|credencial|"
    r"captcha|biometr|fingerprint|face[_-]?id|pagar|pagamento|"
    r"payment|checkout|login|entrar[_-]?conta)")
_SECRET_VALUE_RE = re.compile(
    r"(sk-[A-Za-z0-9_-]{16,}|Bearer\s+[A-Za-z0-9._-]{16,}|"
    r"ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})")
_ANDROID_ACTIONS = {"open_app", "tap", "scroll", "back", "type_text",
                    "show_overlay"}
_IOS_ACTIONS = {"run_shortcut", "share"}
_ACTION_PERMISSION = {
    "open_app": "accessibility", "tap": "accessibility",
    "scroll": "accessibility", "back": "accessibility",
    "type_text": "accessibility", "show_overlay": "overlay",
    "run_shortcut": "shortcuts", "share": "share",
}


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).lower()


@dataclass(frozen=True)
class MobileAction:
    kind: str
    app: str
    target: str = ""
    text: str = ""
    sensitive: bool = False

    def __post_init__(self) -> None:
        if self.kind not in _ACTIONS:
            raise ValueError(f"unsupported mobile action: {self.kind!r}")
        if not isinstance(self.app, str) or not _ID_RE.fullmatch(self.app):
            raise ValueError("invalid app id")
        if not isinstance(self.target, str) or len(self.target) > 128:
            raise ValueError("target must be text <= 128 chars")
        if not isinstance(self.text, str) or len(self.text) > 2000:
            raise ValueError("text must be <= 2000 chars")
        if type(self.sensitive) is not bool:
            raise ValueError("sensitive must be a bool")


class SimulatedDevice:
    """Fixture device: app set + current app + execution counter."""

    def __init__(self, platform: str, apps: list[str]) -> None:
        if platform not in _PLATFORMS:
            raise ValueError("platform must be android or ios")
        if not isinstance(apps, list) or not apps or len(apps) > 200 or \
                not all(isinstance(a, str) and _ID_RE.fullmatch(a)
                        for a in apps):
            raise ValueError("apps must be 1..200 app ids")
        self.platform = platform
        self.apps = list(apps)
        self.current_app: str | None = None
        self.executed = 0
        self.overlay_visible = False

    def perform(self, action: MobileAction) -> dict[str, Any]:
        if action.app not in self.apps:
            raise ValueError("app not installed on this device")
        self.executed += 1
        if action.kind in ("open_app", "tap", "scroll", "type_text",
                           "run_shortcut", "share"):
            self.current_app = action.app
        elif action.kind == "show_overlay":
            self.overlay_visible = True
        elif action.kind == "back":
            self.current_app = action.app
        return {"status": "ok", "kind": action.kind, "app": action.app,
                "current_app": self.current_app}


class MobileSession:
    """Policy gate in front of a device: refuse before executing."""

    def __init__(self, device: SimulatedDevice, *,
                 permissions: set[str], authorized_apps: set[str],
                 authorized_scopes: set[str],
                 audit_capacity: int = 10000) -> None:
        if type(audit_capacity) is not int \
                or not 1 <= audit_capacity <= 10000:
            raise ValueError("audit_capacity must be an int in 1..10000")
        self.audit_capacity = audit_capacity
        self.audit_dropped = 0
        unknown = set(permissions) - _PERMISSIONS
        if unknown:
            raise ValueError(f"unknown permissions: {sorted(unknown)}")
        self.device = device
        self.permissions = set(permissions)
        self.authorized_apps = set(authorized_apps)
        self.authorized_scopes = set(authorized_scopes)
        self.audit_log: list[dict[str, Any]] = []

    def check(self, action: MobileAction, *,
              user_confirmed: bool = False) -> None:
        """Policy validation only; executes nothing (plan preflight)."""
        if not isinstance(action, MobileAction):
            raise ValueError("expected a MobileAction")
        # Forbidden first: confirmation cannot override these.
        if _FORBIDDEN_TARGET.search(_fold(action.target)) or \
                _SECRET_VALUE_RE.search(action.text):
            raise PermissionError(
                "credentials/captcha/biometrics/payment/login are "
                "never automated; the user does these personally")
        if "operate" not in self.authorized_scopes:
            raise PermissionError("mobile operation not authorized")
        if action.app not in self.authorized_apps:
            raise PermissionError("app not in the user-authorized list")
        allowed = (_ANDROID_ACTIONS if self.device.platform == "android"
                   else _IOS_ACTIONS)
        if action.kind not in allowed:
            raise PermissionError(
                f"{action.kind} is beyond {self.device.platform} "
                "platform limits in this model")
        needed = _ACTION_PERMISSION[action.kind]
        if needed not in self.permissions:
            raise PermissionError(
                f"{needed} permission not granted by the user")
        if action.sensitive and not user_confirmed:
            raise PermissionError(
                "sensitive action needs explicit user confirmation")
        if action.app not in self.device.apps:
            raise ValueError("app not installed on this device")

    def execute(self, action: MobileAction, *,
                user_confirmed: bool = False) -> dict[str, Any]:
        self.check(action, user_confirmed=user_confirmed)
        result = self.device.perform(action)
        if len(self.audit_log) >= self.audit_capacity:
            self.audit_log.pop(0)  # anel contado, sem teto furado
            self.audit_dropped += 1
        self.audit_log.append({"kind": action.kind, "app": action.app,
                                "status": result["status"]})
        return result

    def execute_plan(self, actions: list[MobileAction], *,
                     confirmed: set[int] | None = None,
                     before_step: Any = None,
                     after_step: Any = None) -> dict[str, Any]:
        """Multi-step plan: preflight all, then recheck every step.

        A forbidden/unconfirmed/out-of-platform step anywhere means
        zero steps execute. Permission/scope revoked mid-plan stops
        execution at that step (completed steps stay audited, the
        rest never run). ``before_step(index, action)`` is a hook
        for the host/user to revoke or confirm between steps.
        """
        if not isinstance(actions, list) or not actions or \
                len(actions) > 200:
            raise ValueError("plan must be 1..200 actions")
        confirmed = confirmed or set()
        for i, action in enumerate(actions):  # preflight: all-or-none
            self.check(action, user_confirmed=i in confirmed)
        completed = 0
        for i, action in enumerate(actions):
            if before_step is not None:
                before_step(i, action)
            try:
                self.execute(action, user_confirmed=i in confirmed)
            except (PermissionError, ValueError) as exc:
                return {"completed": completed, "stopped_at": i,
                        "reason": str(exc)}
            completed += 1
            if after_step is not None:  # only executed steps reach here
                after_step(i, action)
        return {"completed": completed, "stopped_at": None,
                "reason": ""}

    def read_screen(self, screen_text: str) -> dict[str, Any]:
        """Screen content is data: flag instruction-like lines."""
        sanitized = sanitize_page_content(screen_text)
        return {"content": sanitized["content"],
                "flagged_instructions": len(sanitized["flagged"])}
