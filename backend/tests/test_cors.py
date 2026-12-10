def test_local_web_origin_receives_cors_headers(db_client):
    response = db_client.get(
        "/health",
        headers={"Origin": "http://127.0.0.1:5173"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
