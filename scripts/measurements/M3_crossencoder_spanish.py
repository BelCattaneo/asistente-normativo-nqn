"""M3 - Does the course cross-encoder rank Spanish legal passages correctly?

Scores one query against two relevant passages and five distractors drawn from
the leave regime. Checks ranking order, not calibration: see M4 for that.
"""

from sentence_transformers import CrossEncoder

MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

QUERY = (
    "Un profesor pide licencia para participar de un evento deportivo. "
    "Que licencia le corresponde y con que condiciones?"
)

CANDIDATES: dict[str, str] = {
    "GOLD art.6 h) leave type": (
        "h) Actividades deportivas no rentadas, ya sean integrando delegaciones "
        "representativas o para participar de selecciones previas."
    ),
    "GOLD art.7 h) conditions": (
        "h) La licencia por actividades deportivas no rentadas se acordara con goce de "
        "sueldo, cuando sea para justas internacionales, a requerimiento expreso del agente "
        "designado miembro integrante de delegacion o participante de seleccion previa, "
        "quien "
        "debera acompanar la constancia respectiva, expedida por el Comite Olimpico "
        "Argentino, "
        "Confederacion Argentina de Deportes o Union Argentina de Rugby."
    ),
    "distractor art.6 c) exams": (
        "c) Para rendir examenes: hasta veintiocho (28) dias laborables por ano calendario."
    ),
    "distractor art.6 g) marriage": (
        "g) Matrimonio: del agente diez (10) dias laborables; de sus hijos: dos (2) dias "
        "laborables."
    ),
    "distractor art.3 a) annual leave": (
        "a) Sera fijada de conformidad con la antiguedad que registre el agente al 31 de "
        "diciembre. Hasta cinco (5) anos de antiguedad: veinte (20) dias corridos."
    ),
    "distractor art.8 a) birth": (
        "a) Nacimiento: de hijos del agente varon: dos (2) dias laborables."
    ),
    "distractor statute post table": (
        "Deportivos 98 1.002 1.100 Deportivos 93 916 1.009 Deportivos 89 826 915"
    ),
}


def main() -> None:
    model = CrossEncoder(MODEL)
    labels = list(CANDIDATES)
    scores = model.predict([(QUERY, CANDIDATES[label]) for label in labels])

    print(f"query (spanish): {QUERY}\n")
    for label, score in sorted(zip(labels, scores, strict=True), key=lambda pair: -pair[1]):
        print(f"  {score:+8.3f}  {label}")


if __name__ == "__main__":
    main()
