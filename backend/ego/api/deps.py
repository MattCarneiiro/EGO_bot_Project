from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ego.core.container import Container
from ego.services.sources import SourceService


def get_container(request: Request) -> Container:
    return request.app.state.container


ContainerDep = Annotated[Container, Depends(get_container)]


def get_db(container: ContainerDep) -> Iterator[Session]:
    with container.sessions() as session:
        yield session


DbDep = Annotated[Session, Depends(get_db)]


def get_source_service(container: ContainerDep, db: DbDep) -> SourceService:
    return SourceService(db, container.memory, container.settings.files_dir)


SourceServiceDep = Annotated[SourceService, Depends(get_source_service)]
