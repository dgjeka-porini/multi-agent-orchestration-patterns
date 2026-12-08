from typing import Protocol, TypeVar

from due_diligence.contracts import RepositoryRef

T = TypeVar("T", covariant=True)


class Specialist(Protocol[T]):
    name: str

    async def run(self, repository: RepositoryRef) -> T: ...
