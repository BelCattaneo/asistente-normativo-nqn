"""M4 - Controlled comparison: is the drop caused by the language or the content?

Scores the same semantic content in Spanish and in English, with a relevant and an
irrelevant passage each. The gap between them measures how well the model separates
relevance; comparing both gaps isolates the effect of the language.
"""

from sentence_transformers import CrossEncoder

MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

QUERY_ES = (
    "Que licencia corresponde a un docente para participar de un evento deportivo "
    "y con que condiciones?"
)
QUERY_EN = (
    "What leave is a teacher entitled to for participating in a sporting event, "
    "and under what conditions?"
)
RELEVANT_ES = (
    "La licencia por actividades deportivas no rentadas se acordara con goce de sueldo, "
    "cuando sea para justas internacionales, a requerimiento expreso del agente designado "
    "miembro integrante de delegacion, quien debera acompanar la constancia expedida por el "
    "Comite Olimpico Argentino."
)
RELEVANT_EN = (
    "Leave for non-paid sporting activities shall be granted with full pay when it is for "
    "international competitions, at the express request of the employee appointed as a member "
    "of the delegation, who must attach the certificate issued by the Argentine Olympic Committee."
)
IRRELEVANT_ES = (
    "El agente debera presentar la solicitud de licencia anual ordinaria antes del 31 de diciembre."
)
IRRELEVANT_EN = "The employee must submit the ordinary annual leave request before December 31."


def main() -> None:
    model = CrossEncoder(MODEL)
    pairs = [
        ("ES query / ES passage (RELEVANT)", QUERY_ES, RELEVANT_ES),
        ("EN query / EN passage (RELEVANT)", QUERY_EN, RELEVANT_EN),
        ("ES query / EN passage (cross-lingual)", QUERY_ES, RELEVANT_EN),
        ("EN query / ES passage (cross-lingual)", QUERY_EN, RELEVANT_ES),
        ("ES query / ES passage (IRRELEVANT)", QUERY_ES, IRRELEVANT_ES),
        ("EN query / EN passage (IRRELEVANT)", QUERY_EN, IRRELEVANT_EN),
    ]
    scores = model.predict([(query, passage) for _, query, passage in pairs])

    for (label, _, _), score in zip(pairs, scores, strict=True):
        print(f"  {score:+8.3f}   {label}")

    print()
    print(f"  relevant-vs-irrelevant separation in spanish: {scores[0] - scores[4]:+.3f}")
    print(f"  relevant-vs-irrelevant separation in english: {scores[1] - scores[5]:+.3f}")


if __name__ == "__main__":
    main()
