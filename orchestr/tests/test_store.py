import pytest
from app import config
from app.db.models import Base
from app.db.store import PgStore, make_engine, make_sessionmaker
from app.models.schemas import RunCreate, RunState
from app.security import crypto
from app.services.orchestrator import Orchestrator
from app.worker import execute_run
from tests.test_conduit import APPROVE, Fake, chk


class FakeRedis:
    def __init__(self): self.k = set()
    async def set(self, k, v, ex=None): self.k.add(k)
    async def exists(self, k): return int(k in self.k)


async def mk(tmp_path):
    e = make_engine(f"sqlite+aiosqlite:///{tmp_path}/t.db")
    async with e.begin() as c:
        await c.run_sync(Base.metadata.create_all)
    return PgStore(make_sessionmaker(e), FakeRedis())


async def test_run_persists_through_transitions(tmp_path):
    st = await mk(tmp_path); o = Orchestrator(Fake(APPROVE, chk("passed")), store=st)
    r = o.create(RunCreate(repo_url="https://github.com/a/b"), "u1"); await st.save(r); await o._execute(r)
    got = await st.get(r.id)  # fresh read, like another process
    assert got.state == RunState.awaiting_approval and got.verified and got.user_id == "u1"
    assert [h.state for h in got.history][1] == RunState.cloning
