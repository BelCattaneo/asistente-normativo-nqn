"""M5 - How much separation is recovered by swapping in a multilingual reranker?

Same Spanish pair as M4, scored by the course model and by a multilingual one.
The separation between the relevant and the irrelevant passage is what an
abstention threshold would have to sit on.
"""

from sentence_transformers import CrossEncoder

MODELS = [
    "cross-encoder/ms-marco-MiniLM-L-6-v2",
    "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
]

QUERY = (
    "Que licencia corresponde a un docente para participar de un evento deportivo "
    "y con que condiciones?"
)
RELEVANT = (
    "La licencia por actividades deportivas no rentadas se acordara con goce de sueldo, "
    "cuando sea para justas internacionales, a requerimiento expreso del agente designado "
    "miembro integrante de delegacion, quien debera acompanar la constancia expedida por el "
    "Comite Olimpico Argentino."
)
IRRELEVANT = (
    "El agente debera presentar la solicitud de licencia anual ordinaria antes del 31 de diciembre."
)


def main() -> None:
    for name in MODELS:
        try:
            model = CrossEncoder(name)
            relevant, irrelevant = model.predict([(QUERY, RELEVANT), (QUERY, IRRELEVANT)])
            print(f"  {name}")
            print(
                f"     relevant={relevant:+8.3f}  irrelevant={irrelevant:+8.3f}  "
                f"SEPARATION={relevant - irrelevant:+.3f}\n"
            )
        except Exception as error:  # noqa: BLE001 - the model may not be downloadable
            print(f"  {name}\n     FAILED: {type(error).__name__}: {str(error)[:120]}\n")


if __name__ == "__main__":
    main()
