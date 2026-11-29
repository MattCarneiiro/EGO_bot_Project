from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ego.core.container import Container
from ego.services.annotations import AnnotationService
from ego.services.conversations import ConversationService
from ego.services.proposals import ProposalService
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


def make_conversation_service(container: Container, db: Session) -> ConversationService:
    sources = SourceService(db, container.memory, container.settings.files_dir)
    return ConversationService(db, sources, container.llm, container.settings)


def get_conversation_service(container: ContainerDep, db: DbDep) -> ConversationService:
    return make_conversation_service(container, db)


ConversationServiceDep = Annotated[ConversationService, Depends(get_conversation_service)]


def get_annotation_service(container: ContainerDep, db: DbDep) -> AnnotationService:
    sources = SourceService(db, container.memory, container.settings.files_dir)
    return AnnotationService(db, sources)


AnnotationServiceDep = Annotated[AnnotationService, Depends(get_annotation_service)]


def get_proposal_service(container: ContainerDep, db: DbDep) -> ProposalService:
    sources = SourceService(db, container.memory, container.settings.files_dir)
    return ProposalService(db, sources)


ProposalServiceDep = Annotated[ProposalService, Depends(get_proposal_service)]
