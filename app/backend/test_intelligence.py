
from intelligence_engine import analyze_memories

memory_a = {
    "id": "memoria-001",
    "content": "A NEXUS deve funcionar offline por padrão."
}

memory_b = {
    "id": "memoria-002",
    "content": "A NEXUS só poderá acessar a internet com autorização explícita."
}

result = analyze_memories(memory_a, memory_b)

print("\n=== ANÁLISE DA NEXUS ===")
print(result)
