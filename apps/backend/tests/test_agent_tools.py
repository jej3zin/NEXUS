import pytest
from nexus.agent_tools import dispatch

class Guardian:
    def __init__(self, denied=None):
        self.denied = denied
    def require(self, action):
        if action == self.denied:
            raise PermissionError(action)

class Memory:
    def search(self, query, limit):
        assert limit == 5
        return [query]

def test_allowed():
    assert dispatch("memory_search", {"query":"project"}, Memory(), Guardian()) == ["project"]

@pytest.mark.parametrize("name,args", [
    ("system.execute", {"query":"x"}),
    ("memory_search", {"query":"x","command":"x"}),
    ("memory_search", {"query":""}),
    ("memory_search", {"query":42}),
])
def test_invalid(name,args):
    with pytest.raises(ValueError):
        dispatch(name,args,Memory(),Guardian())

def test_denied():
    with pytest.raises(PermissionError):
        dispatch("memory_search",{"query":"x"},Memory(),Guardian("memory.read"))


def test_research_plan_is_offline_proposal():
    args = {"owner": "Example", "repo": "Project", "commit": "a"*40, "files": ["README.md", "LICENSE"]}
    result = dispatch("research_plan", args, Memory(), Guardian())
    assert result["requires_confirmation"] is True
    assert result["max_requests"] == 8
    assert result["files"] == ["LICENSE", "README.md"]
    with pytest.raises(PermissionError):
        dispatch("research_plan", args, Memory(), Guardian("research.read"))
    with pytest.raises(ValueError):
        dispatch("research_plan", dict(args, confirmed=True), Memory(), Guardian())
    with pytest.raises(ValueError):
        dispatch("research_plan", dict(args, files=[1]), Memory(), Guardian())
    with pytest.raises(ValueError):
        dispatch("research_capture", args, Memory(), Guardian())
