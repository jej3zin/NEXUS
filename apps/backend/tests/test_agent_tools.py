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
