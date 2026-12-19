class AppError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def not_found(what: str = "Не знайдено") -> AppError:
    return AppError(404, "not_found", what)


def forbidden(message: str = "Недостатньо прав") -> AppError:
    return AppError(403, "forbidden", message)
