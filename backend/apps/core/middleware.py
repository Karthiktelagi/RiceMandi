from django.conf import settings


class ContentSecurityPolicyMiddleware:
    """Attach the Content-Security-Policy header to every response in production.

    Django has no built-in CSP support.  Rather than adding a third-party
    package, we read the ``CONTENT_SECURITY_POLICY`` setting (a plain string)
    and set the header here.  The setting is only defined when ``DEBUG=False``
    (see config/settings.py), so this middleware is only registered in
    production — it is never added to MIDDLEWARE in development.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self._policy = getattr(settings, "CONTENT_SECURITY_POLICY", "")

    def __call__(self, request):
        response = self.get_response(request)
        if self._policy:
            response["Content-Security-Policy"] = self._policy
        return response
