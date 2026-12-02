"""Generate a bounded, local brainstorming worksheet for human review."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Goal = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Constraint = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class Ideation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    goal: Goal
    constraints: list[Constraint] = Field(default_factory=list, max_length=5)


def worksheet(body: Ideation) -> dict:
    return {
        "goal": body.goal,
        "constraints": body.constraints,
        "perspectives": [
            {
                "id": "simplify",
                "title": "Simplificar",
                "question": "Qual opção atende ao objetivo com menos etapas ou dependências?",
                "review": "Identifique o requisito que não pode ser removido.",
            },
            {
                "id": "recombine",
                "title": "Recombinar",
                "question": "Quais dois recursos já disponíveis poderiam ser combinados de outra forma?",
                "review": "Liste o ganho esperado e o custo de integrar os dois recursos.",
            },
            {
                "id": "invert",
                "title": "Inverter a premissa",
                "question": "Que alternativa surge ao inverter uma premissa do problema?",
                "review": "Identifique a premissa e a evidência que mudaria sua avaliação.",
            },
        ],
    }
