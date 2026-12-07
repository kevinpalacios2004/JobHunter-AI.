import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.update({
    "DATABASE_URL": f"sqlite+aiosqlite:///{_tmp}/test.db",
    "API_KEY": "test-key",
    "ANTHROPIC_API_KEY": "",
    "TELEGRAM_BOT_TOKEN": "",
    "ENABLE_SCHEDULER": "false",
    "DOCUMENTS_DIR": f"{_tmp}/generated",
})

import pytest  # noqa: E402

from app.db.session import init_db  # noqa: E402


@pytest.fixture(autouse=True)
async def _db():
    await init_db()
    yield
