from typing import Protocol

from cryptography.fernet import Fernet, InvalidToken

from app.core.errors import SecretError


class SecretCipher(Protocol):
    ready: bool

    def encrypt(self, plain_text: str) -> str: ...

    def decrypt(self, cipher_text: str) -> str: ...


class FernetCipher:
    ready = True

    def __init__(self, key: str) -> None:
        try:
            self._fernet = Fernet(key.encode())
        except ValueError as error:
            raise SecretError("SECRET_KEY is missing or is not a valid Fernet key.") from error

    def encrypt(self, plain_text: str) -> str:
        return self._fernet.encrypt(plain_text.encode()).decode()

    def decrypt(self, cipher_text: str) -> str:
        try:
            return self._fernet.decrypt(cipher_text.encode()).decode()
        except InvalidToken as error:
            raise SecretError(
                "A stored secret could not be decrypted with this SECRET_KEY."
            ) from error


class UnavailableCipher:
    ready = False

    def encrypt(self, plain_text: str) -> str:
        raise SecretError("SECRET_KEY is not set in .env, so secrets cannot be stored.")

    def decrypt(self, cipher_text: str) -> str:
        raise SecretError("SECRET_KEY is not set in .env, so secrets cannot be read.")
