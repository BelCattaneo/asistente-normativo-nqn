from sentence_transformers import CrossEncoder
es_q = "Que licencia corresponde a un docente para participar de un evento deportivo y con que condiciones?"
es_d = ("La licencia por actividades deportivas no rentadas se acordara con goce de sueldo, cuando sea para "
        "justas internacionales, a requerimiento expreso del agente designado miembro integrante de delegacion, "
        "quien debera acompanar la constancia expedida por el Comite Olimpico Argentino.")
off  = "El agente debera presentar la solicitud de licencia anual ordinaria antes del 31 de diciembre."
for name in ["cross-encoder/ms-marco-MiniLM-L-6-v2",
             "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"]:
    try:
        m = CrossEncoder(name)
        r, i = m.predict([(es_q, es_d), (es_q, off)])
        print(f"  {name}\n     relevante={r:+8.3f}  irrelevante={i:+8.3f}  SEPARACION={r-i:+.3f}\n")
    except Exception as e:
        print(f"  {name}\n     FALLO: {type(e).__name__}: {str(e)[:120]}\n")
