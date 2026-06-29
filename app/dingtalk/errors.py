from app.core.errors import ExternalServiceError


class DingTalkError(ExternalServiceError):
    pass


class DingTalkApiError(DingTalkError):
    pass
