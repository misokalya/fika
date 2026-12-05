from app import main


def test_database_health_failure_is_safe(db_client, monkeypatch):
    class BrokenEngine:
        def connect(self):
            raise RuntimeError("secret connection details")

    monkeypatch.setattr(main, "engine", BrokenEngine())

    response = db_client.get("/health/db")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Database connection unavailable."
    }
    assert "secret connection details" not in response.text
