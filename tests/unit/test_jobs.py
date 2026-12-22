def test_job_status_endpoint(client):
    response = client.get("/api/v1/jobs/job_123")

    assert response.status_code == 200
    payload = response.json()
    assert payload["data"]["job_id"] == "job_123"
    assert payload["data"]["status"] == "pending"
    assert payload["errors"] == []
