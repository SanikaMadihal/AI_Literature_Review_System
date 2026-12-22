from services.api.application.use_cases.job_status import get_job_status_use_case
from services.api.domain.entities.citation import Citation

def test_job_status_use_case_returns_dict():
    res = get_job_status_use_case("job_xyz")
    assert isinstance(res, dict)
    assert res["job_id"] == "job_xyz"
    assert res["status"] == "pending"
    assert res["progress"] == 0
    assert res["result"] is None

def test_citation_entity_instantiation():
    citation = Citation(
        source_id="uuid-1",
        target_id="uuid-2",
        raw_ref="John et al. 2026",
        context="As discussed in John et al. 2026, deep learning is powerful."
    )
    assert citation.source_id == "uuid-1"
    assert citation.target_id == "uuid-2"
    assert citation.raw_ref == "John et al. 2026"
    assert citation.context == "As discussed in John et al. 2026, deep learning is powerful."
