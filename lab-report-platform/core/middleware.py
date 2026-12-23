from django.core.exceptions import BadRequest
from django.contrib.sessions.exceptions import SessionInterrupted
from django.contrib.sessions.middleware import SessionMiddleware
from django.shortcuts import redirect
from django.urls import resolve

CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'self'; frame-src 'self'; "
       "frame-ancestors 'self'; base-uri 'none'; form-action 'self'")


class GuardMiddleware:
    """未更改預設密碼前只能更改密碼或登出;並加上瀏覽器安全標頭。"""

    ALLOWED = {"password", "logout"}

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        values = [request.path_info, *(v for q in (request.GET, request.POST) for vs in q.lists() for v in vs[1])]
        if any("\0" in v for v in values):  # 資料庫不接受空字元
            raise BadRequest
        user = request.user
        if user.is_authenticated and user.must_change_password and not request.path.startswith("/static/"):
            try:
                name = resolve(request.path_info).url_name
            except Exception:
                name = None
            if name not in self.ALLOWED:
                return redirect("password")
        response = self.get_response(request)
        response.headers.setdefault("Content-Security-Policy", CSP)
        if not request.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response


class Sessions(SessionMiddleware):
    """處理途中剛好被其他裝置登出時,帶回登入頁,不顯示系統錯誤。"""

    def process_response(self, request, response):
        try:
            return super().process_response(request, response)
        except SessionInterrupted:
            return redirect("login")
