"""Base domain exceptions."""


class DomainException(Exception):
    """Базовое исключение доменного уровня."""
    
    def __init__(self, message: str, code: str = None):
        self.message = message
        self.code = code
        super().__init__(message)