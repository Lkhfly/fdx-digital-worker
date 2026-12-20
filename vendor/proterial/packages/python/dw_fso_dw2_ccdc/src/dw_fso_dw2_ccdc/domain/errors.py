"""A refused action. `code` is stable: the caller words it, the domain does not."""

from __future__ import annotations


class CcdcError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class CcdcFileError(CcdcError):
    """A file refused, naming it, so the person is told which one."""

    def __init__(self, code: str, file_name: str) -> None:
        super().__init__(code)
        self.file_name = file_name
