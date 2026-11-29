import pytest
from fastapi.testclient import TestClient

from ego.core.config import Settings
from ego.core.container import build_container
from ego.llm.fake import FakeProvider
from ego.main import create_app
from ego.memory.inmemory import InMemoryStore


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path / "data")


@pytest.fixture
def container(settings):
    return build_container(settings, llm=FakeProvider(), memory=InMemoryStore())


@pytest.fixture
def client(container):
    with TestClient(create_app(container)) as c:
        yield c
