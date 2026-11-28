def dispatch(name, arguments, memory, guardian):
    guardian.require("agents.run")
    if name != "memory_search" or not isinstance(arguments, dict) or set(arguments) != {"query"}:
        raise ValueError("Unsupported tool or arguments")
    query = arguments["query"]
    if not isinstance(query, str) or not query.strip() or len(query) > 200:
        raise ValueError("Invalid query")
    guardian.require("memory.read")
    return memory.search(query, limit=5)
