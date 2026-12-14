from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest


@pytest.fixture
def login_to_app() -> Callable[..., Any]:
    def login(
        app_test: Any,
        *,
        email: str = "admin@dailybrew.demo",
        password: str = "Admin@123",
    ) -> Any:
        app_test.text_input(key="login_email").set_value(email)
        app_test.text_input(key="login_password").set_value(password)
        app_test.run()
        app_test.button(key="login_submit").click().run()
        return app_test

    return login
