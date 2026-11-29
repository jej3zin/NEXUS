def dispatch(name, arguments, memory, guardian, skills=None, advanced=None):
    guardian.require("agents.run")
    if name == "skill_list":
        if skills is None or arguments != {}:
            raise ValueError("Invalid skill discovery")
        return skills.discover(guardian)
    if name == "skill_run":
        if skills is None or not isinstance(arguments, dict) or set(arguments) != {"slug", "version", "text"}:
            raise ValueError("Invalid skill invocation")
        if not isinstance(arguments["slug"], str) or type(arguments["version"]) is not int or not isinstance(arguments["text"], str):
            raise ValueError("Invalid skill arguments")
        return skills.run(guardian, **arguments)
    if name == "research_plan":
        if not isinstance(arguments, dict) or set(arguments) != {"owner", "repo", "commit", "files"}:
            raise ValueError("Invalid research plan arguments")
        if not all(isinstance(arguments[k], str) for k in ("owner", "repo", "commit")) or not isinstance(arguments["files"], list) or not all(isinstance(p, str) for p in arguments["files"]):
            raise ValueError("Invalid research plan types")
        guardian.require("research.read")
        from nexus.research import plan_files
        return plan_files(**arguments)
    if name != "memory_search" or not isinstance(arguments, dict) or set(arguments) != {"query"}:
        raise ValueError("Unsupported tool or arguments")
    query = arguments["query"]
    if not isinstance(query, str) or not query.strip() or len(query) > 200:
        raise ValueError("Invalid query")
    guardian.require("memory.read")
    if advanced is not None:
        result=advanced.search(guardian,query,limit=5)
        # Bounded context excerpts; claims and source labels are untrusted data.
        return [{"id":row["id"],"content":row["content"][:500],"source":row["source"][:120],
                 "layer":row["layer"],"related":row["related"],"truncated":len(row["content"])>500,
                 "verified":False} for row in result["items"]]
    return memory.search(query, limit=5)
